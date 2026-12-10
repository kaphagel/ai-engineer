"""Declared joints (ADR-0034): which part is welded, bolted or resting on which, checked against the geometry.

A pattern or record declares joints between its elements and components (``JointSpec``). Each declaration is resolved
part by part: every part of the first side must be joined to a part of the second (its own host panel with
``host = "zone"``), so one touching pair cannot pass the whole joint. As in ADR-0033, the plan's convex hulls can only
prove a joint missing (no partner within the joint tolerance); a joint is present only when the CAD worker measured
the two solids touching. With ``joints_complete`` only declared joints join parts (``model.joined``), and contacts
nobody declared are listed as a warning: they are either joints to declare or modelling errors.
"""

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from iaiep.cad.connectivity import JointGap, PlanGeometry, hull_distance
from iaiep.cad.plan import Plan
from iaiep.checks import CheckResult, CheckStatus
from iaiep.ekm.model import EkmRecord

CHECK = "model.joint"
JOINED = "model.joined"
UNDECLARED = "model.undeclared_contacts"


@dataclass
class Need:
    """One part that must be joined to one of ``options`` (the partners within the tolerance by the hulls)."""

    part: str
    options: list[str]
    nearest_mm: float  # hull distance to the nearest possible partner (a lower bound)


@dataclass
class Resolved:
    """A declared joint on the parts of a plan."""

    id: str
    what: str
    kind: str
    source: str
    approved: bool
    required: bool
    needs: list[Need]
    problems: list[str]  # declarations that cannot be resolved (a zone that is not a part of the other side)

    @property
    def pairs(self) -> set[frozenset[str]]:
        return {frozenset((n.part, b)) for n in self.needs for b in n.options}


def _need(geometry: PlanGeometry, part: str, partners: Sequence[str]) -> Need:
    if part not in geometry.hulls:
        return Need(part, [], math.inf)  # the part is not in the plan (any more)
    distances = {
        b: hull_distance(geometry.hulls[part], geometry.hulls[b]) for b in partners if b != part and b in geometry.hulls
    }
    options = [b for b, d in distances.items() if d <= geometry.joint_gap_mm]
    return Need(part, options, min(distances.values(), default=math.inf))


def resolve(
    ekm: EkmRecord,
    element_parts: Mapping[str, Sequence[str]],
    plan: Plan,
    geometry: PlanGeometry,
    built_joints: Sequence[tuple[str, str, str, tuple[str, ...], str]] = (),
) -> list[Resolved]:
    """The record's declared joints part by part, and the joints the capabilities made between the parts they built
    (``(owner, label, part, partners, kind)``, joined to one of the partners: a truss tube and its end plate, a
    nozzle's pipe and its flange, a strut's end plate and either panel at a tier joint)."""
    roles = {p.name: p.role for p in plan.parts}
    zones = {p.name: p.zone for p in plan.parts}
    found = []
    for spec in ekm.joints:
        sides = [
            [n for n in element_parts.get(element, []) if role is None or roles.get(n) == role]
            for element, role in zip(spec.between, spec.roles, strict=True)
        ]
        needs, problems = [], []
        for a in sides[0]:
            if spec.host == "zone":
                options = [b for b in sides[1] if b == zones[a]]
                if not options:
                    problems.append(f"{a}: its zone {zones[a]} is not a part of {spec.between[1]}")
            else:
                options = sides[1]
            needs.append(_need(geometry, a, options))
        what = f"{spec.between[0]}{f' ({spec.roles[0]})' if spec.roles[0] else ''} {spec.kind} to {spec.between[1]}"
        what += f"{f' ({spec.roles[1]})' if spec.roles[1] else ''}{' (own host)' if spec.host == 'zone' else ''}"
        found.append(Resolved(spec.id, what, spec.kind, spec.source, spec.approved, spec.required, needs, problems))
    by_label: dict[tuple[str, str, str], list[Need]] = {}
    lost: dict[tuple[str, str, str], list[str]] = {}
    for owner, label, a, b, kind in built_joints:
        by_label.setdefault((owner, label, kind), []).append(_need(geometry, a, list(b)))
        lost.setdefault((owner, label, kind), []).extend(
            f"{x} is not in the plan" for x in (a, *b) if x not in geometry.hulls
        )
    for (owner, label, kind), needs in by_label.items():
        what = f"{owner}: {label} ({kind}, every pair the capability made)"
        source = f"construction of element or component {owner} (its capability)"
        problems = list(dict.fromkeys(lost[(owner, label, kind)]))
        found.append(Resolved(f"{owner}-{label}", what, kind, source, False, True, needs, problems))
    return found


def worker_pairs(resolved: Iterable[Resolved], geometry: PlanGeometry, complete: bool) -> list[list[str]]:
    """The pairs the worker measures in full (not only until they are joined through others): every possible partner
    of a declared joint and, when the joints are complete, every candidate pair (to find undeclared contacts)."""
    pairs = {tuple(sorted(p)) for r in resolved if r.kind != "contact" for p in r.pairs}
    if complete:
        pairs |= {tuple(sorted(p)) for p in geometry.candidates}
    return [list(p) for p in sorted(pairs)]


def _touching(measured: Mapping[str, object] | None, tol: float) -> set[frozenset[str]] | None:
    if measured is None:
        return None
    rows = measured.get("measured", [])
    assert isinstance(rows, list)
    return {frozenset((str(r[0]), str(r[1]))) for r in rows if float(r[2]) <= tol}


def joint_checks(
    ekm: EkmRecord,
    resolved: Sequence[Resolved],
    geometry: PlanGeometry,
    joint: JointGap,
    measured: Mapping[str, object] | None,
    separate: CheckStatus,
) -> list[CheckResult]:
    """``model.joint.<id>`` per declared joint, ``model.joined`` (only declared joints join parts) and the contacts
    nobody declared. ``measured`` is the worker's connectivity result (None without a CAD model)."""
    touching = _touching(measured, joint.mm)
    checks = [c for r in resolved if (c := _joint_check(r, touching)) is not None]
    if not ekm.joints_complete:
        detail = (
            f"joints not declared completely for this design ({len(ekm.joints)} declared): only touching parts are "
            "known to be joined (model.connected), not which are welded or bolted (ADR-0034)"
        )
        checks.append(CheckResult(id=JOINED, status=CheckStatus.INCONCLUSIVE, detail=detail, source="ADR-0034"))
        return checks
    declared = {p for r in resolved if r.kind != "contact" for p in r.pairs}
    deliberate = {p for r in resolved if r.kind == "contact" for p in r.pairs}
    edges = [tuple(sorted(p)) for p in declared if touching is None or p in touching]
    bodies = geometry.bodies([(e[0], e[1]) for e in edges], exact=touching is not None)
    approved = all(r.approved for r in resolved)
    source = f"{len(declared)} declared joint pairs; {joint.source}"
    if len(bodies.bodies) == 1:
        status = CheckStatus.PASS if bodies.exact else CheckStatus.NOT_RUN
        detail = f"all {len(geometry.order)} parts are joined by declared joints" + (
            "" if bodies.exact else " as far as the plan shows; that they touch needs the CAD model"
        )
        checks.append(CheckResult(id=JOINED, status=status, detail=detail, source=source, criterion_approved=approved))
    else:
        checks += [
            CheckResult(
                id=f"{JOINED}.{body[0]}",
                status=separate,
                detail=f"{', '.join(body[:6])}{' and more' if len(body) > 6 else ''} ({len(body)} parts) not joined to "
                f"the main body by a declared joint",
                source=source,
                criterion_approved=approved,
            )
            for body in bodies.separate
        ]
    if touching is None:
        detail = "contacts without a declared joint: needs the CAD model"
        checks.append(
            CheckResult(id=UNDECLARED, status=CheckStatus.NOT_RUN, detail=detail, source="ADR-0034", severity="warning")
        )
    else:
        loose = sorted(sorted(p) for p in touching if p not in declared and p not in deliberate)
        ok = not loose
        detail = (
            "every contact is a declared joint or a declared contact"
            if ok
            else f"{len(loose)} contacts without a declared joint (a joint to declare, or a modelling error): "
            + "; ".join(" - ".join(p) for p in loose[:8])
        )
        status = CheckStatus.PASS if ok else CheckStatus.FAIL
        checks.append(CheckResult(id=UNDECLARED, status=status, detail=detail, source=source, severity="warning"))
    return checks


def _joint_check(r: Resolved, touching: set[frozenset[str]] | None) -> CheckResult | None:
    if r.kind == "contact" or not r.required:
        return None  # declares contacts; nothing is required of them
    cid = f"{CHECK}.{r.id}"
    if not r.needs:
        detail = f"{r.what}: no such parts in this design"
        return CheckResult(id=cid, status=CheckStatus.NOT_APPLICABLE, detail=detail, source=r.source)
    if touching is None:
        missing = [n for n in r.needs if not n.options]
    else:
        missing = [n for n in r.needs if not any(frozenset((n.part, b)) in touching for b in n.options)]
    if r.problems:
        detail = f"{r.what}: " + "; ".join(r.problems[:4])
        return CheckResult(
            id=cid, status=CheckStatus.FAIL, detail=detail, source=r.source, criterion_approved=r.approved
        )
    if missing:
        gaps = ", ".join(
            f"{n.part} ({'at least ' + format(n.nearest_mm, '.1f') + ' mm' if not n.options else 'measured apart'})"
            for n in missing[:6]
        )
        more = f" and {len(missing) - 6} more" if len(missing) > 6 else ""
        detail = f"{r.what}: {len(missing)} of {len(r.needs)} not joined: {gaps}{more}"
        return CheckResult(
            id=cid, status=CheckStatus.FAIL, detail=detail, source=r.source, criterion_approved=r.approved
        )
    if touching is None:
        detail = f"{r.what}: all {len(r.needs)} have a partner within reach in the plan; that they touch needs CAD"
        return CheckResult(id=cid, status=CheckStatus.NOT_RUN, detail=detail, source=r.source)
    detail = f"{r.what}: all {len(r.needs)} touch their partner in the CAD model"
    return CheckResult(id=cid, status=CheckStatus.PASS, detail=detail, source=r.source, criterion_approved=r.approved)
