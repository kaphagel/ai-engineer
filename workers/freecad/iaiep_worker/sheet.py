"""Section of a plate bent along straight lines, as lines and arcs (pure Python, no FreeCAD; ADR-0017).

The worker's own implementation, independent of the platform's (``iaiep.cad.sheet``). The section is a walk on one
face (A) starting at (0, 0) along +x, with the thickness on the left: straight ``legs`` (tangent lengths) and signed
``bends`` in degrees between them (positive: towards the thickness, face A outer; negative: face A inner).
"""

import math
from dataclasses import dataclass

Point2 = tuple[float, float]
Line = tuple[str, Point2, Point2]
Arc = tuple[str, Point2, Point2, Point2]


@dataclass(frozen=True)
class _Step:
    start: Point2
    end: Point2
    direction: Point2
    left: Point2
    arc: tuple[Point2, float] | None  # centre and angle (radians) of the bend after this leg, on face A


def _rotate(p: Point2, centre: Point2, angle: float) -> Point2:
    c, s = math.cos(angle), math.sin(angle)
    x, y = p[0] - centre[0], p[1] - centre[1]
    return centre[0] + c * x - s * y, centre[1] + s * x + c * y


def _steps(legs: list[float], bends: list[float], radius: float, thickness: float) -> list[_Step]:
    point, heading, out = (0.0, 0.0), 0.0, []
    for i, length in enumerate(legs):
        d = (math.cos(heading), math.sin(heading))
        n = (-d[1], d[0])
        end = (point[0] + d[0] * length, point[1] + d[1] * length)
        arc = None
        if i < len(bends):
            angle = math.radians(bends[i])
            r = radius + thickness if angle > 0 else radius
            side = 1.0 if angle > 0 else -1.0
            arc = ((end[0] + side * n[0] * r, end[1] + side * n[1] * r), angle)
            heading += angle
        out.append(_Step(point, end, d, n, arc))
        if arc:
            point = _rotate(end, arc[0], arc[1])
    return out


def segments(legs: list[float], bends: list[float], radius: float, thickness: float) -> list[Line | Arc]:
    """Closed section boundary, face A forwards, end cap, face B backwards, start cap."""

    def off(p: Point2, n: Point2) -> Point2:
        return p[0] + n[0] * thickness, p[1] + n[1] * thickness

    steps = _steps(legs, bends, radius, thickness)
    face_a: list[Line | Arc] = []
    face_b: list[Line | Arc] = []
    for s in steps:
        face_a.append(("line", s.start, s.end))
        face_b.append(("line", off(s.start, s.left), off(s.end, s.left)))
        if s.arc:
            centre, angle = s.arc
            b0 = off(s.end, s.left)
            face_a.append(("arc", s.end, _rotate(s.end, centre, angle / 2), _rotate(s.end, centre, angle)))
            face_b.append(("arc", b0, _rotate(b0, centre, angle / 2), _rotate(b0, centre, angle)))
    reverse: list[Line | Arc] = []
    for seg in face_b[::-1]:
        if len(seg) == 3:
            reverse.append(("line", seg[2], seg[1]))
        else:
            reverse.append(("arc", seg[3], seg[2], seg[1]))
    last, first = steps[-1], steps[0]
    return [
        *face_a,
        ("line", last.end, off(last.end, last.left)),
        *reverse,
        ("line", off(first.start, first.left), first.start),
    ]


def developed_width(legs: list[float], bends: list[float], radius: float, thickness: float, k: float) -> float:
    return sum(legs) + sum(math.radians(abs(b)) * (radius + k * thickness) for b in bends)


def bend_lines(legs: list[float], bends: list[float], radius: float, thickness: float, k: float) -> list[float]:
    """Centre line of each bend across the flat pattern."""
    lines, v = [], 0.0
    for length, b in zip(legs, bends, strict=False):
        allowance = math.radians(abs(b)) * (radius + k * thickness)
        lines.append(v + length + allowance / 2)
        v += length + allowance
    return lines


def hole_on_face(
    v: float, legs: list[float], bends: list[float], radius: float, thickness: float, k: float
) -> tuple[Point2, Point2]:
    """Point on face A and the normal into the thickness of a hole at ``v`` across the flat pattern."""
    start = 0.0
    for i, s in enumerate(_steps(legs, bends, radius, thickness)):
        t = v - start
        if 0 <= t <= legs[i]:
            return (s.start[0] + s.direction[0] * t, s.start[1] + s.direction[1] * t), s.left
        if i < len(bends):
            start += legs[i] + math.radians(abs(bends[i])) * (radius + k * thickness)
    raise ValueError(f"no straight leg at v = {v}")
