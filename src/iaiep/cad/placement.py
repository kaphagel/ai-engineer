"""General capability: place a library item on a plate (ADR-0007; v4 §9.1, AD-10).

Positions are given in the plate's own face coordinates, the same as its flat pattern: u horizontal, v up the
plate, origin at the lower-left corner of the plate outline (inner face). Each mounting becomes general plan
operations; no knowledge of the equipment or of the item:

- ``wall_opening``: a prism cut through the plate, the item's envelope on the outer face and, if it has one, a
  clearance zone in front of the envelope that no part may enter; a part hanging through the opening into the vessel
  (``inner_depth_mm``) is a keep-out zone of the opening's size inside.
- ``surface``: the item's envelope on the outer face, with its mass taken from the library item.
- ``nozzle``: a cylindrical hole on an axis tilted below the horizontal, pointing into the vessel, at the
  placement point on the outer face; a pipe from the inner face outwards, a flange on its outer end, the
  instrument's envelope on the flange (its sensing rod from there through the pipe into the vessel) and a withdrawal
  zone beyond it; optionally a shield of two flat legs
  inside the vessel above the axis, clipped to the inner face.

Every placement also reports the zone it occupies on the host's outer face (the outline of its parts projected
on the face), so that members standing on the face can be interrupted there.
"""

import itertools
import math
from dataclasses import dataclass, field

from iaiep.cad.plan import BoughtIn, Cut, Plate, Region, Section, Tube, Vec3
from iaiep.ekm.library import NozzleItem, SurfaceMountedItem, WallOpeningItem

Point2 = tuple[float, float]
CUT_MARGIN_MM = 1.0  # the cutting prism starts and ends this far outside the plate
EDGE_TOL_MM = 1e-6
CIRCLE_SEGMENTS = 32


@dataclass(frozen=True)
class FaceFrame:
    origin: Vec3  # lower-left corner of the flat outline, on the inner face
    u: Vec3
    v: Vec3
    n: Vec3  # outwards (the plate's thickness direction)
    thickness: float

    def point(self, u: float, v: float, w: float = 0.0) -> Vec3:
        """Global point at face coordinates (u, v) and distance w along n from the inner face."""
        return (
            self.origin[0] + self.u[0] * u + self.v[0] * v + self.n[0] * w,
            self.origin[1] + self.u[1] * u + self.v[1] * v + self.n[1] * w,
            self.origin[2] + self.u[2] * u + self.v[2] * v + self.n[2] * w,
        )

    def flat(self, outline: list[Vec3]) -> list[Point2]:
        return [(_dot(_sub(p, self.origin), self.u), _dot(_sub(p, self.origin), self.v)) for p in outline]


@dataclass(frozen=True)
class Zone:
    """Area a placed component occupies on its host's outer face, in global points on the face's plane."""

    host: str
    component: str
    corners: tuple[Vec3, ...]


@dataclass
class Placed:
    bought_in: list[BoughtIn] = field(default_factory=list)
    tubes: list[Tube] = field(default_factory=list)
    plates: list[Plate] = field(default_factory=list)
    cuts: list[Cut] = field(default_factory=list)
    regions: list[Region] = field(default_factory=list)
    zone: Zone | None = None
    # (label, part, partners (one of them), kind), ADR-0034
    joints: list[tuple[str, str, tuple[str, ...], str]] = field(default_factory=list)


def face_frame(plate: Plate) -> FaceFrame:
    """Face coordinates as in the worker's flat patterns: u = z x n (x for a horizontal plate), v = n x u
    pointing up."""
    n = _unit(plate.extrude)
    u = _cross((0.0, 0.0, 1.0), n)
    u = _unit(u) if _dot(u, u) > 1e-18 else (1.0, 0.0, 0.0)
    v = _cross(n, u)
    if v[2] < 0:
        u, v = _neg(u), _neg(v)
    coords = [(_dot(p, u), _dot(p, v)) for p in plate.outline]
    min_u, min_v = min(c[0] for c in coords), min(c[1] for c in coords)
    p0 = plate.outline[0]
    du, dv = _dot(p0, u) - min_u, _dot(p0, v) - min_v
    origin = (p0[0] - u[0] * du - v[0] * dv, p0[1] - u[1] * du - v[1] * dv, p0[2] - u[2] * du - v[2] * dv)
    return FaceFrame(origin, u, v, n, plate.thickness_mm)


def place(
    name: str,
    item: SurfaceMountedItem | WallOpeningItem | NozzleItem,
    host: Plate,
    u: float,
    v: float,
    tilt_deg: float | None = None,
    zone: str | None = None,
) -> Placed:
    if isinstance(item, SurfaceMountedItem):
        return place_surface(name, item, host, u, v, zone)
    if isinstance(item, WallOpeningItem):
        return place_wall_opening(name, item, host, u, v, zone)
    if tilt_deg is None:
        raise ValueError(f"{name}: a nozzle needs axis_tilt_deg")
    return place_nozzle(name, item, host, u, v, tilt_deg, zone)


def place_surface(
    name: str, item: SurfaceMountedItem, host: Plate, u: float, v: float, zone: str | None = None
) -> Placed:
    frame = face_frame(host)
    envelope = item.envelope
    _inside_plate(name, item.ref, host, frame, u, v, envelope.width_mm / 2, envelope.height_mm / 2)

    def rect(w: float) -> list[Vec3]:
        a, b = envelope.width_mm / 2, envelope.height_mm / 2
        return [frame.point(u + x, v + y, w) for x, y in ((-a, -b), (a, -b), (a, b), (-a, b))]

    placed = Placed()
    placed.bought_in.append(
        BoughtIn(
            name=name,
            role=item.kind,
            zone=zone or host.name,
            item=item.id,
            revision=item.revision,
            designation=item.designation,
            description=item.description,
            mass_kg=item.mass_kg,
            outline=rect(host.thickness_mm),
            extrude=_scale(frame.n, envelope.depth_mm),
        )
    )
    placed.zone = Zone(host.name, name, tuple(rect(host.thickness_mm)))
    placed.joints.append(("mounting", name, (host.name,), "bolt"))
    return placed


def place_wall_opening(
    name: str, item: WallOpeningItem, host: Plate, u: float, v: float, zone: str | None = None
) -> Placed:
    frame = face_frame(host)
    t = host.thickness_mm
    env, op = item.envelope, item.opening
    _inside_plate(name, item.ref, host, frame, u, v, env.width_mm / 2, env.height_mm / 2)

    def rect(width: float, height: float, w: float) -> list[Vec3]:
        a, b = width / 2, height / 2
        return [frame.point(u + x, v + y, w) for x, y in ((-a, -b), (a, -b), (a, b), (-a, b))]

    n = frame.n
    placed = Placed()
    opening = rect(op.width_mm, op.height_mm, -CUT_MARGIN_MM)
    placed.cuts.append(Cut(target=host.name, outline=opening, extrude=_scale(n, t + 2 * CUT_MARGIN_MM)))
    placed.bought_in.append(
        BoughtIn(
            name=name,
            role=item.kind,
            zone=zone or host.name,
            item=item.id,
            revision=item.revision,
            designation=item.designation,
            description=item.description,
            mass_kg=item.mass_kg,
            outline=rect(env.width_mm, env.height_mm, t),
            extrude=_scale(n, env.depth_mm),
        )
    )
    if item.clearance is not None:
        c = item.clearance
        front = t + env.depth_mm
        placed.regions.append(
            Region(
                id=f"{name}-clearance",
                purpose="keep_out",
                sections=[rect(c.width_mm, c.height_mm, front), rect(c.width_mm, c.height_mm, front + c.depth_mm)],
            )
        )
    if env.inner_depth_mm > 0:  # the part hanging through the opening: a space claim inside the vessel
        placed.regions.append(
            Region(
                id=f"{name}-inside",
                purpose="keep_out",
                sections=[rect(op.width_mm, op.height_mm, -env.inner_depth_mm), rect(op.width_mm, op.height_mm, 0)],
            )
        )
    placed.zone = Zone(host.name, name, tuple(rect(env.width_mm, env.height_mm, t)))
    placed.joints.append(("frame", name, (host.name,), "weld"))  # its frame welded round the opening
    return placed


def place_nozzle(
    name: str, item: NozzleItem, host: Plate, u: float, v: float, tilt_deg: float, zone: str | None = None
) -> Placed:
    frame = face_frame(host)
    t, n = host.thickness_mm, frame.n
    horizontal = _unit((n[0], n[1], 0.0))  # outwards; the axis points the other way, into the vessel
    tilt = math.radians(tilt_deg)
    axis = _unit((-horizontal[0] * math.cos(tilt), -horizontal[1] * math.cos(tilt), -math.sin(tilt)))
    cos_n = -_dot(axis, n)  # > 0: the axis enters the plate from outside
    if cos_n <= 0.05:
        raise ValueError(f"{name}: the nozzle axis is (nearly) parallel to {host.name}")
    pipe, flange, inst = item.pipe, item.flange, item.instrument
    r_hole = (pipe.outer_diameter_mm + item.hole_clearance_mm) / 2
    reach = r_hole * math.sqrt(max(0.0, 1 - cos_n * cos_n)) / cos_n  # extra axial length at the hole's rim
    outer = frame.point(u, v, t)  # where the axis meets the outer face
    inner = _add(outer, _scale(axis, t / cos_n))  # and the inner face
    _inside_plate(name, item.ref, host, frame, u, v, r_hole / cos_n + reach, r_hole / cos_n + reach)
    x_axis = _unit(_cross(axis, (0.0, 0.0, 1.0)))
    y_axis = _cross(x_axis, axis)

    def disc(centre: Vec3, radius: float) -> list[Vec3]:
        return [
            _add(centre, _add(_scale(x_axis, radius * math.cos(a)), _scale(y_axis, radius * math.sin(a))))
            for a in (2 * math.pi * k / CIRCLE_SEGMENTS for k in range(CIRCLE_SEGMENTS))
        ]

    placed = Placed()
    start = _add(inner, _scale(axis, reach + CUT_MARGIN_MM))
    placed.cuts.append(
        Cut(
            target=host.name,
            outline=disc(start, r_hole),
            extrude=_scale(axis, -(t / cos_n + 2 * reach + 2 * CUT_MARGIN_MM)),
        )
    )
    pipe_end = _add(inner, _scale(axis, -pipe.length_mm))
    placed.tubes.append(
        Tube(
            name=f"{name}-pipe",
            role="nozzle pipe",
            zone=zone or host.name,
            inside_allowed=True,  # its inner end is cut square to the axis and reaches into the vessel
            section=Section(
                name=pipe.designation,
                designation=pipe.designation,
                material=pipe.material,
                mass_per_m_kg=pipe.mass_per_m_kg,
            ),
            mark_prefix="N",
            description="Nozzle pipe",
            origin=inner,
            direction=_neg(axis),
            length_mm=pipe.length_mm,
            outer_diameter_mm=pipe.outer_diameter_mm,
            wall_thickness_mm=pipe.wall_thickness_mm,
        )
    )
    placed.plates.append(
        Plate(
            name=f"{name}-flange",
            role="flange",
            zone=zone or host.name,
            outline=disc(pipe_end, flange.diameter_mm / 2),
            extrude=_scale(axis, -flange.thickness_mm),
            thickness_mm=flange.thickness_mm,
            material=flange.material,
            density_kg_m3=item.density_kg_m3,
            description="Nozzle flange",
            bom_size_mm=(flange.diameter_mm, flange.diameter_mm, flange.thickness_mm),
        )
    )
    head = _add(pipe_end, _scale(axis, -flange.thickness_mm))
    placed.bought_in.append(
        BoughtIn(
            name=name,
            role="instrument",
            zone=zone or host.name,
            item=item.id,
            revision=item.revision,
            designation=inst.designation,
            description=inst.description,
            mass_kg=inst.mass_kg,
            outline=disc(head, inst.diameter_mm / 2),
            extrude=_scale(axis, -inst.length_mm),
        )
    )
    if inst.rod_length_mm is not None and inst.rod_diameter_mm is not None:
        if inst.rod_material is None:
            raise ValueError(f"{name}: instrument rod needs rod_material")
        placed.tubes.append(
            Tube(
                name=f"{name}-instrument-rod",
                role="instrument rod",
                zone=zone or host.name,
                inside_allowed=True,
                section=Section(
                    name=f"{inst.designation}-rod",
                    designation=f"ROD D{inst.rod_diameter_mm:g}",
                    material=inst.rod_material,
                    mass_per_m_kg=math.pi * (inst.rod_diameter_mm / 1000) ** 2 / 4 * 7850,
                ),
                mark_prefix="R",
                description="Instrument sensing rod",
                # From the instrument on the flange through the pipe, rod_length_mm into the vessel (ADR-0033).
                origin=head,
                direction=axis,
                length_mm=pipe.length_mm + flange.thickness_mm + inst.rod_length_mm,
                outer_diameter_mm=inst.rod_diameter_mm,
                wall_thickness_mm=inst.rod_diameter_mm,
                solid=True,
            )
        )
    if inst.withdrawal_mm > 0:
        beyond = _add(head, _scale(axis, -inst.length_mm))
        placed.regions.append(
            Region(
                id=f"{name}-withdrawal",
                purpose="keep_out",
                sections=[
                    disc(beyond, inst.diameter_mm / 2),
                    disc(_add(beyond, _scale(axis, -inst.withdrawal_mm)), inst.diameter_mm / 2),
                ],
            )
        )
    placed.joints += [
        ("pipe", f"{name}-pipe", (host.name,), "weld"),
        ("flange", f"{name}-flange", (f"{name}-pipe",), "weld"),
        ("instrument", name, (f"{name}-flange",), "bolt"),
    ]
    if inst.rod_length_mm is not None and inst.rod_diameter_mm is not None:
        rod = f"{name}-instrument-rod"
        placed.joints.append(("rod", rod, (name,), "weld"))  # part of the instrument
        # It passes through the flange, the pipe and the wall's hole, joined to none of them.
        placed.joints += [("rod-passage", rod, (p,), "contact") for p in (f"{name}-flange", f"{name}-pipe", host.name)]
    if item.shield is not None:
        legs = _shield(name, item, host, frame, inner, axis, zone)
        placed.plates += legs
        placed.joints += [("shield", leg.name, (host.name,), "weld") for leg in legs]
        placed.joints += [("shield-ridge", a.name, (b.name,), "weld") for a, b in itertools.pairwise(legs)]
    # Zone on the outer face: the flange and the hole, projected along the face normal.
    hole = placed.cuts[0].outline or []
    corners = [_project(p, outer, n) for p in [*disc(pipe_end, flange.diameter_mm / 2), *hole]]
    placed.zone = Zone(host.name, name, tuple(corners))
    return placed


def _shield(
    name: str, item: NozzleItem, host: Plate, frame: FaceFrame, inner: Vec3, axis: Vec3, zone: str | None
) -> list[Plate]:
    """Two legs from a ridge above the axis, sloping down to both sides; each leg's outline is clipped so that
    both of its faces stay on the vessel's side of the host's inner face."""
    s = item.shield
    assert s is not None
    side = _unit(_cross(axis, (0.0, 0.0, 1.0)))  # horizontal, square to the axis
    up = _cross(side, axis)  # square to the axis, upwards
    if up[2] < 0:
        up = _neg(up)
    half = math.radians(s.opening_angle_deg / 2)
    n = frame.n
    plane = _dot(n, frame.origin)  # inner face: points p with dot(n, p) <= plane are inside the vessel
    ridge0 = _add(inner, _scale(up, s.ridge_above_axis_mm))
    # Start the legs behind the wall, so the clip leaves them touching the inner face.
    behind = s.ridge_above_axis_mm + s.leg_width_mm + 2 * s.thickness_mm
    ridge0 = _add(ridge0, _scale(axis, -behind))
    length = s.length_mm + behind
    legs = []
    for k, sign in enumerate((1.0, -1.0), start=1):
        down = _add(_scale(up, -math.cos(half)), _scale(side, sign * math.sin(half)))
        outline = [
            ridge0,
            _add(ridge0, _scale(axis, length)),
            _add(_add(ridge0, _scale(axis, length)), _scale(down, s.leg_width_mm)),
            _add(ridge0, _scale(down, s.leg_width_mm)),
        ]
        normal = _unit(_cross(axis, down))
        if _dot(normal, up) < 0:  # thickness to the outside of the V, so the legs do not overlap at the ridge
            normal = _neg(normal)
        extrude = _scale(normal, s.thickness_mm)
        limit = plane - max(0.0, _dot(extrude, n))
        clipped = _clip(outline, n, limit)
        if len(clipped) < 3:
            raise ValueError(f"{name}: the shield lies entirely in the wall")
        legs.append(
            Plate(
                name=f"{name}-shield-{k}",
                role="shield plate",
                zone=zone or host.name,
                inside_allowed=True,
                outline=clipped,
                extrude=extrude,
                thickness_mm=s.thickness_mm,
                material=s.material,
                density_kg_m3=item.density_kg_m3,
                description="Protective cover plate",
                bom_size_mm=(round(s.length_mm, 1), s.leg_width_mm, s.thickness_mm),
            )
        )
    return legs


def _inside_plate(
    name: str, ref: str, host: Plate, frame: FaceFrame, u: float, v: float, half_u: float, half_v: float
) -> None:
    outline = frame.flat(host.outline)
    for du in (-half_u, half_u):
        for dv in (-half_v, half_v):
            if not _inside(outline, (u + du, v + dv)):
                raise ValueError(
                    f"{name}: {ref} at (u {u:.0f}, v {v:.0f}) mm does not fit on {host.name}: its corner "
                    f"(u {u + du:.0f}, v {v + dv:.0f}) mm is outside the plate"
                )


def _clip(polygon: list[Vec3], n: Vec3, limit: float) -> list[Vec3]:
    """Part of a planar polygon with dot(n, p) <= limit."""
    out: list[Vec3] = []
    for i, p in enumerate(polygon):
        q = polygon[(i + 1) % len(polygon)]
        fp, fq = _dot(n, p) - limit, _dot(n, q) - limit
        if fp <= 1e-9:
            out.append(p)
        if (fp < -1e-9 < fq) or (fq < -1e-9 < fp):
            r = fp / (fp - fq)
            out.append(_add(p, _scale(_sub(q, p), r)))
    return out


def _project(p: Vec3, on: Vec3, n: Vec3) -> Vec3:
    return _sub(p, _scale(n, _dot(_sub(p, on), n)))


def _inside(polygon: list[Point2], p: Point2) -> bool:
    """Point in polygon (even-odd), points on the boundary count as inside."""
    x, y = p
    inside = False
    for (x1, y1), (x2, y2) in zip(polygon, [*polygon[1:], polygon[0]], strict=True):
        if _on_segment((x1, y1), (x2, y2), p):
            return True
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def _on_segment(a: Point2, b: Point2, p: Point2) -> bool:
    cross = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    if abs(cross) > EDGE_TOL_MM * max(length, 1.0):
        return False
    return min(a[0], b[0]) - EDGE_TOL_MM <= p[0] <= max(a[0], b[0]) + EDGE_TOL_MM and (
        min(a[1], b[1]) - EDGE_TOL_MM <= p[1] <= max(a[1], b[1]) + EDGE_TOL_MM
    )


def _add(a: Vec3, b: Vec3) -> Vec3:
    return a[0] + b[0], a[1] + b[1], a[2] + b[2]


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _scale(a: Vec3, k: float) -> Vec3:
    return a[0] * k, a[1] * k, a[2] * k


def _neg(a: Vec3) -> Vec3:
    return -a[0], -a[1], -a[2]


def _unit(a: Vec3) -> Vec3:
    n = math.sqrt(_dot(a, a))
    return a[0] / n, a[1] / n, a[2] / n
