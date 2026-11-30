"""Bent plates (sheet metal): section, size and flat pattern of a plate bent along straight lines (ADR-0017).

Pure Python, no FreeCAD; the platform's own calculation, independent of the worker's.

The section is a *walk* on one face of the plate (face A) in the plane of a section frame: it starts at (0, 0)
heading +x, runs ``legs[0]``, bends by ``bends[0]`` degrees, runs ``legs[1]``, and so on. Leg lengths are the straight
(tangent-to-tangent) lengths, the same on both faces. The thickness lies on the left of the walk (towards +y at the
start). A positive bend turns left, towards the thickness: face A is then the outer face of that bend; a negative
bend turns right and face A is the inner face. Every bend has the same inner radius.

The flat pattern runs along the extrusion (u, 0 to the length) and across the developed width (v, from the start
of the walk). The developed width uses a K-factor: each bend adds |angle| x (inner radius + K x thickness).
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

Point2 = tuple[float, float]
ARC_STEP_DEG = 1.0  # sampling of arcs for extents


@dataclass(frozen=True)
class Leg:
    start: Point2  # on face A
    heading: float  # radians
    length: float
    v_start: float  # where the leg starts on the flat pattern

    @property
    def direction(self) -> Point2:
        return math.cos(self.heading), math.sin(self.heading)

    @property
    def left(self) -> Point2:
        """Unit normal towards the thickness."""
        return -math.sin(self.heading), math.cos(self.heading)


def bend_allowance(angle_deg: float, inner_radius: float, thickness: float, k_factor: float) -> float:
    return math.radians(abs(angle_deg)) * (inner_radius + k_factor * thickness)


def developed_width(
    legs: Sequence[float], bends: Sequence[float], inner_radius: float, thickness: float, k_factor: float
) -> float:
    return sum(legs) + sum(bend_allowance(b, inner_radius, thickness, k_factor) for b in bends)


def bend_lines(
    legs: Sequence[float], bends: Sequence[float], inner_radius: float, thickness: float, k_factor: float
) -> list[float]:
    """Position of each bend's centre line across the flat pattern (v)."""
    lines, v = [], 0.0
    for length, angle in zip(legs, bends, strict=False):
        allowance = bend_allowance(angle, inner_radius, thickness, k_factor)
        lines.append(v + length + allowance / 2)
        v += length + allowance
    return lines


def section_area(legs: Sequence[float], bends: Sequence[float], inner_radius: float, thickness: float) -> float:
    outer = inner_radius + thickness
    return thickness * sum(legs) + sum(math.radians(abs(b)) * (outer**2 - inner_radius**2) / 2 for b in bends)


def walk(
    legs: Sequence[float], bends: Sequence[float], inner_radius: float, thickness: float, k_factor: float
) -> list[Leg]:
    """The straight legs of the section with where they start on face A and on the flat pattern."""
    if len(bends) != len(legs) - 1:
        raise ValueError(f"{len(legs)} legs need {len(legs) - 1} bends, not {len(bends)}")
    found, point, heading, v = [], (0.0, 0.0), 0.0, 0.0
    for i, length in enumerate(legs):
        leg = Leg(point, heading, length, v)
        found.append(leg)
        if i == len(bends):
            break
        dx, dy = leg.direction
        end = (point[0] + dx * length, point[1] + dy * length)
        angle = math.radians(bends[i])
        nx, ny = leg.left
        radius = inner_radius + thickness if angle > 0 else inner_radius  # of face A
        side = 1.0 if angle > 0 else -1.0
        centre = (end[0] + side * nx * radius, end[1] + side * ny * radius)
        point = _rotate(end, centre, angle)
        heading += angle
        v += length + bend_allowance(bends[i], inner_radius, thickness, k_factor)
    return found


def outline(legs: Sequence[float], bends: Sequence[float], inner_radius: float, thickness: float) -> list[Point2]:
    """Closed section boundary as points (arcs sampled), face A forwards, face B backwards."""
    face_a, face_b = [], []
    steps = walk(legs, bends, inner_radius, thickness, 0.0)
    for i, leg in enumerate(steps):
        dx, dy = leg.direction
        nx, ny = leg.left
        end = (leg.start[0] + dx * leg.length, leg.start[1] + dy * leg.length)
        for p in (leg.start, end):
            face_a.append(p)
            face_b.append((p[0] + nx * thickness, p[1] + ny * thickness))
        if i == len(bends):
            break
        angle = math.radians(bends[i])
        radius = inner_radius + thickness if angle > 0 else inner_radius
        side = 1.0 if angle > 0 else -1.0
        centre = (end[0] + side * nx * radius, end[1] + side * ny * radius)
        n = max(1, math.ceil(abs(bends[i]) / ARC_STEP_DEG))
        for k in range(1, n):
            face_a.append(_rotate(end, centre, angle * k / n))
            b = (end[0] + nx * thickness, end[1] + ny * thickness)
            face_b.append(_rotate(b, centre, angle * k / n))
    return face_a + face_b[::-1]


def hole_leg(v: float, radius: float, steps: Sequence[Leg]) -> tuple[Leg, float] | None:
    """The leg a hole at ``v`` across the flat pattern lies in, with its distance along the leg; None if it
    touches a bend or lies outside the plate."""
    for leg in steps:
        t = v - leg.v_start
        if radius - 1e-9 <= t <= leg.length - radius + 1e-9:
            return leg, t
    return None


def _rotate(p: Point2, centre: Point2, angle: float) -> Point2:
    c, s = math.cos(angle), math.sin(angle)
    x, y = p[0] - centre[0], p[1] - centre[1]
    return centre[0] + c * x - s * y, centre[1] + s * x + c * y
