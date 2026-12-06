"""General geometric capability: plates folded along straight lines between planar facets (ADR-0023 slice C).

A folded plate is given by its inner face as planar facets; facets that share an edge are folded along it. The
first use is the round-to-rectangle transition, developed by triangulation as sheet-metal shops do: every corner of
the rectangle is the apex of a fan of triangles up to an arc of the circle, and every side of the rectangle is one
triangle up to the point of the circle above its middle. The plate is unfolded into its flat pattern facet by facet
(exact for plane facets); the fold lines are drawn on it. The flat pattern is that of the inner face.

Pure Python, no FreeCAD and no knowledge of the equipment.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

Vec = tuple[float, float, float]
Point2 = tuple[float, float]

TOL = 1e-6


@dataclass(frozen=True)
class Folded:
    facets: list[list[Vec]]  # inner face, each planar, vertices in order
    outward: list[Vec]  # unit normal of each facet, towards the thickness
    outline: list[Point2]  # flat pattern of the inner face, closed contour
    fold_lines: list[tuple[Point2, Point2]]


def round_to_rectangle(
    base_centre: Vec,
    length: float,
    width: float,
    top_centre: Vec,
    diameter: float,
    segments: int,
    seams: str = "y",
) -> list[list[list[Vec]]]:
    """The inner faces of a round-to-rectangle transition as two halves of facets. The rectangle (``length`` along x,
    ``width`` along y) is horizontal at ``base_centre``; the circle is horizontal at ``top_centre``, above it. Each
    corner's fan has ``segments`` triangles. The halves are split at the middle of the two sides facing ±``seams``.

    Corners k = 0..3 run counter-clockwise from (+x, -y). Side k runs from corner k to corner k + 1 and faces the
    direction 90k degrees; its apex is the circle point in that direction. Corner k's fan covers the arc from
    90(k - 1) to 90k degrees, between its two sides."""
    if seams not in ("x", "y"):
        raise ValueError("seams must be 'x' or 'y'")
    if segments < 1 or diameter <= 0 or length <= 0 or width <= 0 or top_centre[2] <= base_centre[2]:
        raise ValueError("a transition needs a positive size, at least one segment per corner and the circle above")
    a, b, (cx, cy, z0) = length / 2, width / 2, base_centre
    r, (tx, ty, z1) = diameter / 2, top_centre
    corner = [(cx + a, cy - b, z0), (cx + a, cy + b, z0), (cx - a, cy + b, z0), (cx - a, cy - b, z0)]

    def on_circle(deg: float) -> Vec:
        return (tx + r * math.cos(math.radians(deg)), ty + r * math.sin(math.radians(deg)), z1)

    def side(k: int, part: str = "whole") -> list[Vec]:
        s, e, apex = corner[k], corner[(k + 1) % 4], on_circle(90.0 * k)
        mid = ((s[0] + e[0]) / 2, (s[1] + e[1]) / 2, z0)
        return {"whole": [s, e, apex], "first": [s, mid, apex], "second": [mid, e, apex]}[part]

    def fan(k: int) -> list[list[Vec]]:
        a0 = 90.0 * (k - 1)
        return [
            [corner[k], on_circle(a0 + 90.0 * (j + 1) / segments), on_circle(a0 + 90.0 * j / segments)]
            for j in range(segments)
        ]

    first_seam, second_seam = (0, 2) if seams == "x" else (1, 3)
    halves: list[list[list[Vec]]] = [[side(second_seam, "second")], []]
    half = 0
    for step in range(1, 4 + 1):  # round from the second seam side's middle
        k = (second_seam + step) % 4
        halves[half] += fan(k)
        if k == first_seam:
            halves[half].append(side(k, "first"))
            half = 1
            halves[half].append(side(k, "second"))
        elif k != second_seam:
            halves[half].append(side(k))
    halves[1].append(side(second_seam, "first"))
    return halves


def folded(facets: Sequence[Sequence[Vec]], axis_point: Vec, axis: Vec) -> Folded:
    """The folded plate of ``facets`` (inner face), thickened away from the axis through ``axis_point`` along
    ``axis``, with its flat pattern. The facets must form one strip connected by shared edges."""
    faces = [list(f) for f in facets]
    outward = []
    for f in faces:
        n = _unit(_newell(f))
        c = _centroid(f)
        radial = _sub(c, _add(axis_point, _scale(_unit(axis), _dot(_sub(c, axis_point), _unit(axis)))))
        outward.append(n if _dot(n, radial) >= 0 else _neg(n))
    outline, folds = unfold(faces)
    return Folded(faces, outward, outline, folds)


def unfold(facets: Sequence[Sequence[Vec]]) -> tuple[list[Point2], list[tuple[Point2, Point2]]]:
    """Flat pattern of facets connected by shared edges: each facet is turned about its shared edge into the plane
    of the one before it. Returns the closed outline (edges of one facet only) and the fold lines (shared edges)."""
    n = len(facets)
    flat: dict[int, list[Point2]] = {0: _in_plane(facets[0])}
    shared = _shared_edges(facets)
    queue, folds = [0], []
    while queue:
        i = queue.pop(0)
        for j, (ai, bi, aj, bj) in shared.get(i, []):
            if j in flat:
                continue
            p, q = flat[i][ai], flat[i][bi]
            flat[j] = _attach(facets[j], aj, bj, p, q, _centroid2(flat[i]))
            folds.append((p, q))
            queue.append(j)
    if len(flat) != n:
        raise ValueError("the facets of a folded plate must be connected by shared edges")
    edges: dict[tuple[tuple[float, float], tuple[float, float]], int] = {}
    segments: list[tuple[Point2, Point2]] = []
    for i in range(n):
        pts = flat[i]
        for k in range(len(pts)):
            a, b = pts[k], pts[(k + 1) % len(pts)]
            key = (_key(a), _key(b))
            if (key[1], key[0]) in edges:
                edges[(key[1], key[0])] += 1
                continue
            edges[key] = 1
            segments.append((a, b))
    boundary = [(a, b) for a, b in segments if edges[(_key(a), _key(b))] == 1]
    outline = _chain(boundary)
    return _canonical(outline, folds)


def _canonical(
    outline: list[Point2], folds: list[tuple[Point2, Point2]]
) -> tuple[list[Point2], list[tuple[Point2, Point2]]]:
    """The flat pattern turned to its smallest bounding rectangle (longer side along u), its lower left corner at the
    origin: a deterministic orientation for the parts list and the DXF."""
    best: tuple[float, float, float] | None = None
    for a, b in zip(outline, [*outline[1:], outline[0]], strict=True):
        angle = math.atan2(b[1] - a[1], b[0] - a[0])
        c, s = math.cos(-angle), math.sin(-angle)
        us = [p[0] * c - p[1] * s for p in outline]
        vs = [p[0] * s + p[1] * c for p in outline]
        w, h = max(us) - min(us), max(vs) - min(vs)
        if h > w + TOL:
            angle += math.pi / 2
            w, h = h, w
        area = round(w * h, 3)
        if best is None or area < best[0] - 1e-3:
            best = (area, angle, w)
    assert best is not None
    c, s = math.cos(-best[1]), math.sin(-best[1])

    def turn(p: Point2) -> Point2:
        return p[0] * c - p[1] * s, p[0] * s + p[1] * c

    turned = [turn(p) for p in outline]
    u0, v0 = min(p[0] for p in turned), min(p[1] for p in turned)

    def place(p: Point2) -> Point2:
        q = turn(p)
        return q[0] - u0, q[1] - v0

    return [place(p) for p in outline], [(place(a), place(b)) for a, b in folds]


def fold_wedges(facets: Sequence[Sequence[Vec]], outward: Sequence[Vec], t: float) -> list[tuple[Vec, Vec, float]]:
    """Every fold as (start, end, angle between the facets' normals in radians); refuses a fold that turns
    outwards (the thickened facets would overlap)."""
    result = []
    for i, items in _shared_edges(facets).items():
        for j, (ai, bi, _, _) in items:
            if j < i:
                continue
            a, b = facets[i][ai], facets[i][bi]
            if _dot(outward[i], _sub(_centroid(facets[j]), a)) > TOL * max(1.0, t):
                raise ValueError("a folded plate may only fold away from its thickness (like a transition)")
            cos = max(-1.0, min(1.0, _dot(outward[i], outward[j])))
            result.append((a, b, math.acos(cos)))
    return result


def folded_volume(facets: Sequence[Sequence[Vec]], outward: Sequence[Vec], t: float) -> float:
    """Volume of the thickened facets plus the mitred wedge along each fold, as the worker builds it."""
    area = sum(_norm(_newell(f)) / 2 for f in facets)
    wedges = sum(_norm(_sub(b, a)) * t * t * math.tan(angle / 2) for a, b, angle in fold_wedges(facets, outward, t))
    return area * t + wedges


def _shared_edges(facets: Sequence[Sequence[Vec]]) -> dict[int, list[tuple[int, tuple[int, int, int, int]]]]:
    found: dict[int, list[tuple[int, tuple[int, int, int, int]]]] = {}
    for i, f in enumerate(facets):
        for j in range(i + 1, len(facets)):
            g = facets[j]
            for ai in range(len(f)):
                bi = (ai + 1) % len(f)
                aj = _index(g, f[ai])
                bj = _index(g, f[bi])
                if aj is not None and bj is not None:
                    found.setdefault(i, []).append((j, (ai, bi, aj, bj)))
                    found.setdefault(j, []).append((i, (aj, bj, ai, bi)))
    return found


def _index(points: Sequence[Vec], p: Vec) -> int | None:
    for k, q in enumerate(points):
        if _norm(_sub(p, q)) < TOL:
            return k
    return None


def _in_plane(f: Sequence[Vec]) -> list[Point2]:
    n = _unit(_newell(f))
    u = _unit(_sub(f[1], f[0]))
    v = _cross(n, u)
    return [(_dot(_sub(p, f[0]), u), _dot(_sub(p, f[0]), v)) for p in f]


def _attach(f: Sequence[Vec], ai: int, bi: int, p: Point2, q: Point2, away_from: Point2) -> list[Point2]:
    """Facet ``f`` laid flat so that its vertices ai and bi land on p and q, on the side of pq away from
    ``away_from``."""
    a, b = f[ai], f[bi]
    u = _unit(_sub(b, a))
    n = _unit(_newell(f))
    v = _cross(n, u)
    local = [(_dot(_sub(x, a), u), _dot(_sub(x, a), v)) for x in f]
    ex, ey = q[0] - p[0], q[1] - p[1]
    length = math.hypot(ex, ey)
    ux, uy = ex / length, ey / length
    side = 1.0
    probe = next(c for k, c in enumerate(local) if k not in (ai, bi) and abs(c[1]) > TOL)
    px, py = p[0] + ux * probe[0] - uy * probe[1], p[1] + uy * probe[0] + ux * probe[1]
    if _cross2((ex, ey), (px - p[0], py - p[1])) * _cross2((ex, ey), (away_from[0] - p[0], away_from[1] - p[1])) > 0:
        side = -1.0
    return [(p[0] + ux * c[0] - uy * c[1] * side, p[1] + uy * c[0] + ux * c[1] * side) for c in local]


def _chain(segments: list[tuple[Point2, Point2]]) -> list[Point2]:
    nxt: dict[tuple[float, float], tuple[Point2, Point2]] = {}
    for a, b in segments:
        nxt[_key(a)] = (a, b)
    start = segments[0][0]
    outline = [start]
    current = segments[0][1]
    for _ in range(len(segments)):
        if _key(current) == _key(start):
            break
        outline.append(current)
        current = nxt[_key(current)][1]
    else:
        raise ValueError("the flat pattern's outline is not one closed loop")
    if len(outline) != len(segments):
        raise ValueError("the flat pattern's outline is not one closed loop")
    return _simplify2(outline)


def _simplify2(points: list[Point2]) -> list[Point2]:
    changed = True
    pts = list(points)
    while changed and len(pts) > 3:
        changed = False
        for i in range(len(pts)):
            a, b, c = pts[i - 1], pts[i], pts[(i + 1) % len(pts)]
            if (
                abs(_cross2((b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])))
                <= 1e-9 * max(1.0, math.hypot(c[0] - a[0], c[1] - a[1])) ** 2
                and (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) > 0
            ):
                del pts[i]
                changed = True
                break
    return pts


def _key(p: Point2) -> tuple[float, float]:
    return round(p[0], 4) + 0.0, round(p[1], 4) + 0.0


def _centroid(pts: Sequence[Vec]) -> Vec:
    k = len(pts)
    return sum(p[0] for p in pts) / k, sum(p[1] for p in pts) / k, sum(p[2] for p in pts) / k


def _centroid2(pts: Sequence[Point2]) -> Point2:
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def _newell(pts: Sequence[Vec]) -> Vec:
    n = [0.0, 0.0, 0.0]
    for a, b in zip(pts, [*pts[1:], pts[0]], strict=True):
        n[0] += (a[1] - b[1]) * (a[2] + b[2])
        n[1] += (a[2] - b[2]) * (a[0] + b[0])
        n[2] += (a[0] - b[0]) * (a[1] + b[1])
    return n[0], n[1], n[2]


def _cross2(a: Point2, b: Point2) -> float:
    return a[0] * b[1] - a[1] * b[0]


def _add(a: Vec, b: Vec) -> Vec:
    return a[0] + b[0], a[1] + b[1], a[2] + b[2]


def _sub(a: Vec, b: Vec) -> Vec:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def _scale(a: Vec, k: float) -> Vec:
    return a[0] * k, a[1] * k, a[2] * k


def _neg(a: Vec) -> Vec:
    return -a[0], -a[1], -a[2]


def _dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec, b: Vec) -> Vec:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _norm(a: Vec) -> float:
    return math.sqrt(_dot(a, a))


def _unit(a: Vec) -> Vec:
    n = _norm(a)
    return a[0] / n, a[1] / n, a[2] / n
