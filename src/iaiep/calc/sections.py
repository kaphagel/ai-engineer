"""Section properties from a section's outline (ADR-0021; gap G-1): area, centroid and second moment of area of a
simple polygon, exact for any section the plan draws (angle, channel, flat bar, ...), so no catalogue table of
section properties is needed. Coordinates in mm: ``u`` across, ``h`` the height the bending axis is parallel to."""

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Properties:
    area_mm2: float
    centroid_h_mm: float
    i_mm4: float  # second moment of area about the horizontal axis through the centroid

    def combined(self, other: "Properties") -> "Properties":
        """Two parts acting together (parallel-axis theorem)."""
        area = self.area_mm2 + other.area_mm2
        h = (self.area_mm2 * self.centroid_h_mm + other.area_mm2 * other.centroid_h_mm) / area
        i = sum(p.i_mm4 + p.area_mm2 * (p.centroid_h_mm - h) ** 2 for p in (self, other))
        return Properties(area, h, i)


def polygon(points: Sequence[tuple[float, float]]) -> Properties:
    """Properties of a simple polygon given by its corners (u, h) in order, either direction."""
    if len(points) < 3:
        raise ValueError("a section outline needs at least 3 corners")
    area = first = second = 0.0
    for (u0, h0), (u1, h1) in zip(points, [*points[1:], points[0]], strict=True):
        cross = u0 * h1 - u1 * h0
        area += cross / 2
        first += (h0 + h1) * cross / 6
        second += (h0 * h0 + h0 * h1 + h1 * h1) * cross / 12
    if area < 0:
        area, first, second = -area, -first, -second
    if area <= 0:
        raise ValueError("a section outline has no area")
    h = first / area
    return Properties(area, h, second - area * h * h)


def rectangle(width_mm: float, height_mm: float, bottom_h_mm: float) -> Properties:
    return Properties(width_mm * height_mm, bottom_h_mm + height_mm / 2, width_mm * height_mm**3 / 12)
