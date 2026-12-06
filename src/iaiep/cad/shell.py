"""General geometric capability: a plate shell from planar sections (ADR-0007; v4 §9.1).

A shell is the ruled surface through closed horizontal section polygons at increasing levels, built from flat
plates. Every polygon has the same number of vertices; edge i of one section is joined to edge i of the next.
Faces of one edge that lie in one plane over several bands form one wall face. The shell is divided at the
division levels into tiers; each wall face piece in a tier is one plate (a wall that bends inside a tier gives
several plates, mitred on the bisector of the bend).

Conventions (as for welded plate hoppers and casings):
- Outlines are the **inner** face; thickness is added outwards (away from the section centroid).
- At every division the upper plate starts ``joint_gap`` above the division, measured along the plate.
- The top plates end ``top_gap`` below the last level, measured along the plate.
- Only the edges listed in ``walls`` get plates, so open shells (single walls) are possible.
- A wall may have no width over some bands (a side that only starts above a bend): it has no plate there.

Pure Python, no FreeCAD and no knowledge of the equipment. A pyramid, a trough, a transversal trough, an
offset outlet or a vertical casing differ only in their sections.
"""

import itertools
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

Vec = tuple[float, float, float]
Point2 = tuple[float, float]
Plane = tuple[Vec, Vec]  # a point on the plane and the unit normal pointing to the side to remove

TOL = 1e-9
PLANAR_TOL = 1e-6  # mm


@dataclass(frozen=True)
class Wall:
    edge: int  # section edge index: from vertex edge to vertex edge + 1
    name: str
    kind: str  # for descriptions, for example "side" or "end"


@dataclass(frozen=True)
class ShellPanel:
    name: str
    wall: str
    kind: str
    tier: int  # 1 = lowest
    points: tuple[Vec, ...]  # inner face, ordered
    normal: Vec  # unit, pointing outwards


@dataclass(frozen=True)
class Shell:
    panels: list[ShellPanel]
    mitres: dict[str, list[Plane]]
    levels: tuple[float, ...] = ()
    outlines: tuple[tuple[Point2, ...], ...] = ()
    bounds: tuple[float, ...] = ()  # tier bounds: first level, divisions, last level
    thickness: float = 0.0
    joint_gap: float = 0.0

    @property
    def tiers(self) -> int:
        return len(self.bounds) - 1

    def section_at(self, z: float) -> list[Point2]:
        """Inner section polygon at height z (linear between the given sections)."""
        for k in range(len(self.levels) - 1):
            if self.levels[k] - TOL <= z <= self.levels[k + 1] + TOL:
                r = (z - self.levels[k]) / (self.levels[k + 1] - self.levels[k])
                return [
                    (a[0] + r * (b[0] - a[0]), a[1] + r * (b[1] - a[1]))
                    for a, b in zip(self.outlines[k], self.outlines[k + 1], strict=True)
                ]
        raise ValueError(f"z = {z:g} is outside the shell")

    def inner_reach(self, z: float, origin: Point2, direction: Point2) -> float:
        """Distance from ``origin`` along ``direction`` (unit, horizontal) to the inner surface at height z."""
        polygon = self.section_at(z)
        best = math.inf
        for a, b in zip(polygon, [*polygon[1:], polygon[0]], strict=True):
            ex, ey = b[0] - a[0], b[1] - a[1]
            det = direction[0] * (-ey) - direction[1] * (-ex)
            if abs(det) < 1e-12:
                continue
            wx, wy = a[0] - origin[0], a[1] - origin[1]
            t = (wx * (-ey) - wy * (-ex)) / det
            s = (direction[0] * wy - direction[1] * wx) / det
            if t > TOL and -TOL <= s <= 1 + TOL:
                best = min(best, t)
        if math.isinf(best):
            raise ValueError(f"no wall in direction {direction} from {origin} at z = {z:g}")
        return best


@dataclass(frozen=True)
class _Face:
    """One planar piece of a wall over consecutive bands."""

    points: list[Vec]
    normal: Vec  # unit, outwards
    z0: float
    z1: float


def shell_from_sections(
    levels: Sequence[float],
    outlines: Sequence[Sequence[Point2]],
    divisions: Sequence[float],
    walls: Sequence[Wall],
    thickness: float,
    joint_gap: float = 0.0,
    top_gap: float = 0.0,
    name_format: str = "{wall}-T{tier}",
    split_suffixes: Sequence[str] = ("-lower", "-upper"),
) -> Shell:
    _validate(levels, outlines, divisions, walls, thickness, joint_gap, top_gap)
    centroids = [_centroid2(o) for o in outlines]

    def centre_at(z: float) -> Point2:
        for k in range(len(levels) - 1):
            if levels[k] - TOL <= z <= levels[k + 1] + TOL:
                r = (z - levels[k]) / (levels[k + 1] - levels[k])
                (ax, ay), (bx, by) = centroids[k], centroids[k + 1]
                return ax + r * (bx - ax), ay + r * (by - ay)
        raise ValueError(f"z = {z} outside the shell")

    faces = {w.name: _wall_faces(levels, outlines, w.edge, centre_at) for w in walls}
    bounds = [levels[0], *divisions, levels[-1]]
    tiers = len(bounds) - 1

    panels: list[ShellPanel] = []
    mitres: dict[str, list[Plane]] = {}
    for tier in range(1, tiers + 1):
        zb, zt = bounds[tier - 1], bounds[tier]
        pieces: dict[str, list[tuple[_Face, list[Vec]]]] = {}
        for w in walls:
            lo = zb + (joint_gap * _rise_at(faces[w.name], zb, above=True) if tier > 1 else 0.0)
            hi = zt - (top_gap * _rise_at(faces[w.name], zt, above=False) if tier == tiers else 0.0)
            found = []
            for face in faces[w.name]:
                a, b = max(face.z0, lo), min(face.z1, hi)
                if b - a > TOL:
                    found.append((face, _clip(face.points, a, b)))
            if found:  # none: the wall vanishes in this tier
                pieces[w.name] = found
        count = max((len(p) for p in pieces.values()), default=0)
        names: dict[str, list[str]] = {}
        for k in range(count):
            for w in walls:
                found = pieces.get(w.name, [])
                if k >= len(found):
                    continue
                face, pts = found[k]
                suffix = "" if len(found) == 1 else (split_suffixes[k] if k < len(split_suffixes) else f"-{k + 1}")
                name = name_format.format(wall=w.name, tier=tier) + suffix
                names.setdefault(w.name, []).append(name)
                panels.append(ShellPanel(name, w.name, w.kind, tier, tuple(pts), face.normal))
        by_name = {p.name: p for p in panels}
        for wall_names in names.values():
            for lower, upper in itertools.pairwise(wall_names):
                _mitre(by_name[lower], by_name[upper], thickness, mitres)
    reflex_mitres(panels, panels, thickness, mitres)
    return Shell(
        panels,
        mitres,
        tuple(levels),
        tuple(tuple(o) for o in outlines),
        tuple(bounds),
        thickness,
        joint_gap,
    )


def inset_sections(shell: Shell, inset: float) -> list[list[Vec]]:
    """The shell's inner sections moved inwards by ``inset`` (each edge parallel, convex sections), at its
    levels: a keep-out volume for what the shell contains (for example bulk material)."""
    result = []
    for z, outline in zip(shell.levels, shell.outlines, strict=True):
        pts = list(outline)
        n = len(pts)
        ccw = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, [*pts[1:], pts[0]], strict=True)) > 0
        lines = []
        for i in range(n):
            (ax, ay), (bx, by) = pts[i], pts[(i + 1) % n]
            ex, ey = bx - ax, by - ay
            length = math.hypot(ex, ey)
            nx, ny = (-ey / length, ex / length) if ccw else (ey / length, -ex / length)  # inwards
            lines.append(((ax + nx * inset, ay + ny * inset), (ex, ey)))
        section = []
        for i in range(n):
            (p, d), (q, e) = lines[i - 1], lines[i]
            det = d[0] * (-e[1]) - d[1] * (-e[0])
            if abs(det) < 1e-12:
                raise ValueError("inset: two neighbouring section edges are parallel")
            t = ((q[0] - p[0]) * (-e[1]) - (q[1] - p[1]) * (-e[0])) / det
            section.append((p[0] + t * d[0], p[1] + t * d[1], z))
        result.append(section)
    return result


def rectangles(
    lengths: Sequence[float],
    widths: Sequence[float],
    centres_x: Sequence[float] | None = None,
    centres_y: Sequence[float] | None = None,
) -> list[list[Point2]]:
    """Rectangular sections, vertices counter-clockwise from (-x, -y): edge 0 is the -y side, 1 the +x side,
    2 the +y side and 3 the -x side."""
    n = len(lengths)
    if len(widths) != n or (centres_x is not None and len(centres_x) != n) or (centres_y and len(centres_y) != n):
        raise ValueError("one length, width and centre per level")
    cx, cy = centres_x or [0.0] * n, centres_y or [0.0] * n
    return [
        [(x - a / 2, y - b / 2), (x + a / 2, y - b / 2), (x + a / 2, y + b / 2), (x - a / 2, y + b / 2)]
        for a, b, x, y in zip(lengths, widths, cx, cy, strict=True)
    ]


def _validate(
    levels: Sequence[float],
    outlines: Sequence[Sequence[Point2]],
    divisions: Sequence[float],
    walls: Sequence[Wall],
    thickness: float,
    joint_gap: float,
    top_gap: float,
) -> None:
    errors = []
    if len(levels) < 2 or len(outlines) != len(levels):
        errors.append("give at least two levels and one outline per level")
    if any(b - a <= TOL for a, b in itertools.pairwise(levels)):
        errors.append("levels must increase")
    counts = {len(o) for o in outlines}
    if len(counts) != 1 or min(counts, default=0) < 3:
        errors.append("every outline needs the same number (at least 3) of vertices")
    n = min(counts, default=0)
    if any(not 0 <= w.edge < n for w in walls) or len({w.edge for w in walls}) != len(walls):
        errors.append("each wall needs its own edge of the outline")
    if len({w.name for w in walls}) != len(walls):
        errors.append("wall names must be unique")
    if levels and any(not levels[0] + TOL < d < levels[-1] - TOL for d in divisions):
        errors.append("divisions must lie between the first and the last level")
    if any(b - a <= TOL for a, b in itertools.pairwise(divisions)):
        errors.append("divisions must increase")
    if thickness <= 0 or joint_gap < 0 or top_gap < 0:
        errors.append("thickness must be positive and gaps not negative")
    if errors:
        raise ValueError("shell: " + "; ".join(errors))


def _wall_faces(
    levels: Sequence[float],
    outlines: Sequence[Sequence[Point2]],
    edge: int,
    centre_at: Callable[[float], Point2],
) -> list[_Face]:
    """The planar faces of one wall, bottom to top: consecutive bands in one plane are merged."""
    n = len(outlines[0])
    bands = []
    for k in range(len(levels) - 1):
        a0, b0 = outlines[k][edge], outlines[k][(edge + 1) % n]
        a1, b1 = outlines[k + 1][edge], outlines[k + 1][(edge + 1) % n]
        za, zb = levels[k], levels[k + 1]
        quad = _dedupe([(a0[0], a0[1], za), (b0[0], b0[1], za), (b1[0], b1[1], zb), (a1[0], a1[1], zb)])
        if len(quad) < 3:
            continue  # the wall has no width over this band (it vanishes there): no plate
        normal = _newell(quad)
        if any(abs(_dot(normal, _sub(p, quad[0]))) > PLANAR_TOL for p in quad):
            raise ValueError(f"edge {edge}: the face between levels {za:g} and {zb:g} is not planar")
        bands.append((k, normal))
    if not bands:
        raise ValueError(f"edge {edge}: the wall has no width at any level")

    faces: list[_Face] = []
    start = 0
    while start < len(bands):
        end = start
        while (
            end + 1 < len(bands)
            and bands[end + 1][0] == bands[end][0] + 1
            and abs(_dot(bands[end + 1][1], bands[start][1]) - 1) < 1e-12
        ):
            end += 1
        k0, k1 = bands[start][0], bands[end][0]
        nxt = (edge + 1) % n
        right = [(outlines[k][nxt][0], outlines[k][nxt][1], levels[k]) for k in range(k0, k1 + 2)]
        left = [(outlines[k][edge][0], outlines[k][edge][1], levels[k]) for k in range(k1 + 1, k0 - 1, -1)]
        points = _simplify([left[-1], *right, *left[:-1]])
        normal = bands[start][1]
        z0, z1 = levels[k0], levels[k1 + 1]
        cx, cy = centre_at((z0 + z1) / 2)
        mid = _centroid3(points)
        if normal[0] * (mid[0] - cx) + normal[1] * (mid[1] - cy) < 0:
            normal = (-normal[0], -normal[1], -normal[2])
        faces.append(_Face(points, normal, z0, z1))
        start = end + 1
    return faces


def _face_at(faces: list[_Face], z: float, above: bool) -> _Face:
    for f in faces:
        if (f.z0 - TOL <= z < f.z1 - TOL) if above else (f.z0 + TOL < z <= f.z1 + TOL):
            return f
    raise ValueError(f"no wall face at z = {z:g}")


def _rise(face: _Face) -> float:
    """Sine of the face's angle to the horizontal: the height gained per length along the plate."""
    return math.sqrt(max(0.0, 1 - face.normal[2] ** 2))


def _rise_at(faces: list[_Face], z: float, above: bool) -> float:
    """The rise of the face at z; 0 where the wall has no face (it vanishes there)."""
    try:
        return _rise(_face_at(faces, z, above))
    except ValueError:
        return 0.0


def _clip(points: list[Vec], z0: float, z1: float) -> list[Vec]:
    """The part of a planar polygon between two horizontal planes (Sutherland-Hodgman)."""

    def cut(pts: list[Vec], level: float, keep_above: bool) -> list[Vec]:
        out: list[Vec] = []
        for i, p in enumerate(pts):
            q = pts[(i + 1) % len(pts)]
            p_in = p[2] >= level - TOL if keep_above else p[2] <= level + TOL
            q_in = q[2] >= level - TOL if keep_above else q[2] <= level + TOL
            if p_in:
                out.append(p)
            if p_in != q_in:
                r = (level - p[2]) / (q[2] - p[2])
                out.append((p[0] + r * (q[0] - p[0]), p[1] + r * (q[1] - p[1]), level))
        return out

    clipped = cut(cut(points, z0, True), z1, False)
    snapped = [(x, y, z0 if abs(z - z0) <= TOL else z1 if abs(z - z1) <= TOL else z) for x, y, z in clipped]
    return _simplify(snapped)


def _mitre(lower: ShellPanel, upper: ShellPanel, t: float, mitres: dict[str, list[Plane]]) -> None:
    """Each plate keeps its side of the bisector plane through the inner bend line, so they touch without
    overlapping."""
    shared = [p for p in lower.points if any(_distance(p, q) < 1e-6 for q in upper.points)]
    if len(shared) != 2:
        return
    edge = _unit(_sub(shared[1], shared[0]))
    n1, n2 = lower.normal, upper.normal
    k = t / (1 + _dot(n1, n2))
    offset = (k * (n1[0] + n2[0]), k * (n1[1] + n2[1]), k * (n1[2] + n2[2]))
    normal = _unit(_cross(edge, offset))
    if _dot(normal, _sub(_centroid3(list(upper.points)), shared[0])) < 0:
        normal = (-normal[0], -normal[1], -normal[2])
    mitres.setdefault(lower.name, []).append((shared[0], normal))
    mitres.setdefault(upper.name, []).append((shared[0], (-normal[0], -normal[1], -normal[2])))


def reflex_mitres(
    panels: Sequence[ShellPanel], others: Sequence[ShellPanel], t: float, mitres: dict[str, list[Plane]]
) -> None:
    """Mitre plates of different walls that share an edge where the outside turns inwards (a reflex corner, for example
    a section that narrows from a flare to a straight side): there the plates, thickened outwards, would overlap. At a
    convex corner they do not, and nothing is cut. ``others`` may be the plates of another shell of the same
    thickness (for example a roof meeting the wall of a box)."""
    seen: set[tuple[str, str]] = set()
    for p in panels:
        for q in others:
            key = (min(p.name, q.name), max(p.name, q.name))
            if p.name == q.name or p.wall == q.wall or key in seen:
                continue
            shared = [a for a in p.points if any(_distance(a, b) < 1e-6 for b in q.points)]
            if len(shared) != 2 or abs(_dot(p.normal, q.normal)) > 1 - 1e-9:
                continue
            seen.add(key)
            if _dot(p.normal, _sub(_centroid3(list(q.points)), shared[0])) > PLANAR_TOL:
                _mitre(p, q, t, mitres)


def _simplify(points: list[Vec]) -> list[Vec]:
    """Without repeated points and without points on a straight line between their neighbours."""
    pts = _dedupe(points)
    changed = True
    while changed and len(pts) > 3:
        changed = False
        for i in range(len(pts)):
            a, b, c = pts[i - 1], pts[i], pts[(i + 1) % len(pts)]
            if _norm(_cross(_sub(b, a), _sub(c, b))) <= 1e-9 * max(1.0, _norm(_sub(c, a))) ** 2:
                del pts[i]
                changed = True
                break
    return pts


def _dedupe(points: list[Vec]) -> list[Vec]:
    out: list[Vec] = []
    for p in points:
        if not out or _distance(p, out[-1]) > 1e-9:
            out.append(p)
    while len(out) > 1 and _distance(out[0], out[-1]) <= 1e-9:
        out.pop()
    return out


def _newell(pts: list[Vec]) -> Vec:
    n = [0.0, 0.0, 0.0]
    for a, b in zip(pts, [*pts[1:], pts[0]], strict=True):
        n[0] += (a[1] - b[1]) * (a[2] + b[2])
        n[1] += (a[2] - b[2]) * (a[0] + b[0])
        n[2] += (a[0] - b[0]) * (a[1] + b[1])
    return _unit((n[0], n[1], n[2]))


def _centroid2(pts: Sequence[Point2]) -> Point2:
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def _centroid3(pts: Sequence[Vec]) -> Vec:
    n = len(pts)
    return sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n, sum(p[2] for p in pts) / n


def _sub(a: Vec, b: Vec) -> Vec:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def _dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec, b: Vec) -> Vec:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _norm(a: Vec) -> float:
    return math.sqrt(_dot(a, a))


def _distance(a: Vec, b: Vec) -> float:
    return _norm(_sub(a, b))


def _unit(a: Vec) -> Vec:
    n = _norm(a)
    return a[0] / n, a[1] / n, a[2] / n
