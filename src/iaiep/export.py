"""The model of a design for agents to read (ADR-0032): one generated, read-only JSON file.

The truth is the revision store: a system record and one record per part, each its own file. An agent should not
have to compose patterns, design basis, rules and drives to know what the design *is*, so ``export`` writes the
resolved design at one revision: every value with its unit, status, source and **how to change it** (the change
target, or for a derived or driven value the values a person sets behind it), every part with identity, designation,
material, mass and size, the geometry facts, the interfaces, and every check with its verdict, whether its criterion
is approved, its severity, and what was **not run**. It carries the revision and the hashes, so a change request made
from it names the revision it expects and is refused if the design has moved on (ADR-0029).

An agent proposes changes as change requests against the ``change_target`` names; it never edits the export or the
records. The export is written under the store (git-ignored) and carries the data classification: whether an agent
may send it to a cloud model is decided by the model-routing policy (Appendix C.1, C.2), not by this file.
"""

from collections import Counter
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from iaiep import revisions as rv
from iaiep.acceptance import RuleSet
from iaiep.cad import plan_geometry as pg
from iaiep.cad.dependencies import given_inputs
from iaiep.cad.facts import geometry_facts
from iaiep.cad.plan import Plan
from iaiep.cad.system import _report as system_report
from iaiep.checks import CheckResult, CheckStatus
from iaiep.ekm.content import Content
from iaiep.ekm.model import EkmRecord, Parameter

SCHEMA = "iaiep.design-model/1"


def export(
    store: rv.RevisionStore,
    record: UUID,
    content: Content,
    rule_sets: Mapping[str, RuleSet],
    number: int | None = None,
) -> dict[str, Any]:
    """The resolved design of ``record`` at revision ``number`` (default: the current one)."""
    latest = store.latest(record)
    if latest is None:
        raise rv.ChangeError(f"record {record} has no revision")
    rev = next((r for r in store.revisions(record) if r.number == (number or latest.number)), None)
    if rev is None:
        raise rv.ChangeError(f"record {record} has no revision {number}")
    data = store.record_data(record, rev.number)
    a = rv.assess(data, content, rule_sets)
    model: dict[str, Any] = {
        "schema": SCHEMA,
        "notice": "GENERATED, READ-ONLY. Change the design only with a change request against change_target names "
        f"and expected_revision = {latest.number}; approval is by a person (ADR-0029 to ADR-0032).",
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "record": {"uuid": str(record), "id": rev.record_id, "data_classification": a.ekm.data_classification},
        "revision": {
            "number": rev.number,
            "current": rev.number == latest.number,
            "record_sha256": rev.record_sha256,
            "design_fingerprint": a.fingerprint,
            "approved_by": rev.approved_by,
            "approved_at": rev.approved_at.isoformat(timespec="seconds"),
        },
    }
    if a.system is None:
        model["parts"] = {"": _part(a.ekm, a.plans[""], "")}
    else:
        model["system"] = system_report(a.system, Path(f"revision {rev.number}"), {})
        model["system"]["parameters"] = _parameters(a.system.system, "", a.ekm.id)
        model["parts"] = {sid: _part(s.ekm, a.plans[sid], sid, a.ekm.id) for sid, s in a.system.subsystems.items()}
        model["interfaces"] = _interfaces(a)
    model["checks"] = [c.model_dump(mode="json") for c in a.checks]
    model["cad"] = _cad(rev)
    model["summary"] = _summary(a.checks, rev)
    return model


def _parameters(ekm: EkmRecord, prefix: str, system_id: str | None = None) -> dict[str, Any]:
    return {name: _parameter(ekm, name, p, prefix, system_id) for name, p in sorted(ekm.parameters.items())}


def _parameter(ekm: EkmRecord, name: str, p: Parameter, prefix: str, system_id: str | None) -> dict[str, Any]:
    entry: dict[str, Any] = {"value": p.value, "unit": p.unit, "status": p.status.value}
    entry |= {k: v for k, v in (("source", p.source), ("rule", p.rule), ("rationale", p.rationale)) if v}
    qualified = f"{prefix}.{name}" if prefix else name
    if not p.inputs:
        entry["change_target"] = qualified
        return entry
    entry["change_target"] = None
    targets = []
    for n in given_inputs(ekm, [name]):
        system, _, rest = n.partition(".")
        targets.append(rest if system_id and system == system_id and rest else f"{prefix}.{n}" if prefix else n)
    entry["change_instead"] = list(dict.fromkeys(targets))
    return entry


def _part(ekm: EkmRecord, plan: Plan, sid: str, system_id: str | None = None) -> dict[str, Any]:
    return {
        "uuid": str(ekm.uuid),
        "id": ekm.id,
        "based_on": ekm.based_on,
        "designations": {str(k): v for k, v in ekm.designations.items()},
        "design_basis": ekm.design_basis,
        "parameters": _parameters(ekm, sid, system_id),
        "components": [{"id": c.id, "item": c.item, "revision": c.revision} for c in ekm.components],
        "parts": [_built(p) for p in plan.parts],
        "facts": {k: {"value": f.value, "unit": f.unit, "origin": f.origin} for k, f in geometry_facts(plan).items()},
    }


def _built(part: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "uuid": str(part.uuid),
        "name": part.name,
        "op": part.op,
        "role": getattr(part, "role", None),
        "designation": getattr(part, "reference_designation", None),
        "assembly": getattr(part, "assembly", None),
        "material": getattr(part, "material", None),
        "mass_kg": rv._mass(part),
    }
    try:
        b = pg.box(part)
        entry["box_mm"] = [round(v, 3) for v in b]
    except (TypeError, ValueError, AttributeError):
        entry["box_mm"] = None
    return entry


def _interfaces(a: rv.Assessment) -> list[dict[str, Any]]:
    assert a.system is not None
    checks = {c.id: c for c in a.checks}
    out = []
    for i in a.system.system.interfaces:
        verdicts = [checks.get(f"interface.{i.id}.{n}") for n in range(1, len(i.constraints) + 1)]
        out.append(
            {
                "id": i.id,
                "between": i.between,
                "description": i.description,
                "approved": i.approved,
                "source": i.source,
                "constraints": [
                    {"expression": c, "status": v.status.value if v else "not_run", "detail": v.detail if v else ""}
                    for c, v in zip(i.constraints, verdicts, strict=True)
                ],
            }
        )
    return out


def _cad(rev: rv.Revision) -> dict[str, Any]:
    if rev.cad is None:
        return {
            "status": "not_run",
            "detail": "the revision was approved without a CAD build: model, BOM and "
            "drawing checks were not run (iaiep-change baseline/propose without --no-cad builds them)",
        }
    return {"status": "pass" if rev.cad.ok else "fail", **rev.cad.model_dump(mode="json")}


def _summary(checks: list[CheckResult], rev: rv.Revision) -> dict[str, Any]:
    counts = Counter(c.status.value for c in checks)
    return {
        "checks": len(checks),
        "by_status": dict(sorted(counts.items())),
        "failed": [c.id for c in checks if c.failed],
        "failed_warnings": [c.id for c in checks if c.warned],
        "inconclusive": [c.id for c in checks if c.status is CheckStatus.INCONCLUSIVE],
        "not_run": [c.id for c in checks if c.status is CheckStatus.NOT_RUN]
        + ([] if rev.cad is not None else ["cad (model, BOM, drawings)"]),
        "passed_against_unapproved_criteria": [c.id for c in checks if c.unapproved],
        "reading": "A pass against an unapproved criterion, an inconclusive or a not-run check is not evidence that "
        "the design is right (v4 §11.3).",
    }
