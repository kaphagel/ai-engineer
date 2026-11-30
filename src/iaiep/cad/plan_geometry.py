"""Geometry of plan parts computed from the plan itself (pure Python, no FreeCAD; ADR-0007 step 3).

The checks compare these values with what the worker measured on the model: flat size and area of plates,
bounding boxes and volumes of members, plates and bought-in envelopes, and the BOM masses. Written for the
platform; it shares no code with the worker.
"""

import math
from collections.abc import Sequence

from iaiep.cad import sheet
from iaiep.cad.plan import BentPlate, BoughtIn, Cut, Plate, Profile, Tube, Vec3

Point2 = tuple[float, float]
Box = tuple[float, float, float, float, float, float]  # xmin, ymin, zmin, xmax, ymax, zmax


def face_axes(normal: Vec3) -> tuple[Vec3, Vec3]:
    """Flat-pattern axes of a plate face: u horizontal (x for a horizontal plate), v up the plate."""
    n = _unit(normal)
    u = _cross((0.0, 0.0, 1.0), n)
    u = _unit(u) if _dot(u, u) > 1e-18 else (1.0, 0.0, 0.0)
    v = _cross(n, u)
    if v[2] < 0:
        u, v = _neg(u), _neg(v)
    return u, v


def flat_contour(outline: Sequence[Vec3], normal: Vec3) -> list[Point2]:
    u, v = face_axes(normal)
    coords = [(_dot(p, u), _dot(p, v)) for p in outline]
    u0, v0 = min(c[0] for c in coords), min(c[1] for c in coords)
    return [(a - u0, b - v0) for a, b in coords]


def flat_size(contour: Sequence[Point2]) -> tuple[float, float]:
    return max(c[0] for c in contour) - min(c[0] for c in contour), max(c[1] for c in contour) - min(
        c[1] for c in contour
    )


def polygon_area(points: Sequence[Point2]) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, [*points[1:], points[0]], strict=True))) / 2


def area_3d(outline: Sequence[Vec3]) -> float:
    """Area of a planar polygon in space (Newell)."""
    n = [0.0, 0.0, 0.0]
    for a, b in zip(outline, [*outline[1:], outline[0]], strict=True):
        n[0] += (a[1] - b[1]) * (a[2] + b[2])
        n[1] += (a[2] - b[2]) * (a[0] + b[0])
        n[2] += (a[0] - b[0]) * (a[1] + b[1])
    return math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2) / 2


def box(part: Plate | Profile | Tube | BoughtIn | BentPlate) -> Box:
    """Bounding box of the part as the plan defines it (before cuts)."""
    if isinstance(part, BentPlate):
        section = [
            _on_section(part, p)
            for p in sheet.outline(part.legs_mm, part.bends_deg, part.inner_radius_mm, part.thickness_mm)
        ]
        end = _scale(_unit(part.direction), part.length_mm)
        return _box([*section, *[_add(p, end) for p in section]])
    if isinstance(part, Plate | BoughtIn):
        return _box([*part.outline, *[_add(p, part.extrude) for p in part.outline]])
    if isinstance(part, Profile):
        section = [_add(part.origin, _add(_scale(part.x_axis, a), _scale(part.y_axis, b))) for a, b in part.outline]
        end = _scale(part.direction, part.length_mm)
        return _box([*section, *[_add(p, end) for p in section]])
    d, r = _unit(part.direction), part.outer_diameter_mm / 2
    ends = [part.origin, _add(part.origin, _scale(d, part.length_mm))]
    reach = [r * math.sqrt(max(0.0, 1 - c * c)) for c in d]
    lo = tuple(min(e[i] for e in ends) - reach[i] for i in range(3))
    hi = tuple(max(e[i] for e in ends) + reach[i] for i in range(3))
    return lo[0], lo[1], lo[2], hi[0], hi[1], hi[2]


def volume(part: Plate | Profile | Tube | BoughtIn | BentPlate, cuts: Sequence[Cut] = ()) -> float:
    """Volume in mm³. For plates, prism cuts (openings) through the plate are subtracted; half-space cuts
    (mitres) are not, they remove only a sliver along an edge. Holes of a bent plate lie in straight legs, square to
    the plate."""
    if isinstance(part, BentPlate):
        area = sheet.section_area(part.legs_mm, part.bends_deg, part.inner_radius_mm, part.thickness_mm)
        holes = sum(math.pi * (h.diameter_mm / 2) ** 2 for h in part.holes) * part.thickness_mm
        return area * part.length_mm - holes
    if isinstance(part, Plate | BoughtIn):
        extrude = math.sqrt(_dot(part.extrude, part.extrude))
        n = _unit(part.extrude)
        # An opening along an oblique axis removes (section area) x (thickness) / cos(angle to the normal).
        holes = sum(
            area_3d(c.outline) / abs(_dot(n, _unit(c.extrude)))
            for c in cuts
            if c.target == part.name and c.outline is not None and c.extrude is not None
        )
        return (area_3d(part.outline) - holes) * extrude if isinstance(part, Plate) else area_3d(part.outline) * extrude
    if isinstance(part, Profile):
        return polygon_area(part.outline) * part.length_mm
    r, t = part.outer_diameter_mm / 2, part.wall_thickness_mm
    if part.solid:
        return math.pi * r * r * part.length_mm
    return math.pi * (r * r - (r - t) ** 2) * part.length_mm


def mass_kg(part: Plate | Profile | Tube | BoughtIn | BentPlate, cuts: Sequence[Cut] = ()) -> float:
    """BOM mass: plates from their volume and density, members from the catalogue mass per metre, bought-in
    items from the catalogue."""
    if isinstance(part, Plate | BentPlate):
        return volume(part, cuts) * 1e-9 * part.density_kg_m3
    if isinstance(part, Profile | Tube):
        return part.section.mass_per_m_kg * part.length_mm / 1000
    return part.mass_kg


def developed_size(part: BentPlate) -> tuple[float, float]:
    """Flat pattern of a bent plate: length by developed width (with the plan's K-factor)."""
    width = sheet.developed_width(part.legs_mm, part.bends_deg, part.inner_radius_mm, part.thickness_mm, part.k_factor)
    return part.length_mm, width


def _on_section(part: BentPlate, p: tuple[float, float]) -> Vec3:
    x, y = _unit(part.x_axis), _unit(part.y_axis)
    return _add(part.origin, _add(_scale(x, p[0]), _scale(y, p[1])))


def _box(points: Sequence[Vec3]) -> Box:
    xs, ys, zs = ([p[i] for p in points] for i in range(3))
    return min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)


def _add(a: Vec3, b: Vec3) -> Vec3:
    return a[0] + b[0], a[1] + b[1], a[2] + b[2]


def _scale(a: Vec3, k: float) -> Vec3:
    return a[0] * k, a[1] * k, a[2] * k


def _neg(a: Vec3) -> Vec3:
    return -a[0], -a[1], -a[2]


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _unit(a: Vec3) -> Vec3:
    n = math.sqrt(_dot(a, a))
    return a[0] / n, a[1] / n, a[2] / n
