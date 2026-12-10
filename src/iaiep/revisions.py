"""Revisions and change requests (ADR-0029; workbench design §10, §16; v4 §7.2, §10.2, §11.2).

An approved design is an immutable, numbered **revision** of its record. Nobody edits it: a change is a typed
**change request** made against the revision it expects to be current. The request is applied to a **working copy**,
which is built and checked; the report shows what changed (parameters, parts, verdicts). A person with approval
authority (a human member holding ``approval.grant`` in the organisation, ADR-0014) then approves it, which commits
the next revision, or rejects it, which discards the working copy. The approved revision is never touched by a
failed or rejected change, and a request against a revision that is no longer current is refused (no stale changes).

Until the EKM store of ADR-0012 exists (Phase 2), revisions are files::

    STORE/<record uuid>/revisions/0001/record.json     the record's source data, canonical JSON, read-only
    STORE/<record uuid>/revisions/0001/revision.json   number, parent, hashes, approval, checks, CAD result
    STORE/<record uuid>/changes/<change id>/...        working copy: request, record, proposal, report, build
    STORE/<record uuid>/log.jsonl                      audit events (baseline, proposed, approved, rejected, refused)

Every read verifies the record's SHA-256 against its revision, so a changed file is detected, not trusted.

**Connected parts (ADR-0030).** A system record (ADR-0020) is revised as one unit with its parts: its data is a
*bundle* ``{"system": <system record>, "records": {<subsystem id>: <record>}}``. Operations name a part's value as
``<subsystem>.<name>`` (or a system value by its name). A change that breaks an interface cannot be approved; the
report names the parts that must change and those further along the chain (``iaiep.impact``), so the engineer extends
the same request until every interface holds.
"""

import hashlib
import json
import os
import shutil
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from iaiep.acceptance import CHECK_PREFIX, RuleSet, acceptance_checks, design_fingerprint
from iaiep.cad import joints
from iaiep.cad.arrangement import arrangement_plan
from iaiep.cad.build import Built, build
from iaiep.cad.checks import designation_check, hidden_values_check, rule_checks, selection_checks
from iaiep.cad.cli import build_plan
from iaiep.cad.connectivity import CHECK as CONNECTED
from iaiep.cad.connectivity import JointGap, PlanGeometry, connectivity_checks
from iaiep.cad.dependencies import check_inputs
from iaiep.cad.plan import Plan
from iaiep.cad.plan_geometry import volume
from iaiep.cad.structure import stiffener_checks
from iaiep.cad.system import SystemResult, arrangement_connectivity, resolve_system_data
from iaiep.checks import CheckResult, CheckStatus
from iaiep.ekm.content import Content
from iaiep.ekm.model import EkmRecord, Parameter, Status, derive
from iaiep.impact import Impact, PartCheck, Suggestion, analyse, suggestion_markdown
from iaiep.impact import markdown as impact_markdown
from iaiep.org import Organisation
from iaiep.units import convert

SCHEMA_VERSION = 1
APPROVAL = "approval.grant"

type Scalar = float | int | bool | str
type ParameterValue = Scalar | list[Any]
# Runs the CAD build of a record file into a directory and returns its summary (see ``CadResult``).
type CadRunner = Callable[[Path, Path], "CadResult"]


class ChangeError(ValueError):
    """The request is invalid or cannot be applied; nothing was changed."""


class RevisionConflict(ChangeError):
    """The request was made against a revision that is no longer the current one."""


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Operation(_Model):
    op: Literal["set_parameter"]
    target: str = Field(min_length=1)  # parameter name
    value: ParameterValue
    unit: str | None = None  # required when the parameter has a unit; converted to the parameter's unit
    # Set when the value came from the system's suggestion (ADR-0031): the value is then stored as ``selected``, never
    # as ``specified``, so a heuristic's value is never mistaken for an engineer's decision.
    suggested: str | None = None


class ChangeRequest(_Model):
    schema_version: int
    id: UUID
    record: UUID  # the record's persistent identity
    expected_revision: int = Field(ge=1)
    description: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    proposed_by: str = Field(min_length=1)  # member ID (a person or an agent)
    operations: list[Operation] = Field(min_length=1)
    preserve: list[str] = []  # parameters (given or derived) the change must not alter


class CadResult(_Model):
    exit_code: int
    failed: list[str] = []
    inconclusive: list[str] = []
    files_sha256: dict[str, str] = {}
    freecad_version: str | None = None
    geometry_signature: str | None = None

    @property
    def ok(self) -> bool:
        return self.exit_code == 0


class ParameterChange(_Model):
    name: str
    before: Any
    after: Any
    unit: str
    status: str  # after the change


class PartChange(_Model):
    name: str
    uuid: UUID
    change: Literal["added", "removed", "changed"]
    fields: list[str] = []
    mass_kg_before: float | None = None
    mass_kg_after: float | None = None


class VerdictChange(_Model):
    check: str
    before: str | None
    after: str | None


class Proposal(_Model):
    schema_version: int
    request: ChangeRequest
    base_revision: int
    proposed_at: datetime
    record_sha256: str
    plan_sha256: str
    parameters: list[ParameterChange]
    parts: list[PartChange]
    verdicts: list[VerdictChange]
    checks: list[CheckResult]
    cad: CadResult | None = None
    impact: Impact | None = None  # connected parts, for a system (ADR-0030)
    suggestion: Suggestion | None = None  # follow-on changes, when the change set is incomplete (ADR-0031)

    @property
    def approvable(self) -> bool:
        return not any(c.failed for c in self.checks) and (self.cad is None or self.cad.ok)


class Revision(_Model):
    schema_version: int
    record: UUID
    record_id: str
    number: int = Field(ge=1)
    parent: int | None
    change: UUID | None  # None for the baseline
    description: str
    record_sha256: str
    plan_sha256: str  # the design state checks and evidence belong to
    approved_by: str
    approved_at: datetime
    checks: list[CheckResult]
    cad: CadResult | None = None
    parts: dict[str, UUID] = {}  # a system's parts: subsystem ID -> record UUID (ADR-0031)


@dataclass(frozen=True)
class Assessment:
    ekm: EkmRecord  # the record, or the system record
    plans: dict[str, Plan]  # by subsystem ID; "" for a single record
    checks: list[CheckResult]
    parameters: dict[str, Parameter]  # a part's as "<subsystem>.<name>"
    system: SystemResult | None = None

    @property
    def fingerprint(self) -> str:
        """The design state: the plan's fingerprint (ADR-0028), or for a system that of all its parts' plans."""
        if self.system is None:
            return design_fingerprint(self.plans[""])
        states = {sid: design_fingerprint(plan) for sid, plan in sorted(self.plans.items())}
        return hashlib.sha256(json.dumps(states, sort_keys=True).encode("utf-8")).hexdigest()


def connected_impact(
    before: Assessment, after: Assessment, content: Content, rule_sets: Mapping[str, RuleSet]
) -> Impact | None:
    """The impact on connected parts (ADR-0030), with the parts' own error checks the change makes fail and the part
    values that could fix them (ADR-0031)."""
    if before.system is None or after.system is None:
        return None
    failed_before = {c.id for c in before.checks if c.failed}
    own = []
    for c in after.checks:
        sid, _, local = c.id.partition(".")
        if sid == "arrangement" and local.startswith(f"{CONNECTED}.") and c.failed and c.id not in failed_before:
            # A body of the system not joined to the rest: traced in the subsystem its first part belongs to.
            part = local.removeprefix(f"{CONNECTED}.")
            owner = max((s for s in after.system.subsystems if part.startswith(f"{s}-")), key=len, default=None)
            if owner is not None:
                sid, local = owner, f"{CONNECTED}.{part.removeprefix(f'{owner}-')}"
        if not c.failed or c.id in failed_before or sid not in after.system.subsystems:
            continue
        if local == CHECK_PREFIX:
            continue  # the overall acceptance result: its failed rules are listed
        sub = after.system.subsystems[sid]
        names, note = check_inputs(local, sub.ekm, sub.data, content, rule_sets)
        system = f"{after.system.system.id}."
        traced = [n.removeprefix(system) if n.startswith(system) else f"{sid}.{n}" for n in names]
        own.append(PartCheck(check=c.id, detail=c.detail, change_one_of=traced, inputs=traced, note=note))
    return analyse(before.system, after.system, own)


def is_bundle(data: Mapping[str, Any]) -> bool:
    return set(data) == {"system", "records"}


def bundle(system: Mapping[str, Any], records: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """The revision data of a system record and its subsystem records (by subsystem ID). The system's subsystem
    files are named ``<subsystem>.json`` (ADR-0032), so a checkout is a directory that builds as it is."""
    normalised = json.loads(canonical(system))
    for sub in normalised.get("subsystems", []):
        sub["record"] = f"{sub['id']}.json"
    return {"system": normalised, "records": {k: json.loads(canonical(v)) for k, v in records.items()}}


def canonical(data: Mapping[str, Any]) -> bytes:
    """The record's source data as canonical JSON (sorted keys, no spaces): its hash identifies its content."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode("utf-8")


def sha256(data: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical(data)).hexdigest()


def assess(data: Mapping[str, Any], content: Content, rule_sets: Mapping[str, RuleSet]) -> Assessment:
    """Compose, derive and plan the record, and run the checks that need no CAD worker: rule constraints, assumed
    values, designations and the acceptance rule sets on the plan's geometry facts. A bundle is assessed as a system:
    the system's checks (its rules, its parts' failed rules, the interfaces) and each part's plan and acceptance."""
    if is_bundle(data):
        return _assess_system(data, content, rule_sets)
    try:
        ekm, evaluation = derive(content.compose(data), content.packages)
        if ekm.subsystems:
            raise ChangeError("a system record (it has subsystems): change its subsystem records")
        built = build(ekm, content.library)
        plan = build_plan(ekm, built)
    except ChangeError:
        raise
    except ValueError as exc:
        raise ChangeError(f"the design cannot be built: {exc}") from exc
    checks = rule_checks(ekm, evaluation, content.packages)
    checks.append(designation_check(ekm, content.policies))
    checks += selection_checks(ekm, content.bases)
    checks.append(hidden_values_check(ekm))
    checks += acceptance_checks(ekm, plan, rule_sets)
    joint = JointGap.of(content.bases, ekm.project_basis)
    checks += connectivity_checks(plan, joint, None, CheckStatus.INCONCLUSIVE, "this design")[0]
    checks += _joint_checks(ekm, built, plan, joint)
    return Assessment(ekm, {"": plan}, checks, dict(ekm.parameters))


def _joint_checks(ekm: EkmRecord, built: Built, plan: Plan, joint: JointGap) -> list[CheckResult]:
    """The declared joints on the plan (ADR-0034): a joint whose parts are certainly apart fails before any CAD."""
    geometry = PlanGeometry.of(plan, joint.mm)
    declared = joints.resolve(ekm, built.element_parts, plan, geometry, built.joints)
    return joints.joint_checks(ekm, declared, geometry, joint, None, CheckStatus.INCONCLUSIVE)


def _assess_system(data: Mapping[str, Any], content: Content, rule_sets: Mapping[str, RuleSet]) -> Assessment:
    """All parts use the system's content (one domain per system in this slice, ADR-0030)."""
    try:
        result = resolve_system_data(data["system"], data["records"], lambda _domain: content)
        builts = {sid: build(s.ekm, content.library) for sid, s in result.subsystems.items()}
        plans = {sid: build_plan(s.ekm, builts[sid]) for sid, s in result.subsystems.items()}
    except ValueError as exc:
        raise ChangeError(f"the system cannot be resolved: {exc}") from exc
    checks = list(result.checks)
    for sid, s in result.subsystems.items():
        # Every part is checked as iaiep-build checks it before the CAD worker: its rules (all of them, not only
        # the failed ones the system lists), designations, catalogue selections, named values, the structural check
        # and its acceptance rule sets (ADR-0032).
        structure, _ = stiffener_checks(s.ekm, plans[sid], content.bases)
        own = [
            *rule_checks(s.ekm, s.evaluation, content.packages),
            designation_check(s.ekm, content.policies),
            *selection_checks(s.ekm, content.bases),
            hidden_values_check(s.ekm),
            structure,
            *acceptance_checks(s.ekm, plans[sid], rule_sets),
            *_joint_checks(s.ekm, builts[sid], plans[sid], JointGap.of(content.bases, s.ekm.project_basis)),
        ]
        checks += [c.model_copy(update={"id": f"{sid}.{c.id}"}) for c in own]
    if any(sub.placement is not None for sub in result.system.subsystems):
        # The whole system is one body (ADR-0033); without the CAD model only certain gaps are found.
        _, arranged = arrangement_plan(result.system, {sid: (s.ekm, content) for sid, s in result.subsystems.items()})
        checks += arrangement_connectivity(arranged, JointGap.of(content.bases, result.system.project_basis), None)
    checks = list({c.id: c for c in reversed(checks)}.values())[::-1]  # a part's failed rule is listed once
    parameters = dict(result.system.parameters)
    for sid, s in result.subsystems.items():
        parameters |= {f"{sid}.{n}": p for n, p in s.ekm.parameters.items()}
    return Assessment(result.system, plans, checks, parameters, result)


class RevisionStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def record_dir(self, record: UUID) -> Path:
        return self.root / str(record)

    def _revision_dir(self, record: UUID, number: int) -> Path:
        return self.record_dir(record) / "revisions" / f"{number:04d}"

    def change_dir(self, record: UUID, change: UUID) -> Path:
        return self.record_dir(record) / "changes" / str(change)

    def find_change(self, change: UUID) -> tuple[UUID, Path]:
        found = sorted(self.root.glob(f"*/changes/{change}"))
        if not found:
            raise ChangeError(f"no open change request {change}")
        return UUID(found[0].parents[1].name), found[0]

    def revisions(self, record: UUID) -> list[Revision]:
        base = self.record_dir(record) / "revisions"
        if not base.is_dir():
            return []
        out = []
        for d in sorted(p for p in base.iterdir() if p.is_dir()):
            rev = Revision.model_validate_json((d / "revision.json").read_text(encoding="utf-8"))
            self._verified(d, rev)
            out.append(rev)
        return out

    def latest(self, record: UUID) -> Revision | None:
        revs = self.revisions(record)
        return revs[-1] if revs else None

    def record_data(self, record: UUID, number: int) -> dict[str, Any]:
        d = self._revision_dir(record, number)
        if not d.is_dir():
            raise ChangeError(f"record {record} has no revision {number}")
        rev = Revision.model_validate_json((d / "revision.json").read_text(encoding="utf-8"))
        data: dict[str, Any] = json.loads(self._verified(d, rev))
        return data

    def commit(self, data: Mapping[str, Any], revision: Revision) -> Revision:
        """Write a new revision once. A revision of that number that exists already is never overwritten."""
        if sha256(data) != revision.record_sha256:
            raise ChangeError("the record does not match the revision's hash")
        d = self._revision_dir(revision.record, revision.number)
        d.parent.mkdir(parents=True, exist_ok=True)
        try:
            d.mkdir()
        except FileExistsError as exc:
            raise RevisionConflict(f"revision {revision.number} of {revision.record} exists already") from exc
        for name, body in (("record.json", canonical(data)), ("revision.json", revision.model_dump_json(indent=2))):
            path = d / name
            path.write_bytes(body if isinstance(body, bytes) else body.encode("utf-8"))
            os.chmod(path, 0o444)
        return revision

    def systems_of(self, record: UUID) -> list[tuple[Revision, str]]:
        """The systems whose current revision has the record as a part, with its subsystem ID ("used in")."""
        found: list[tuple[Revision, str]] = []
        if not self.root.is_dir():
            return found
        for d in sorted(self.root.iterdir()):
            try:
                other = UUID(d.name)
            except ValueError:
                continue
            latest = self.latest(other) if other != record else None
            if latest is not None:
                found += [(latest, sid) for sid, part in latest.parts.items() if part == record]
        return found

    def log(self, record: UUID, event: str, **details: Any) -> None:
        path = self.record_dir(record) / "log.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        entry = {"at": _now().isoformat(timespec="seconds"), "event": event, **details}
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, default=str) + "\n")

    def events(self, record: UUID) -> list[dict[str, Any]]:
        path = self.record_dir(record) / "log.jsonl"
        if not path.is_file():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]

    @staticmethod
    def _verified(d: Path, rev: Revision) -> bytes:
        body = (d / "record.json").read_bytes()
        if hashlib.sha256(body).hexdigest() != rev.record_sha256:
            raise ChangeError(f"revision {rev.number} of {rev.record}: record.json was changed after approval")
        return body


def approver(organisation: Organisation, member_id: str) -> str:
    """The member, if it is a person holding approval authority (v4 §11.2, AD-12); otherwise refused."""
    member = next((m for m in organisation.members if m.id == member_id), None)
    if member is None:
        raise ChangeError(f"{member_id!r} is not a member of the organisation")
    roles = {r.id: r for r in organisation.roles}
    held = {p for r in member.roles if r in roles for p in roles[r].permissions}
    if member.kind != "human" or APPROVAL not in held:
        raise ChangeError(f"{member_id} may not approve: needs a person holding {APPROVAL}")
    return member.id


def baseline(
    store: RevisionStore,
    data: Mapping[str, Any],
    content: Content,
    rule_sets: Mapping[str, RuleSet],
    approved_by: str,
    organisation: Organisation,
    cad: CadRunner | None = None,
) -> Revision:
    """Revision 1 of a record that has none: checked and approved like a change."""
    who = approver(organisation, approved_by)
    a = assess(data, content, rule_sets)
    ekm = a.ekm
    if store.revisions(ekm.uuid):
        raise ChangeError(f"record {ekm.id} has revisions already: change it with a change request")
    _refuse_owned(store, ekm.uuid, ekm.id)
    parts = _parts(store, data)
    cad_result = _run_cad(cad, data, a, store.record_dir(ekm.uuid) / "baseline")
    _refuse_failures(a.checks, cad_result, "the baseline")
    rev = Revision(
        schema_version=SCHEMA_VERSION,
        record=ekm.uuid,
        record_id=ekm.id,
        number=1,
        parent=None,
        change=None,
        description="baseline",
        record_sha256=sha256(data),
        plan_sha256=a.fingerprint,
        approved_by=who,
        approved_at=_now(),
        checks=a.checks,
        cad=cad_result,
        parts=parts,
    )
    store.commit(data, rev)
    store.log(ekm.uuid, "baseline", revision=1, by=who)
    return rev


def propose(
    store: RevisionStore,
    request: ChangeRequest,
    content: Content,
    rule_sets: Mapping[str, RuleSet],
    organisation: Organisation,
    cad: CadRunner | None = None,
) -> Proposal:
    """Apply the request to a working copy of the current revision, build and check it, and write the report. The
    current revision is not touched. Raises ``RevisionConflict`` if the request expects another revision."""
    if request.schema_version != SCHEMA_VERSION:
        raise ChangeError(f"unsupported change request schema_version {request.schema_version}")
    if not any(m.id == request.proposed_by for m in organisation.members):
        raise ChangeError(f"{request.proposed_by!r} is not a member of the organisation")
    _refuse_owned(store, request.record, str(request.record))
    current = _current(store, request)
    work = store.change_dir(request.record, request.id)
    if work.exists():
        raise ChangeError(f"change request {request.id} is open already")
    before_data = store.record_data(request.record, current.number)
    before = assess(before_data, content, rule_sets)
    after_data = apply(before_data, before, request)
    after = assess(after_data, content, rule_sets)
    checks = [*after.checks, *_preserved(request, before.parameters, after.parameters)]
    work.mkdir(parents=True)
    (work / "request.json").write_text(request.model_dump_json(indent=2), encoding="utf-8")
    (work / "record.json").write_bytes(canonical(after_data))
    proposal = Proposal(
        schema_version=SCHEMA_VERSION,
        request=request,
        base_revision=current.number,
        proposed_at=_now(),
        record_sha256=sha256(after_data),
        plan_sha256=after.fingerprint,
        parameters=_parameter_changes(before.parameters, after.parameters),
        parts=[c for sid in after.plans for c in _part_changes(before.plans.get(sid), after.plans[sid], sid)],
        verdicts=_verdict_changes(current.checks, checks),
        checks=checks,
        cad=_run_cad(cad, after_data, after, work),
        impact=(impact := connected_impact(before, after, content, rule_sets)),
        suggestion=_suggestion(after_data, before, request, content, rule_sets)
        if impact and not impact.closed
        else None,
    )
    if proposal.suggestion is not None and proposal.suggestion.operations:
        (work / "suggested-request.toml").write_text(suggested_request(request, proposal.suggestion), encoding="utf-8")
    (work / "proposal.json").write_text(proposal.model_dump_json(indent=2), encoding="utf-8")
    (work / "report.md").write_text(report_markdown(proposal), encoding="utf-8")
    store.log(request.record, "proposed", change=request.id, base=current.number, by=request.proposed_by)
    return proposal


def _suggestion(
    data: Mapping[str, Any],
    before: Assessment,
    request: ChangeRequest,
    content: Content,
    rule_sets: Mapping[str, RuleSet],
) -> Suggestion:
    from iaiep.suggest import suggest  # iaiep.suggest builds on this module

    return suggest(data, before, request, content, rule_sets)


def suggested_request(request: ChangeRequest, s: Suggestion) -> str:
    """The request with the suggested follow-on changes added, as TOML for the engineer to review and propose. It
    has a new ID; the suggested operations carry their reason as a comment."""
    lines = [
        "# Suggested change request (ADR-0031): the engineer's operations plus suggested follow-on changes.",
        f"# {'Completes' if s.closed else 'Does NOT complete'} the change set. Review every value before proposing it.",
        *[f"# Left open: {o}" for o in s.open],
        f"schema_version = {request.schema_version}",
        f'id = "{uuid.uuid4()}"',
        f'record = "{request.record}"',
        f"expected_revision = {request.expected_revision}",
        f"description = {json.dumps(request.description)}",
        f"rationale = {json.dumps(request.rationale + ' (with suggested follow-on changes)')}",
        f"proposed_by = {json.dumps(request.proposed_by)}",
        f"preserve = {json.dumps(request.preserve)}",
    ]
    ops = [(o.target, o.value, o.unit, o.suggested) for o in request.operations]
    ops += [(o.target, o.value, o.unit, o.reason) for o in s.operations]
    for target, value, unit, suggested in ops:
        lines += ["", "[[operations]]", 'op = "set_parameter"']
        lines += [f"target = {json.dumps(target)}", f"value = {json.dumps(value)}"]
        if unit:
            lines.append(f"unit = {json.dumps(unit)}")
        if suggested:
            lines.append(f"suggested = {json.dumps(suggested)}  # remove this line if you decide the value yourself")
    return "\n".join(lines) + "\n"


def approve(store: RevisionStore, change: UUID, approved_by: str, organisation: Organisation) -> Revision:
    """Commit the working copy as the next revision. Refused if the base revision is no longer current, a check
    failed, or the approver lacks authority; a refused approval leaves the working copy for review."""
    who = approver(organisation, approved_by)
    record, work = store.find_change(change)
    proposal = Proposal.model_validate_json((work / "proposal.json").read_text(encoding="utf-8"))
    data: dict[str, Any] = json.loads((work / "record.json").read_bytes())
    if sha256(data) != proposal.record_sha256:
        raise ChangeError(f"change {change}: the working copy was changed after it was checked; propose again")
    current = _current(store, proposal.request)
    _refuse_failures(proposal.checks, proposal.cad, f"change {change}")
    rev = Revision(
        schema_version=SCHEMA_VERSION,
        record=record,
        record_id=str(data["system"]["id"] if is_bundle(data) else data["id"]),
        number=current.number + 1,
        parent=current.number,
        change=change,
        description=proposal.request.description,
        record_sha256=proposal.record_sha256,
        plan_sha256=proposal.plan_sha256,
        approved_by=who,
        approved_at=_now(),
        checks=proposal.checks,
        cad=proposal.cad,
        parts=current.parts,
    )
    store.commit(data, rev)
    archive = store.record_dir(record) / "approved" / str(change)
    archive.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(work, archive)
    store.log(record, "approved", change=change, revision=rev.number, by=who)
    return rev


def reject(store: RevisionStore, change: UUID, by: str, reason: str, organisation: Organisation) -> None:
    """Discard the working copy; the current revision is unchanged. Recorded in the audit log."""
    if not any(m.id == by for m in organisation.members):
        raise ChangeError(f"{by!r} is not a member of the organisation")
    record, work = store.find_change(change)
    shutil.rmtree(work)
    store.log(record, "rejected", change=change, by=by, reason=reason)


def apply(data: Mapping[str, Any], current: Assessment, request: ChangeRequest) -> dict[str, Any]:
    """The source data with the request's operations applied (a new dict; ``data`` is not changed). In a bundle a
    target ``<subsystem>.<name>`` is written to that part's record, a plain name to the system record."""
    if request.record != current.ekm.uuid:
        raise ChangeError(f"the request is for record {request.record}, not {current.ekm.uuid}")
    out = json.loads(canonical(data))
    for op in request.operations:
        if op.target in request.preserve:
            raise ChangeError(f"{op.target} is both changed and preserved")
        p = current.parameters.get(op.target)
        if p is None:
            raise ChangeError(f"no parameter {op.target!r}")
        if p.status is Status.DERIVED:
            raise ChangeError(f"{op.target} is derived by {p.rule}: change the values it is derived from")
        record, name = out, op.target
        if is_bundle(out):
            sid, _, rest = op.target.rpartition(".")
            record, name = (out["records"][sid], rest) if sid else (out["system"], op.target)
        params = record.setdefault("parameters", {})
        provenance = (
            {
                "status": Status.SELECTED.value,
                "rationale": f"suggested by the system (heuristic, ADR-0031): {op.suggested}; accepted in change "
                f"request {request.id} by {request.proposed_by}",
            }
            if op.suggested
            else {"status": Status.SPECIFIED.value, "source": f"change request {request.id}: {request.rationale}"}
        )
        params[name] = {"value": _value(op, p.value, p.unit), **({"unit": p.unit} if p.unit else {}), **provenance}
    return dict(out)


def report_markdown(p: Proposal) -> str:
    r = p.request
    failed = [c for c in p.checks if c.failed]
    lines = [
        f"# Change request {r.id}",
        "",
        f"- Record {r.record}, based on revision {p.base_revision}; proposed by {r.proposed_by} at "
        f"{p.proposed_at.isoformat(timespec='seconds')}",
        f"- {r.description}. Rationale: {r.rationale}",
        f"- **{'Ready for approval' if p.approvable else 'CANNOT BE APPROVED'}**: {len(failed)} failed checks"
        + (
            ""
            if p.cad is None
            else f"; CAD build exit code {p.cad.exit_code}, failed: {', '.join(p.cad.failed) or 'none'}"
        ),
        "",
        *_suggested_markdown(r),
        "## Parameters",
        "",
        "| Parameter | Before | After | Unit | Status |",
        "|:---|:---|:---|:---|:---|",
        *[f"| {c.name} | {show(c.before)} | {show(c.after)} | {c.unit} | {c.status} |" for c in p.parameters],
        "",
        "## Parts",
        "",
        "| Part | Change | Fields | Mass before kg | Mass after kg |",
        "|:---|:---|:---|:---|:---|",
        *[
            f"| {c.name} | {c.change} | {', '.join(c.fields)} | {show(c.mass_kg_before)} | {show(c.mass_kg_after)} |"
            for c in p.parts
        ],
        "",
        *(impact_markdown(p.impact) if p.impact else []),
        *(suggestion_markdown(p.suggestion) if p.suggestion else []),
        "## Verdicts that changed",
        "",
        "| Check | Before | After |",
        "|:---|:---|:---|",
        *[f"| {v.check} | {v.before or '-'} | {v.after or '-'} |" for v in p.verdicts],
        "",
        "## Failed and inconclusive checks",
        "",
        *[
            f"- {c.status.value.upper()} {c.id}: {c.detail}"
            for c in p.checks
            if c.failed or c.warned or c.status is CheckStatus.INCONCLUSIVE
        ],
        "",
    ]
    return "\n".join(lines)


def _refuse_owned(store: RevisionStore, record: UUID, name: str) -> None:
    """A part of a system is changed only through the system, so the system's interfaces are always checked."""
    owners = store.systems_of(record)
    if owners:
        listed = ", ".join(f"{rev.record_id} ({rev.record}, revision {rev.number}) as {sid}" for rev, sid in owners)
        sid = owners[0][1]
        raise ChangeError(
            f"{name} is a part of {listed}: change it through the system, naming its values as {sid}.<name>, so "
            "that the connected parts are checked (ADR-0031)"
        )


def _parts(store: RevisionStore, data: Mapping[str, Any]) -> dict[str, UUID]:
    """A system's parts. Each part belongs to one system only, and a part with its own approved revisions joins
    with exactly its current approved record; from then on it is changed through the system."""
    if not is_bundle(data):
        return {}
    parts = {sid: UUID(str(r["uuid"])) for sid, r in data["records"].items()}
    twice = sorted(str(u) for u in set(parts.values()) if list(parts.values()).count(u) > 1)
    if twice:
        raise ChangeError(f"a record is a part twice: {', '.join(twice)}")
    for sid, part in parts.items():
        owners = store.systems_of(part)
        if owners:
            rev, other = owners[0]
            raise ChangeError(
                f"part {sid} ({part}) is already part {other} of {rev.record_id}: a record belongs to one system; "
                "a design used in several places needs its own identity per place (or a library item)"
            )
        own = store.latest(part)
        if own is not None and own.record_sha256 != sha256(data["records"][sid]):
            raise ChangeError(
                f"part {sid} differs from its own approved revision {own.number}: approve that change first, or "
                "take the approved record into the system"
            )
    return parts


def _suggested_markdown(r: ChangeRequest) -> list[str]:
    ops = [o for o in r.operations if o.suggested]
    if not ops:
        return []
    return [
        "## Values the system suggested (heuristic, ADR-0031): review each",
        "",
        "They are stored as `selected`, not `specified`: accepted suggestions, not engineering decisions.",
        "",
        *[f"- `{o.target}` = {show(o.value)}{' ' + o.unit if o.unit else ''}: {o.suggested}" for o in ops],
        "",
    ]


def _current(store: RevisionStore, request: ChangeRequest) -> Revision:
    current = store.latest(request.record)
    if current is None:
        raise ChangeError(f"record {request.record} has no revision: make a baseline first")
    if current.number != request.expected_revision:
        store.log(
            request.record, "refused", change=request.id, expected=request.expected_revision, current=current.number
        )
        raise RevisionConflict(
            f"the request expects revision {request.expected_revision}, but revision {current.number} is current: "
            "refresh and propose again"
        )
    return current


def _value(op: Operation, current: Any, unit: str) -> ParameterValue:
    numeric = isinstance(current, (int, float)) and not isinstance(current, bool)
    numbers = isinstance(current, list) and all(
        isinstance(v, (int, float)) and not isinstance(v, bool) for v in current
    )
    if numeric or numbers:
        if unit and op.unit is None:
            raise ChangeError(f"{op.target}: give the unit (the parameter is in {unit})")
        values = op.value if isinstance(op.value, list) else [op.value]
        if (numbers != isinstance(op.value, list)) or any(
            isinstance(v, bool) or not isinstance(v, (int, float)) for v in values
        ):
            raise ChangeError(f"{op.target}: needs {'a list of numbers' if numbers else 'a number'}")
        converted: list[float | int] = []
        for v in values:
            assert isinstance(v, (int, float))  # checked above
            if (op.unit or "") == unit:
                converted.append(v)  # already in the parameter's unit: kept as given
                continue
            c = convert(float(v), op.unit, unit)
            if c is None:
                raise ChangeError(f"{op.target}: {op.unit!r} cannot be converted to {unit!r}")
            converted.append(c)
        return converted if numbers else converted[0]
    if type(op.value) is not type(current):
        raise ChangeError(f"{op.target}: needs a {type(current).__name__}, not {type(op.value).__name__}")
    if op.unit not in (None, unit):
        raise ChangeError(f"{op.target}: has no unit {op.unit!r}")
    return op.value


def _preserved(
    request: ChangeRequest, before: Mapping[str, Parameter], after: Mapping[str, Parameter]
) -> list[CheckResult]:
    checks = []
    for name in request.preserve:
        a, b = before.get(name), after.get(name)
        if a is None:
            checks.append(_check(f"change.preserve.{name}", False, "no such parameter"))
            continue
        same = b is not None and a.value == b.value
        detail = f"{show(a.value)} {a.unit}".strip() + ("" if same else f" -> {show(b.value if b else None)}")
        checks.append(_check(f"change.preserve.{name}", same, detail))
    return checks


def _parameter_changes(before: Mapping[str, Parameter], after: Mapping[str, Parameter]) -> list[ParameterChange]:
    names = sorted(set(before) | set(after))
    out = []
    for n in names:
        a, b = before.get(n), after.get(n)
        if (a.value if a else None) != (b.value if b else None):
            given = b or a
            unit = given.unit if given else ""
            status = b.status.value if b else "removed"
            out.append(
                ParameterChange(
                    name=n, before=a.value if a else None, after=b.value if b else None, unit=unit, status=status
                )
            )
    return out


def _part_changes(before: Plan | None, after: Plan, subsystem: str = "") -> list[PartChange]:
    prefix = f"{subsystem}." if subsystem else ""
    old = {p.uuid: p.model_copy(update={"name": prefix + p.name}) for p in (before.parts if before else [])}
    new = {p.uuid: p.model_copy(update={"name": prefix + p.name}) for p in after.parts}
    out = []
    for uid in [*old, *(u for u in new if u not in old)]:
        a, b = old.get(uid), new.get(uid)
        if a is not None and b is not None:
            da, db = a.model_dump(), b.model_dump()
            fields = sorted(k for k in da.keys() | db.keys() if da.get(k) != db.get(k))
            if not fields:
                continue
            out.append(
                PartChange(
                    name=b.name,
                    uuid=uid,
                    change="changed",
                    fields=fields,
                    mass_kg_before=_mass(a),
                    mass_kg_after=_mass(b),
                )
            )
        elif a is not None:
            out.append(PartChange(name=a.name, uuid=uid, change="removed", mass_kg_before=_mass(a)))
        elif b is not None:
            out.append(PartChange(name=b.name, uuid=uid, change="added", mass_kg_after=_mass(b)))
    return out


def _mass(part: Any) -> float | None:
    density = getattr(part, "density_kg_m3", None)
    if density is None:
        return None
    try:
        return round(volume(part) * float(density) * 1e-9, 3)
    except (TypeError, ValueError):
        return None


def _verdict_changes(before: Sequence[CheckResult], after: Sequence[CheckResult]) -> list[VerdictChange]:
    a = {c.id: c.status.value for c in before}
    b = {c.id: c.status.value for c in after}
    return [
        VerdictChange(check=i, before=a.get(i), after=b.get(i))
        for i in sorted(a.keys() | b.keys())
        if a.get(i) != b.get(i)
    ]


def _run_cad(cad: CadRunner | None, data: Mapping[str, Any], a: Assessment, work: Path) -> CadResult | None:
    """Build the record, or every part of a system that has geometry (with the values the system drives into it)."""
    if cad is None:
        return None
    work.mkdir(parents=True, exist_ok=True)
    if a.system is None:
        record = work / "record.json"
        record.write_bytes(canonical(data))
        return cad(record, work / "build")
    results: dict[str, CadResult] = {}
    for sid, sub in a.system.subsystems.items():
        if not sub.ekm.elements:
            continue  # values only, nothing to build
        record = work / "records" / f"{sid}.json"
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_bytes(canonical(sub.data))
        results[sid] = cad(record, work / "build" / sid)
    return CadResult(
        exit_code=max((r.exit_code for r in results.values()), default=0),
        failed=[f"{sid}.{c}" for sid, r in results.items() for c in r.failed],
        inconclusive=[f"{sid}.{c}" for sid, r in results.items() for c in r.inconclusive],
        files_sha256={f"{sid}/{n}": h for sid, r in results.items() for n, h in r.files_sha256.items()},
        freecad_version=next((r.freecad_version for r in results.values() if r.freecad_version), None),
        geometry_signature=None,
    )


def _refuse_failures(checks: Sequence[CheckResult], cad: CadResult | None, what: str) -> None:
    failed = [c.id for c in checks if c.failed]
    if cad is not None and not cad.ok:
        failed += [f"CAD build (exit code {cad.exit_code}): {', '.join(cad.failed) or 'no result'}"]
    if failed:
        raise ChangeError(f"{what} cannot be approved, checks failed: {', '.join(failed)}")


def _check(check_id: str, ok: bool, detail: str) -> CheckResult:
    status = CheckStatus.PASS if ok else CheckStatus.FAIL
    return CheckResult(id=check_id, status=status, detail=detail, source="change request")


def show(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.4g}"
    if isinstance(value, list):
        return "[" + ", ".join(show(v) for v in value) + "]"
    return str(value)


def _now() -> datetime:
    return datetime.now(UTC)
