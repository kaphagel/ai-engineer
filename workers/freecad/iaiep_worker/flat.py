"""Flat patterns of planar plates (pure Python, no FreeCAD)."""

import math

Vec = tuple[float, float, float]
Point2 = tuple[float, float]


def flat_contour(points: list[Vec], normal: Vec) -> list[Point2]:
    """Face outline in its own plane: u horizontal, v up the plate, origin at the lower-left corner.
    A horizontal plate has no 'up'; its u axis is then x."""
    n = unit(normal)
    u = cross((0.0, 0.0, 1.0), n)
    u = unit(u) if dot(u, u) > 1e-18 else (1.0, 0.0, 0.0)
    v = cross(n, u)
    if v[2] < 0:
        u, v = (-u[0], -u[1], -u[2]), (-v[0], -v[1], -v[2])
    coords = [(dot(p, u), dot(p, v)) for p in points]
    min_u = min(c[0] for c in coords)
    min_v = min(c[1] for c in coords)
    return [(cu - min_u, cv - min_v) for cu, cv in coords]


def flat_contours(outer: list[Vec], holes: list[list[Vec]], normal: Vec) -> tuple[list[Point2], list[list[Point2]]]:
    """As ``flat_contour``, with the holes of the face in the same coordinates (origin from the outline)."""
    n = len(outer)
    flat = flat_contour(outer + [p for hole in holes for p in hole], normal)
    origin_u = min(c[0] for c in flat[:n])
    origin_v = min(c[1] for c in flat[:n])
    shifted = [(u - origin_u, v - origin_v) for u, v in flat]
    result, start = [], n
    for hole in holes:
        result.append(shifted[start : start + len(hole)])
        start += len(hole)
    return shifted[:n], result


def flat_size(contour: list[Point2]) -> tuple[float, float]:
    return max(c[0] for c in contour), max(c[1] for c in contour)


def polygon_area(contour: list[Point2]) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(contour, [*contour[1:], contour[0]], strict=True))) / 2


def unit(v: Vec) -> Vec:
    n = math.sqrt(dot(v, v))
    return v[0] / n, v[1] / n, v[2] / n


def dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a: Vec, b: Vec) -> Vec:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]
