"""Is the built design one connected body? (ADR-0033)

Every part of a design built as one weldment must touch the rest, directly or through other parts: a part that does
not is not joined to anything, whatever the drawing shows. The check works in two steps:

- **From the plan (no CAD).** Each part's convex hull is taken from all its corner points before any cut (a tube is
  circumscribed by a polygon), so it contains the real solid. The distance between two hulls is therefore a lower
  bound of the real gap: two parts whose hulls are farther apart than the joint tolerance are certainly apart. Bodies
  found this way are certainly separate, so the plan alone can fail the check but never pass it. The pairs it cannot
  rule out are the candidates for the exact step.
- **In the CAD worker (exact).** The worker measures the real distance between the solids of each candidate pair
  (skipping pairs already joined through others); bodies are then found from the pairs that touch.

Parts within the joint tolerance (design basis ``joint_gap_max_mm``) count as joined. The body with the most parts
is the main body; for every part of another body, the gap of its body to the nearest part outside it is the geometry
fact ``<part>.structure_gap_mm`` (a lower bound from the hulls), which the cause trace follows (ADR-0031).
"""

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import combinations
from typing import Any

from iaiep.cad import sheet
from iaiep.cad.plan import BentPlate, BoughtIn, FoldedPlate, Plan, Plate, Profile, Tube, Vec3
from iaiep.checks import CheckResult, CheckStatus
from iaiep.ekm import design_basis
from iaiep.ekm.design_basis import DesignBasis
from iaiep.ekm.model import Status

TUBE_SIDES = 16  # polygon circumscribing a tube's circle


@dataclass
class Bodies:
    """Parts grouped into connected bodies, the main body first."""

    bodies: list[list[str]]
    gaps_mm: dict[int, float] = field(default_factory=dict)  # other body -> lower bound of its gap to any other part
    exact: bool = False  # from the CAD model (exact) or from the plan's hulls (separate bodies certain, joins not)

    @property
    def separate(self) -> list[list[str]]:
        return self.bodies[1:]


# --- hulls -------------------------------------------------------------------------------------------------


def _add(a: Vec3, b: Vec3) -> Vec3:
    return a[0] + b[0], a[1] + b[1], a[2] + b[2]


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def _scale(a: Vec3, s: float) -> Vec3:
    return a[0] * s, a[1] * s, a[2] * s


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _unit(a: Vec3) -> Vec3:
    n = math.sqrt(_dot(a, a))
    return _scale(a, 1 / n)


def _swept(points: Iterable[Vec3], sweep: Vec3) -> list[Vec3]:
    pts = list(points)
    return pts + [_add(p, sweep) for p in pts]


def hull_points(part: Any) -> list[Vec3]:
    """Points whose convex hull contains the part's solid (before cuts, which only remove material)."""
    if isinstance(part, Plate | BoughtIn):
        return _swept(part.outline, part.extrude)
    if isinstance(part, Profile):
        x, y = _unit(part.x_axis), _unit(part.y_axis)
        section = [_add(part.origin, _add(_scale(x, u), _scale(y, v))) for u, v in part.outline]
        return _swept(section, _scale(_unit(part.direction), part.length_mm))
    if isinstance(part, Tube):
        d = _unit(part.direction)
        helper = (1.0, 0.0, 0.0) if abs(d[0]) < 0.9 else (0.0, 1.0, 0.0)
        u = _unit(_cross(d, helper))
        v = _cross(d, u)
        r = part.outer_diameter_mm / 2 / math.cos(math.pi / TUBE_SIDES)
        ring = [
            _add(part.origin, _add(_scale(u, r * math.cos(a)), _scale(v, r * math.sin(a))))
            for a in (2 * math.pi * k / TUBE_SIDES for k in range(TUBE_SIDES))
        ]
        return _swept(ring, _scale(d, part.length_mm))
    if isinstance(part, BentPlate):
        return _bent_plate(part)
    if isinstance(part, FoldedPlate):
        return _folded_plate(part)
    raise TypeError(f"no hull for {type(part).__name__}")


def _bent_plate(p: BentPlate) -> list[Vec3]:
    """The ends of the straight legs on face A, widened by the thickness (face B is that far away), and the centre of
    each bend widened by the inner radius plus the thickness (both faces of the bend lie within it), in every
    direction of the section plane, swept along the length."""
    x, y = _unit(p.x_axis), _unit(p.y_axis)
    t, ri = p.thickness_mm, p.inner_radius_mm
    widened: list[tuple[float, float, float]] = []
    legs = sheet.walk(p.legs_mm, p.bends_deg, ri, t, p.k_factor)
    for i, leg in enumerate(legs):
        dx, dy = leg.direction
        end = (leg.start[0] + dx * leg.length, leg.start[1] + dy * leg.length)
        widened += [(*leg.start, t), (*end, t)]
        if i < len(p.bends_deg):
            nx, ny = leg.left
            side = 1.0 if p.bends_deg[i] > 0 else -1.0
            radius = ri + t if p.bends_deg[i] > 0 else ri
            widened.append((end[0] + side * nx * radius, end[1] + side * ny * radius, ri + t))
    section = [
        _add(p.origin, _add(_scale(x, u + su * r), _scale(y, v + sv * r)))
        for u, v, r in widened
        for su in (-1, 1)
        for sv in (-1, 1)
    ]
    return _swept(section, _scale(_unit(p.direction), p.length_mm))


def _folded_plate(p: FoldedPlate) -> list[Vec3]:
    """The inner faces, the faces moved by the thickness and, where facets meet, the tips of the mitred wedges."""
    t = p.thickness_mm
    points: list[Vec3] = []
    normals: dict[Vec3, list[Vec3]] = {}
    for facet, n in zip(p.facets, p.outward, strict=True):
        for q in facet:
            points += [q, _add(q, _scale(n, t))]
            normals.setdefault((round(q[0], 6), round(q[1], 6), round(q[2], 6)), []).append(n)
    for q, ns in normals.items():
        for a, b in combinations(ns, 2):
            c = 1 + _dot(a, b)
            if c > 1e-3:
                points.append(_add(q, _scale(_add(a, b), t / c)))
    return points


# --- distance between hulls (GJK) ---------------------------------------------------------------------------


def _support(points: Sequence[Vec3], d: Vec3) -> Vec3:
    return max(points, key=lambda p: _dot(p, d))


def _solve(m: list[list[float]], r: list[float]) -> list[float] | None:
    """Gaussian elimination with partial pivoting; None if singular."""
    n = len(r)
    a = [[*row, r[i]] for i, row in enumerate(m)]
    for c in range(n):
        piv = max(range(c, n), key=lambda i: abs(a[i][c]))
        if abs(a[piv][c]) < 1e-12:
            return None
        a[c], a[piv] = a[piv], a[c]
        for i in range(n):
            if i != c:
                f = a[i][c] / a[c][c]
                a[i] = [x - f * y for x, y in zip(a[i], a[c], strict=True)]
    return [a[i][n] / a[i][i] for i in range(n)]


def _closest(simplex: list[Vec3]) -> tuple[Vec3, list[Vec3]]:
    """The point of the simplex nearest the origin, and the smallest face of the simplex that holds it."""
    best: tuple[float, Vec3, list[Vec3]] | None = None
    for k in range(1, len(simplex) + 1):
        for face in combinations(simplex, k):
            p0, edges = face[0], [_sub(q, face[0]) for q in face[1:]]
            if edges:
                g = [[_dot(e, f) for f in edges] for e in edges]
                t = _solve(g, [-_dot(e, p0) for e in edges])
                if t is None or any(ti < -1e-12 for ti in t) or sum(t) > 1 + 1e-12:
                    continue
                point = p0
                for ti, e in zip(t, edges, strict=True):
                    point = _add(point, _scale(e, ti))
            else:
                point = p0
            d = _dot(point, point)
            if best is None or d < best[0] - 1e-12:
                best = (d, point, list(face))
        if best is not None and k == 1 and best[0] == 0:
            break
    assert best is not None
    return best[1], best[2]


def hull_distance(a: Sequence[Vec3], b: Sequence[Vec3], max_iter: int = 64) -> float:
    """Distance between the convex hulls of two point sets (0 if they meet)."""
    v = _sub(a[0], b[0])
    simplex: list[Vec3] = []
    for _ in range(max_iter):
        vv = _dot(v, v)
        if vv < 1e-12:
            return 0.0
        w = _sub(_support(a, _scale(v, -1)), _support(b, v))
        if vv - _dot(v, w) <= 1e-9 * vv or w in simplex:
            break
        simplex.append(w)
        v, simplex = _closest(simplex)
        if len(simplex) == 4:
            return 0.0  # the origin lies inside the tetrahedron
    return math.sqrt(_dot(v, v))


# --- bodies ----------------------------------------------------------------------------------------------------


def _box(points: Sequence[Vec3]) -> tuple[Vec3, Vec3]:
    return (
        (min(p[0] for p in points), min(p[1] for p in points), min(p[2] for p in points)),
        (max(p[0] for p in points), max(p[1] for p in points), max(p[2] for p in points)),
    )


def _box_gap(a: tuple[Vec3, Vec3], b: tuple[Vec3, Vec3]) -> float:
    d = [max(0.0, a[0][i] - b[1][i], b[0][i] - a[1][i]) for i in range(3)]
    return math.sqrt(sum(x * x for x in d))


class _Union:
    def __init__(self, names: Iterable[str]) -> None:
        self.parent = {n: n for n in names}

    def find(self, n: str) -> str:
        while self.parent[n] != n:
            self.parent[n] = self.parent[self.parent[n]]
            n = self.parent[n]
        return n

    def join(self, a: str, b: str) -> None:
        self.parent[self.find(a)] = self.find(b)


@dataclass
class PlanGeometry:
    """Hulls of a plan's parts, with the pairs the hulls cannot rule out as joined."""

    order: list[str]
    hulls: dict[str, list[Vec3]]
    boxes: dict[str, tuple[Vec3, Vec3]]
    candidates: list[tuple[str, str]]  # pairs whose hulls are within the joint tolerance
    joint_gap_mm: float = 0.0

    @classmethod
    def of(cls, plan: Plan, joint_gap_mm: float) -> "PlanGeometry":
        order = [p.name for p in plan.parts]
        hulls = {p.name: hull_points(p) for p in plan.parts}
        boxes = {n: _box(h) for n, h in hulls.items()}
        candidates = [
            (a, b)
            for a, b in combinations(order, 2)
            if _box_gap(boxes[a], boxes[b]) <= joint_gap_mm and hull_distance(hulls[a], hulls[b]) <= joint_gap_mm
        ]
        return cls(order, hulls, boxes, candidates, joint_gap_mm)

    def bodies(
        self, joined: Iterable[tuple[str, str]], exact: bool, measured: Mapping[frozenset[str], float] | None = None
    ) -> Bodies:
        """Bodies from the pairs that are joined, the main body (most parts, then first in the plan) first, with
        the gap of each other body to the nearest part outside it: measured where the worker measured the pair, the
        hull distance (a lower bound) otherwise."""
        union = _Union(self.order)
        for a, b in joined:
            union.join(a, b)
        groups: dict[str, list[str]] = {}
        for n in self.order:
            groups.setdefault(union.find(n), []).append(n)
        index = {n: i for i, n in enumerate(self.order)}
        bodies = sorted(groups.values(), key=lambda g: (-len(g), index[g[0]]))
        gaps = {}
        for k, body in enumerate(bodies[1:], 1):
            inside = set(body)
            gaps[k] = self.gap(body, [n for n in self.order if n not in inside], measured or {})
        return Bodies(bodies, gaps, exact)

    def gap(self, body: Sequence[str], others: Sequence[str], measured: Mapping[frozenset[str], float]) -> float:
        """Least distance between two groups of parts (boxes first, nearest first, to prune)."""
        pairs = sorted((_box_gap(self.boxes[a], self.boxes[b]), a, b) for a in body for b in others)
        best = math.inf
        for lower, a, b in pairs:
            if lower >= best:
                break
            d = measured.get(frozenset((a, b)))
            best = min(best, hull_distance(self.hulls[a], self.hulls[b]) if d is None else d)
        return best


def worker_request(
    geometry: PlanGeometry, joint_gap_mm: float, measure: Sequence[Sequence[str]] = ()
) -> dict[str, Any]:
    """What the CAD worker measures (ADR-0033): the candidate pairs (until joined), and the tolerance; ``measure``:
    pairs measured in full whatever else joins them (declared joints, ADR-0034)."""
    request: dict[str, Any] = {"joint_gap_mm": joint_gap_mm, "pairs": [list(p) for p in geometry.candidates]}
    if measure:
        request["measure"] = [list(p) for p in measure]
    return request


def gap_facts(bodies: Bodies) -> dict[str, float]:
    """``<part>.structure_gap_mm`` for every part of a body other than the main body."""
    return {f"{n}.structure_gap_mm": bodies.gaps_mm[k] for k, body in enumerate(bodies.bodies) if k for n in body}


# --- the check -----------------------------------------------------------------------------------------------

CHECK = "model.connected"
BASIS_VALUE = "joint_gap_max_mm"


@dataclass(frozen=True)
class JointGap:
    """The joint tolerance from the design basis (ADR-0019): parts this close count as joined."""

    mm: float
    source: str
    approved: bool

    @classmethod
    def of(cls, bases: Mapping[str, DesignBasis], projects: Iterable[str] = ()) -> "JointGap":
        resolved = design_basis.resolve(design_basis.in_effect(bases, projects))
        if BASIS_VALUE not in resolved:
            raise ValueError(f"the design basis gives no {BASIS_VALUE} (the joint tolerance of ADR-0033)")
        value, owner = resolved[BASIS_VALUE]
        mm = float(value.value)  # type: ignore[arg-type]
        source = f"{BASIS_VALUE} = {mm:g} mm ({value.status.value}, {owner.ref})"
        return cls(mm, source, value.status is Status.SPECIFIED)


def connectivity_checks(
    plan: Plan,
    joint: JointGap,
    measured: Mapping[str, Any] | None,
    separate: CheckStatus,
    scope: str,
) -> tuple[list[CheckResult], Bodies]:
    """``model.connected``: the parts form one body. ``measured`` is the CAD worker's result (the candidate pairs it
    found touching); None when no CAD model was made, so the plan can only prove bodies separate. ``separate`` is the
    verdict for a separate body: ``fail`` where the plan holds everything that could join it (a system's arrangement),
    ``inconclusive`` where it may be joined through another subsystem (one record). One check per separate body
    (``model.connected.<its first part>``), so a change that separates one more is a new failing check."""
    geometry = PlanGeometry.of(plan, joint.mm)
    if measured is not None:
        touching = [(str(p[0]), str(p[1])) for p in measured.get("touching", [])]
        distances = {frozenset((str(p[0]), str(p[1]))): float(p[2]) for p in measured.get("apart", [])}
        bodies = geometry.bodies(touching, exact=True, measured=distances)
    else:
        bodies = geometry.bodies(geometry.candidates, exact=False)
    approved = joint.approved
    if len(bodies.bodies) == 1:
        if bodies.exact:
            detail = f"all {len(geometry.order)} parts of {scope} form one body in the CAD model"
            check = CheckResult(
                id=CHECK, status=CheckStatus.PASS, detail=detail, source=joint.source, criterion_approved=approved
            )
        else:
            detail = f"no part of {scope} is certainly apart in the plan; that all are joined needs the CAD model"
            check = CheckResult(id=CHECK, status=CheckStatus.NOT_RUN, detail=detail, source=joint.source)
        return [check], bodies
    main = len(bodies.bodies[0])
    how = (
        "measured in the CAD model, or a hull lower bound"
        if bodies.exact
        else "certain from the plan (hull distance, a lower bound)"
    )
    if separate is CheckStatus.FAIL:
        meaning = f"not joined to anything else in {scope}"
    else:
        meaning = (
            f"not joined to the rest of {scope} (main body: {main} parts): joined through another subsystem, or not "
            "at all; the system's arrangement check decides"
        )
    checks = [
        CheckResult(
            id=f"{CHECK}.{body[0]}",
            status=separate,
            detail=f"{_names(body)} ({len(body)} parts) {meaning}; gap to the nearest other part at least "
            f"{bodies.gaps_mm[k]:.1f} mm ({how})",
            source=joint.source,
            criterion_approved=approved,
        )
        for k, body in enumerate(bodies.bodies)
        if k
    ]
    return checks, bodies


def _names(body: Sequence[str], shown: int = 6) -> str:
    more = f" and {len(body) - shown} more" if len(body) > shown else ""
    return ", ".join(body[:shown]) + more
