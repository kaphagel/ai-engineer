"""General structural capabilities on plate shells (ADR-0007 step 2; v4 §9.1).

Each capability places members or plates relative to the plates of a shell built earlier (its *host*):

- ``edge_members``: a rolled profile along the top edge of selected plates (beams at panel joints or on the top
  edge), with end extensions and optional splits.
- ``face_pattern``: profiles standing on the outer face of plates, square to the top edge (stiffeners), at given
  offsets or distributed by a spacing rule between the plate ends and fixed lines; members can stop below the
  zones of another element.
- ``level_members``: horizontal profiles on the outer face of every plate a level crosses (stiffener rings).
- ``corner_members``: profiles along the edges where two walls meet (hips, corner posts), on the bisector.
- ``column_stubs``: a vertical profile with a cap plate and a base plate at grid points around the shell; the
  host plate of a point is the top plate facing it.
- ``wall_brackets``: plates between each column stub and its host plate, described as boxes in a local frame
  (along the wall, out of the wall, up) by a small layout vocabulary, trimmed by the outer wall face.
- ``spans``: members across the shell between opposite walls at a level (struts, trusses), with end plates and
  web plates.

The capabilities know plates, edges, faces, levels and sections, but no equipment. Everything that makes a
hopper a hopper (which profile, which extension, which spacing, which bracket arrangement) is in the arguments.
"""

import itertools
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from typing import Any

from iaiep.cad.placement import Zone as ComponentZone
from iaiep.cad.plan import Plate, Profile, Section, Tube, Vec3, letters
from iaiep.cad.shell import Shell, ShellPanel
from iaiep.ekm.model import Section as CatalogueSection
from iaiep.rules.expressions import evaluate

TOL = 1e-6
UP: Vec3 = (0.0, 0.0, 1.0)
SYMMETRY_TOL_MM = 0.5


@dataclass(frozen=True)
class Point:
    tag: str
    x: float
    y: float
    host: ShellPanel
    z_stub: float = 0.0  # bottom of the column stub standing there (top of its base plate)


@dataclass(frozen=True)
class Zone:
    """Space an element occupies on a host plate: an interval along a horizontal axis, below which other members
    stop (for example a bracket on a wall)."""

    host: str
    axis: Vec3
    a0: float
    a1: float
    z_bottom: float


@dataclass
class Context:
    """What capabilities share: the catalogue, the shells and what earlier elements placed."""

    catalogue: Mapping[str, CatalogueSection]
    shells: dict[str, Shell] = field(default_factory=dict)
    member_hosts: dict[str, set[str]] = field(default_factory=dict)  # element -> plates carrying its members
    points: dict[str, list[Point]] = field(default_factory=dict)  # element -> column points
    stub_sections: dict[str, str] = field(default_factory=dict)  # element -> section name of its stubs
    zones: dict[str, list[Zone]] = field(default_factory=dict)
    component_zones: dict[str, list[ComponentZone]] = field(default_factory=dict)  # host plate -> placed items
    profiles: list[Profile | Tube] = field(default_factory=list)
    fittings: list[Plate] = field(default_factory=list)
    # Joints the capability made between parts it built (ADR-0034): (label, part, partners (one of them), kind).
    joints: list[tuple[str, str, tuple[str, ...], str]] = field(default_factory=list)

    def section(self, name: str) -> CatalogueSection:
        if name not in self.catalogue:
            raise ValueError(f"section {name!r} is not in the record's [sections]")
        return self.catalogue[name]

    def shell(self, element: str) -> Shell:
        if element not in self.shells:
            raise ValueError(f"host {element!r} is not a shell built by an earlier element")
        return self.shells[element]

    def stub_section(self, element: str) -> CatalogueSection:
        if element not in self.stub_sections:
            raise ValueError(f"columns {element!r}: no column stubs built by an earlier element of that name")
        return self.section(self.stub_sections[element])


# --- edge members ----------------------------------------------------------------------------------


def edge_members(eid: str, args: Mapping[str, Any], ctx: Context) -> None:
    """Arguments: host; at ("joints": on top of every plate that has a plate of the same wall above it, top of
    the member under that plate; "top": on the top edge of the highest plate of each wall); profiles,
    extensions (joints: list per division, bottom first; top: one value) and optionally splits (positions along
    the member from its middle), each by plate kind; role, mark_prefix, description, name (format with {wall},
    {tier}, {suffix}), zone_label (format with {kind}, {tier}); orientation of the section (default "web_up";
    "leg_up" for an angle frame on a sloping edge: a leg in the edge plane outwards and a leg standing up at the
    inner edge, clear of the plate below, ADR-0023); for "top" optionally underside_level_mm: the member's web
    underside at that level instead of on the plate's top edge (a gap above the plate, ADR-0036)."""
    shell = ctx.shell(args["host"])
    t = shell.thickness
    hosts = ctx.member_hosts.setdefault(eid, set())
    profiles, extensions = args["profiles"], args["extensions"]
    splits = args.get("splits", {})
    if args["at"] == "joints":
        for lower in shell.panels:
            name = profiles.get(lower.kind)
            if name is None or lower.tier == shell.tiers or not _reaches(lower, shell.bounds[lower.tier]):
                continue
            upper = _lowest_of(shell, lower.wall, lower.tier + 1)
            ext_list = extensions[lower.kind]
            if len(ext_list) < lower.tier:
                raise ValueError(f"{eid}: no {lower.kind} extension given for division {lower.tier}")
            ext = float(ext_list[lower.tier - 1])
            top, along = _top_edge(lower)
            outward, horizontal = _outward(lower)
            z_low = min(p[2] for p in upper.points)
            web_top = min(z_low, z_low + t * upper.normal[2])
            start = _add(top[0], _scale(along, -ext))
            origin = _add(_add(start, _scale(outward, t / horizontal)), (0.0, 0.0, web_top - start[2]))
            length = _distance(top[0], top[1]) + 2 * ext
            _add_member(ctx, args, lower, name, origin, along, outward, length, "")
            hosts.add(lower.name)
    elif args["at"] == "top":
        highest: dict[str, ShellPanel] = {}
        for p in shell.panels:
            if p.tier == shell.tiers and (p.wall not in highest or _top_z(p) > _top_z(highest[p.wall])):
                highest[p.wall] = p
        for panel in highest.values():
            name = profiles[panel.kind]
            section = ctx.section(name)
            ext = float(extensions[panel.kind])
            cuts = sorted(float(x) for x in splits.get(panel.kind, []))
            edge, along = _top_edge(panel)
            half = _distance(edge[0], edge[1]) / 2 + ext
            if half <= 0 or any(abs(x) >= half for x in cuts):
                raise ValueError(f"{panel.name}: member splits {cuts} outside the member")
            outward, horizontal = _outward(panel)
            corner = _add(_scale(_add(edge[0], edge[1]), 0.5), _scale(outward, t / horizontal))
            bounds = [-half, *cuts, half]
            # On the plate's top edge, or with the web's underside at a given level (a gap above the plate).
            lift = section.web_thickness_mm
            if "underside_level_mm" in args:
                lift = float(args["underside_level_mm"]) - corner[2] + section.web_thickness_mm
                if lift < section.web_thickness_mm - TOL:
                    raise ValueError(f"{eid}: underside_level_mm is below the top edge of {panel.name}")
            for k, (a, b) in enumerate(itertools.pairwise(bounds), start=1):
                suffix = "" if len(bounds) == 2 else f"-{k}"
                origin = _add(_add(corner, _scale(along, a)), (0.0, 0.0, lift))
                _add_member(ctx, args, panel, name, origin, along, outward, b - a, suffix)
            hosts.add(panel.name)
    else:
        raise ValueError(f"{eid}: 'at' must be 'joints' or 'top'")


def _add_member(
    ctx: Context,
    args: Mapping[str, Any],
    panel: ShellPanel,
    section_name: str,
    origin: Vec3,
    along: Vec3,
    outward: Vec3,
    length: float,
    suffix: str,
) -> None:
    section = ctx.section(section_name)
    ctx.profiles.append(
        Profile(
            name=str(args["name"]).format(wall=panel.wall, tier=panel.tier, suffix=suffix),
            role=str(args["role"]),
            zone=panel.name,
            section=bom_section(section_name, section),
            mark_prefix=str(args["mark_prefix"]),
            description=str(args["description"]),
            zone_label=_zone_label(args, panel),
            outline=section_outline(section, str(args.get("orientation", "web_up"))),
            origin=origin,
            x_axis=outward,
            y_axis=UP,
            direction=along,
            length_mm=length,
        )
    )


# --- joint strips ------------------------------------------------------------------------------------


def joint_strips(eid: str, args: Mapping[str, Any], ctx: Context) -> None:
    """A flat strip over every joint between two plates of one wall (ADR-0033): on their outer face, from ``lap_mm``
    below the lower plate's top edge to ``lap_mm`` above the upper plate's bottom edge, so it bridges the joint gap
    and touches both. The two plates must lie in one plane. Arguments: host; thickness_mm; lap_mm; role; description;
    material; density_kg_m3; name (format with {wall} and {tier}, the lower plate's)."""
    shell = ctx.shell(args["host"])
    t, strip, lap = shell.thickness, float(args["thickness_mm"]), float(args["lap_mm"])
    for lower in shell.panels:
        if lower.tier == shell.tiers or not _reaches(lower, shell.bounds[lower.tier]):
            continue
        upper = _lowest_of(shell, lower.wall, lower.tier + 1)
        n = lower.normal
        offset = max(abs(_dot(_sub(q, lower.points[0]), n)) for q in upper.points)
        if abs(_dot(n, upper.normal) - 1) > 1e-6 or offset > TOL:
            raise ValueError(f"{eid}: {lower.name} and {upper.name} are not in one plane: no strip over their joint")
        top, along = _top_edge(lower)
        bottom = sorted(upper.points, key=lambda p: p[2])[:2]
        if _dot(_sub(bottom[1], bottom[0]), along) < 0:
            bottom = bottom[::-1]
        up = _unit(_cross(n, along))
        if _dot(up, UP) < 0:
            up = _neg(up)
        face = _scale(n, t)
        outline = [
            _add(_add(top[0], face), _scale(up, -lap)),
            _add(_add(top[1], face), _scale(up, -lap)),
            _add(_add(bottom[1], face), _scale(up, lap)),
            _add(_add(bottom[0], face), _scale(up, lap)),
        ]
        width = _dot(_sub(outline[3], outline[0]), up)
        ctx.fittings.append(
            Plate(
                name=str(args["name"]).format(wall=lower.wall, tier=lower.tier),
                role=str(args["role"]),
                zone=lower.name,
                outline=outline,
                extrude=_scale(n, strip),
                thickness_mm=strip,
                material=str(args["material"]),
                density_kg_m3=float(args["density_kg_m3"]),
                description=str(args["description"]),
                bom_size_mm=(round(max(_distance(*top), _distance(*bottom)), 1), round(width, 1), strip),
            )
        )


# --- face pattern ------------------------------------------------------------------------------------


def face_pattern(eid: str, args: Mapping[str, Any], ctx: Context) -> None:
    """Arguments: host; layouts, each for one plate kind and either one tier (``tier``) or the bottom, middle or
    top tiers (``position``), a layout for a given tier winning over one for its position, optionally only on the
    plates whose names match one of ``plates`` (patterns with * and ?). A layout has either
    ``offsets`` (from the middle of the top edge) and ``profiles``, or ``spacing`` (max_mm, optional fixed
    lines and fixed_profile, and profile: as few equal bays as possible between the plate ends and the fixed
    lines, using the narrowest plate of the kind in the tier); bottom_clearance_mm (at the bottom of a tier),
    top_extension_mm (beyond the top edge where a member of ``extend_over`` is on it), optional stops_mm (per
    member) or stop_below (element and clearance_mm: members under one of its zones end that far below it);
    clip_to_plate (a member beside a narrower top edge ends where it leaves the plate through a side edge);
    interrupt_margin_mm and min_length_mm: members are interrupted where they cross a component placed on the
    plate (with this margin), pieces shorter than min_length_mm are left out; role, mark_prefix, description,
    name (format with {plate}, {k}; interrupted members get -1, -2), zone_label."""
    shell = ctx.shell(args["host"])
    t = shell.thickness
    over = set().union(*(ctx.member_hosts.get(e, set()) for e in args.get("extend_over", [])))
    explicit = [lay for lay in args["layouts"] if "tier" in lay]
    by_position = [lay for lay in args["layouts"] if "position" in lay]
    for keys, what in (
        ([(lay["kind"], int(lay["tier"])) for lay in explicit], "tier"),
        ([(lay["kind"], lay["position"]) for lay in by_position], "position"),
    ):
        twice = sorted({k for k in keys if keys.count(k) > 1})
        if twice:
            raise ValueError(f"{eid}: two layouts for the same plate kind and {what}: {twice}")
    given = {(lay["kind"], int(lay["tier"])) for lay in explicit}
    resolved = [(lay, int(lay["tier"])) for lay in explicit]
    for tier in range(1, shell.tiers + 1):
        position = "bottom" if tier == 1 else "top" if tier == shell.tiers else "middle"
        resolved += [
            (lay, tier) for lay in by_position if lay["position"] == position and (lay["kind"], tier) not in given
        ]

    present = {p.kind for p in shell.panels}  # a kind with no walls at all is an open side: its layouts do not apply
    for layout, tier in resolved:
        if layout["kind"] not in present:
            continue
        pieces = [p for p in shell.panels if p.kind == layout["kind"] and p.tier == tier]
        if not pieces:
            raise ValueError(f"{eid}: no {layout['kind']} plate in tier {tier}")
        if "plates" in layout:  # only the plates whose names match one of these patterns
            pieces = [p for p in pieces if any(fnmatchcase(p.name, str(pat)) for pat in layout["plates"])]
            if not pieces:
                continue
        offsets, profiles = _offsets(layout, pieces)
        if not offsets:
            continue
        stops = [float(s) for s in layout.get("stops_mm", [0.0] * len(offsets))]
        if len(stops) != len(offsets) or len(profiles) != len(offsets):
            raise ValueError(f"{eid}: one profile and one stop per member needed ({layout['kind']} tier {tier})")
        joint = shell.bounds[tier - 1]
        for panel in pieces:
            along, across = _face_axes(panel)
            top = sorted(panel.points, key=lambda p: p[2])[-2:]
            mid_top = _scale(_add(top[0], top[1]), 0.5)
            half_top = _distance(top[0], top[1]) / 2
            outline = [(_dot(_sub(p, mid_top), across), _dot(_sub(p, mid_top), along)) for p in panel.points]
            for k, (offset, profile) in enumerate(zip(offsets, profiles, strict=True), start=1):
                # With clip_to_plate, a member beside a narrower top edge ends where it leaves the plate through its
                # side edge (a tapering wall, ADR-0023); otherwise it must reach the top edge.
                clipped = abs(offset) > half_top - TOL
                if clipped and not layout.get("clip_to_plate", False):
                    raise ValueError(f"{panel.name}: member {k} at {offset:+.0f} mm is outside the plate")
                if abs(offset) > max(abs(u) for u, _ in outline) - TOL:
                    raise ValueError(f"{panel.name}: member {k} at {offset:+.0f} mm is outside the plate")
                bottom = _lowest(outline, offset)
                if min(p[2] for p in panel.points) - joint < shell.joint_gap + TOL:
                    bottom = max(bottom, min(v for _, v in outline) + float(layout["bottom_clearance_mm"]))
                if clipped:
                    top_end = _highest(outline, offset) - stops[k - 1]
                else:
                    top_end = (float(layout["top_extension_mm"]) if panel.name in over else 0.0) - stops[k - 1]
                stop_below = layout.get("stop_below")
                if stop_below:
                    foot = _add(mid_top, _scale(across, offset))
                    for zone in ctx.zones.get(stop_below["element"], []):
                        a = _dot(foot, zone.axis)
                        if zone.host == panel.name and zone.a0 - TOL <= a <= zone.a1 + TOL:
                            z_stop = zone.z_bottom - float(stop_below["clearance_mm"])
                            rise = math.sqrt(max(0.0, 1 - panel.normal[2] ** 2))
                            top_end = min(top_end, -(_top_z(panel) - z_stop) / rise)
                if bottom >= top_end:
                    raise ValueError(f"{panel.name}: member {k} has no length")
                heel = _add(mid_top, _add(_scale(across, offset), _scale(panel.normal, t)))
                section = ctx.section(profile)
                # Across the member: the leg on the plate runs from the heel to the side `across` points to.
                band = (offset - section.web_thickness_mm / 2, offset + section.width_mm - section.web_thickness_mm / 2)
                segments = _interrupt(
                    (bottom, top_end),
                    band,
                    [
                        [(_dot(_sub(p, mid_top), across), _dot(_sub(p, mid_top), along)) for p in z.corners]
                        for z in ctx.component_zones.get(panel.name, [])
                    ],
                    float(args.get("interrupt_margin_mm", 0.0)),
                    float(args.get("min_length_mm", 0.0)),
                )
                for j, (lo, hi) in enumerate(segments, start=1):
                    name = str(args["name"]).format(plate=panel.name, k=k)
                    ctx.profiles.append(
                        Profile(
                            name=name if len(segments) == 1 else f"{name}-{j}",
                            role=str(args["role"]),
                            zone=panel.name,
                            section=bom_section(profile, section),
                            mark_prefix=str(args["mark_prefix"]),
                            description=str(args["description"]),
                            zone_label=_zone_label(args, panel),
                            outline=section_outline(section, "leg_on_plate"),
                            origin=_add(heel, _scale(along, lo)),
                            x_axis=across,
                            y_axis=panel.normal,
                            direction=along,
                            length_mm=hi - lo,
                        )
                    )


def level_members(eid: str, args: Mapping[str, Any], ctx: Context) -> None:
    """Arguments: host; levels (heights in the shell's frame); profiles by plate kind (plates of a kind without a
    profile get none); optional bend_profiles by plate kind (for a level on a plate's top edge, a bend or a joint: a
    heavier section there); optional end_clearance_mm (at each end, along the member) and min_length_mm (shorter members
    or pieces are left out); interrupt_margin_mm: members are interrupted where they cross a component placed on the
    plate (with this margin); role, mark_prefix, description, name (format with {plate} and {k}, the level's number
    from the bottom; interrupted members get -1, -2), zone_label. Each member runs along the line where the level
    crosses a plate, on its outer face, with a leg on the plate hanging down from that line. A level at a bend
    between two plates is on the lower plate; plates that do not reach a level (or lie in it) get no member there."""
    shell = ctx.shell(args["host"])
    t = shell.thickness
    profiles, at_bends = args["profiles"], args.get("bend_profiles", {})
    clearance = float(args.get("end_clearance_mm", 0.0))
    min_length = float(args.get("min_length_mm", 0.0))
    margin = float(args.get("interrupt_margin_mm", 0.0))
    for k, z in enumerate(sorted(float(level) for level in args["levels"]), start=1):
        for panel in shell.panels:
            zs = [p[2] for p in panel.points]
            if not min(zs) + TOL < z <= max(zs) + TOL:
                continue
            profile = profiles.get(panel.kind)
            if abs(z - max(zs)) <= TOL:
                profile = at_bends.get(panel.kind, profile)
            if profile is None:
                continue
            chord = _chord(panel, z)
            if chord is None:
                continue
            a, b = chord
            along = _unit(_sub(b, a))
            length = _distance(a, b) - 2 * clearance
            if length < max(min_length, TOL):
                continue
            down = _unit(_cross(panel.normal, along))
            if down[2] > 0:
                down = _neg(down)
            section = ctx.section(profile)
            start = _add(_add(a, _scale(along, clearance)), _scale(panel.normal, t))
            # Across the member: the leg on the plate runs down the plate from the heel.
            band = (-section.web_thickness_mm / 2, section.width_mm - section.web_thickness_mm / 2)
            zones = [
                [(_dot(_sub(p, start), down), _dot(_sub(p, start), along)) for p in zone.corners]
                for zone in ctx.component_zones.get(panel.name, [])
            ]
            segments = _interrupt((0.0, length), band, zones, margin, min_length)
            name = str(args["name"]).format(plate=panel.name, k=k)
            for j, (lo, hi) in enumerate(segments, start=1):
                ctx.profiles.append(
                    Profile(
                        name=name if len(segments) == 1 else f"{name}-{j}",
                        role=str(args["role"]),
                        zone=panel.name,
                        section=bom_section(profile, section),
                        mark_prefix=str(args["mark_prefix"]),
                        description=str(args["description"]),
                        zone_label=_zone_label(args, panel),
                        outline=section_outline(section, "leg_on_plate"),
                        origin=_add(start, _scale(along, lo)),
                        x_axis=down,
                        y_axis=panel.normal,
                        direction=along,
                        length_mm=hi - lo,
                    )
                )


def _chord(panel: ShellPanel, z: float) -> tuple[Vec3, Vec3] | None:
    """The two ends of the horizontal line at height z across the plate's (convex) inner face, or None."""
    found: list[Vec3] = []
    pts = list(panel.points)
    for p, q in zip(pts, [*pts[1:], pts[0]], strict=True):
        lo, hi = min(p[2], q[2]), max(p[2], q[2])
        if hi - lo <= TOL or not lo - TOL <= z <= hi + TOL:
            continue
        r = (z - p[2]) / (q[2] - p[2])
        point = (p[0] + r * (q[0] - p[0]), p[1] + r * (q[1] - p[1]), z)
        if all(_distance(point, f) > 1e-6 for f in found):
            found.append(point)
    if len(found) < 2:
        return None
    a, b = max(itertools.combinations(found, 2), key=lambda pair: _distance(*pair))
    return a, b


def corner_members(eid: str, args: Mapping[str, Any], ctx: Context) -> None:
    """Arguments: host; corners (pairs of plate kinds, [kind, kind]: every edge two plates of these kinds share gets a
    member, for example the hips of a pyramid or the corner between a straight side and a flare); section; optional
    end_clearance_mm (at each end); role, mark_prefix, description, name (format with {a} and {b}, the two plates),
    zone_label (format with {kind} and {tier} of the first plate). The member runs along the edge at the corner of the
    two plates' outer faces and stands on the bisector of their normals (the leg of an angle across it)."""
    shell = ctx.shell(args["host"])
    t = shell.thickness
    pairs = {frozenset((str(a), str(b))) for a, b in args["corners"]}
    section_name = str(args["section"])
    section = ctx.section(section_name)
    clearance = float(args.get("end_clearance_mm", 0.0))
    for p, q in itertools.combinations(shell.panels, 2):
        if p.wall == q.wall or frozenset((p.kind, q.kind)) not in pairs:
            continue
        n1, n2 = p.normal, q.normal
        cos = _dot(n1, n2)
        if cos > 1 - 1e-9:
            continue
        edge = _common_edge(p, q)
        if edge is None:
            continue
        a, b = edge
        along = _unit(_sub(b, a))
        outer = _scale(_add(n1, n2), t / (1 + cos))  # where the outer faces meet
        out = _unit(_add(n1, n2))
        across = _cross(out, along)
        base = [x for x, y in section_outline(section, "leg_on_plate") if abs(y) < TOL]
        # At a reflex corner the faces rise beside the bisector: lift the member until its base clears both.
        lift = max(
            [0.0]
            + [
                -x * _dot(n, across) / _dot(n, out)
                for n in (n1, n2)
                for x in (min(base), max(base))
                if _dot(n, out) > TOL
            ]
        )
        length = _distance(a, b) - 2 * clearance
        if length <= TOL:
            raise ValueError(f"{eid}: the corner of {p.name} and {q.name} is too short for its end clearances")
        ctx.profiles.append(
            Profile(
                name=str(args["name"]).format(a=p.name, b=q.name),
                role=str(args["role"]),
                zone=p.name,
                section=bom_section(section_name, section),
                mark_prefix=str(args["mark_prefix"]),
                description=str(args["description"]),
                zone_label=_zone_label(args, p),
                outline=section_outline(section, "leg_on_plate"),
                origin=_add(_add(_add(a, outer), _scale(out, lift)), _scale(along, clearance)),
                x_axis=across,
                y_axis=out,
                direction=along,
                length_mm=length,
            )
        )


def _common_edge(p: ShellPanel, q: ShellPanel) -> tuple[Vec3, Vec3] | None:
    """The stretch of the line where the two plates' planes meet that lies on both plates' outlines (the plates of a
    tier may start at slightly different heights, so their corners need not coincide); None if they do not meet."""

    def on_other(points: Sequence[Vec3], other: ShellPanel) -> list[Vec3]:
        return [v for v in points if abs(_dot(other.normal, _sub(v, other.points[0]))) < 1e-3]

    mine, theirs = on_other(p.points, q), on_other(q.points, p)
    if len(mine) < 2 or len(theirs) < 2:
        return None
    direction = _unit(_sub(mine[-1], mine[0]))
    if _dot(direction, UP) < 0 or (abs(direction[2]) < TOL and direction < (0.0, 0.0, 0.0)):
        direction = _neg(direction)
    origin = mine[0]

    def span(points: list[Vec3]) -> tuple[float, float]:
        s = [_dot(_sub(v, origin), direction) for v in points]
        return min(s), max(s)

    (a0, a1), (b0, b1) = span(mine), span(theirs)
    lo, hi = max(a0, b0), min(a1, b1)
    if hi - lo <= TOL:
        return None
    return _add(origin, _scale(direction, lo)), _add(origin, _scale(direction, hi))


def _interrupt(
    span: tuple[float, float],
    band: tuple[float, float],
    zones: list[list[tuple[float, float]]],
    margin: float,
    min_length: float,
) -> list[tuple[float, float]]:
    """The pieces of a member along ``span`` (positions up the plate) that remain when it is interrupted at
    every zone (outline in (across, up) coordinates) its ``band`` across the plate crosses, with ``margin``
    around each zone. Pieces shorter than ``min_length`` are dropped."""
    pieces = [span]
    for zone in zones:
        a0, a1 = min(p[0] for p in zone) - margin, max(p[0] for p in zone) + margin
        if band[1] <= a0 or band[0] >= a1:
            continue
        b0, b1 = min(p[1] for p in zone) - margin, max(p[1] for p in zone) + margin
        cut = []
        for lo, hi in pieces:
            if hi <= b0 or lo >= b1:
                cut.append((lo, hi))
                continue
            cut += [piece for piece in ((lo, b0), (b1, hi)) if piece[1] - piece[0] > max(min_length, TOL)]
        pieces = cut
    return pieces


def distribute(half_length: float, fixed: Sequence[float], max_spacing: float) -> list[tuple[float, bool]]:
    """Positions from the middle of a length 2 x half_length, and whether each is on a fixed line: every stretch
    between the ends and the fixed lines is divided into the fewest equal bays not longer than max_spacing; a
    member stands at every bay end except the two ends."""
    inside = sorted(c for c in fixed if abs(c) < half_length - SYMMETRY_TOL_MM)
    bounds = [-half_length, *inside, half_length]
    result = [(c, True) for c in inside]
    for a, b in itertools.pairwise(bounds):
        bays = max(1, math.ceil((b - a) / max_spacing - 1e-9))
        result += [(a + (b - a) * k / bays, False) for k in range(1, bays)]
    return sorted(result)


def _offsets(layout: Mapping[str, Any], pieces: list[ShellPanel]) -> tuple[list[float], list[str]]:
    if "offsets" in layout:
        return [float(x) for x in layout["offsets"]], [str(p) for p in layout["profiles"]]
    if "bays" in layout:  # centre distances, symmetric about the middle (as part drawings dimension them)
        ends = [0.0, *itertools.accumulate(float(b) for b in layout["bays"])]
        return [e - ends[-1] / 2 for e in ends], [str(p) for p in layout["profiles"]]
    spacing = layout["spacing"]
    half = min(_face_width(p) for p in pieces) / 2
    positions = distribute(half, [float(c) for c in spacing.get("fixed", [])], float(spacing["max_mm"]))
    xs = [x for x, _ in positions]
    if any(abs(a + b) > SYMMETRY_TOL_MM for a, b in zip(xs, reversed(xs), strict=True)):
        raise ValueError(f"{layout['kind']} plates: the fixed lines must be symmetric about the middle")
    fixed_profile = spacing.get("fixed_profile") or spacing["profile"]
    return xs, [fixed_profile if on else spacing["profile"] for _, on in positions]


# --- column stubs --------------------------------------------------------------------------------------


def column_stubs(eid: str, args: Mapping[str, Any], ctx: Context) -> None:
    """Arguments: host; grid_x, grid_y (column lines); profile, length_mm, top_level_mm (top of the cap plate);
    cap_plate_mm and cap_offset_mm (moved outwards along the host's normal) by host kind; base_plate_mm;
    material; density_kg_m3; names (formats with {tag}); stub role/prefix/description; zone_label.
    ``tag`` names the grid position, not its coordinates, so that names and part UUIDs survive a resize: a letter per
    grid_y line and a number per grid_x line, both counted in ascending position (``A1`` is the lowest x and y).
    The host of a point is the top-tier plate it stands beside: outside the plate's top edge and within its length
    (the nearest such plate). A point beside no top edge (a corner column) takes the plate whose outward direction
    points most towards it."""
    shell = ctx.shell(args["host"])
    tops: dict[str, ShellPanel] = {}
    for p in shell.panels:
        if p.tier == shell.tiers and (p.wall not in tops or _top_z(p) > _top_z(tops[p.wall])):
            tops[p.wall] = p
    centre = _centroid2(shell.section_at(shell.levels[-1]))
    section_name = str(args["profile"])
    section = ctx.section(section_name)
    length, top_level = float(args["length_mm"]), float(args["top_level_mm"])
    points = ctx.points.setdefault(eid, [])
    ctx.stub_sections[eid] = section_name
    xs, ys = [float(v) for v in args["grid_x"]], [float(v) for v in args["grid_y"]]
    numbers = _grid_labels(xs, eid, "grid_x")
    rows = {y: letters(len(ys))[int(n) - 1] for y, n in _grid_labels(ys, eid, "grid_y").items()}
    for x in xs:
        for y in ys:
            host = _host_beside(list(tops.values()), x, y) or max(
                tops.values(), key=lambda p: _facing(p, x - centre[0], y - centre[1])
            )
            tag = f"{rows[y]}{numbers[x]}"
            cap = [float(v) for v in args["cap_plate_mm"][host.kind]]
            shift = _scale(_outward(host)[0], float(args.get("cap_offset_mm", {}).get(host.kind, 0.0)))
            stub_top = top_level - cap[2]
            stub_bottom = stub_top - length
            points.append(Point(tag, x, y, host, stub_bottom))
            cap_centre = (x + shift[0], y + shift[1], stub_top)
            _box(ctx, args, str(args["cap_name"]).format(tag=tag), host, "cap", cap_centre, cap)
            ctx.profiles.append(
                Profile(
                    name=str(args["name"]).format(tag=tag),
                    role=str(args["role"]),
                    zone=host.name,
                    section=bom_section(section_name, section),
                    mark_prefix=str(args["mark_prefix"]),
                    description=str(args["description"]),
                    zone_label=_zone_label(args, host),
                    outline=section_outline(section, "centred"),
                    origin=(x, y, stub_bottom),
                    x_axis=(1.0, 0.0, 0.0),
                    y_axis=(0.0, 1.0, 0.0),
                    direction=UP,
                    length_mm=length,
                )
            )
            base = [float(v) for v in args["base_plate_mm"]]
            _box(ctx, args, str(args["base_name"]).format(tag=tag), host, "base", (x, y, stub_bottom - base[2]), base)


def _grid_labels(positions: Sequence[float], eid: str, what: str) -> dict[float, str]:
    """Position number (from 1) of each grid line in ascending order; grid lines must be distinct."""
    if len(set(positions)) != len(positions):
        raise ValueError(f"{eid}: {what} has the same line twice: {list(positions)}")
    return {v: str(n) for n, v in enumerate(sorted(positions), start=1)}


def _box(
    ctx: Context, args: Mapping[str, Any], name: str, host: ShellPanel, which: str, centre: Vec3, size: list[float]
) -> None:
    (cx, cy, z), (sx, sy, t) = centre, size
    x0, y0 = cx - sx / 2, cy - sy / 2
    ctx.fittings.append(
        Plate(
            name=name,
            role=str(args[f"{which}_role"]),
            zone=host.name,
            outline=[(x0, y0, z), (x0 + sx, y0, z), (x0 + sx, y0 + sy, z), (x0, y0 + sy, z)],
            extrude=(0.0, 0.0, t),
            thickness_mm=t,
            material=str(args["material"]),
            density_kg_m3=float(args["density_kg_m3"]),
            description=str(args[f"{which}_description"]),
            bom_size_mm=(sx, sy, t),
        )
    )


# --- wall brackets -------------------------------------------------------------------------------------


def wall_brackets(eid: str, args: Mapping[str, Any], ctx: Context) -> None:
    """Plates between the column stubs of ``columns`` and their host plates.

    Local frame per column: ``a`` along the host wall (horizontal, towards +x, or +y for a wall facing x), ``n`` out
    of the wall (horizontal), ``z`` up. Variables in the layout expressions: a_col (column line), n_stub (face of
    the stub towards the wall), z_stub (bottom of the stub), w_stub (its width along the wall), z_top, z_bottom (=
    z_top - depth_mm), t, l1, l2, level (of the plate), host_kind, row_<role> (total length of a row of plates of
    that role), max_t_<role>; function ``wall(z)``: the outer wall face at height z. Arguments: columns (element);
    depth_mm; z_top_mm; plates by host kind (role, thickness_mm, size_mm, quantity, level_mm); layout by role: ``a``
    one of "centred" (thickness t on a_c), "row" (side by side, centred on a_c), "ends" (alternately at both ends of
    the half width, the first towards ``first_end``), "beside" (alternately left and right outside the half width),
    and ``n``, ``z`` (two expressions each), ``size`` ("shape": from the trimmed outline; otherwise [l1, l2]);
    half_width, first_end, keep_on_host (expressions); zone_roles (roles that form the zone others stop below);
    role, description, material, density_kg_m3, name (format with {tag}, {k}).

    A layout may instead give a plate's ``outline`` (pairs of expressions) in one of three planes and its ``range``
    across it (two expressions): ``plane`` "n_z" (outline in n and z, the plate across the wall, range in u),
    "u_z" (outline in u and z, parallel to the wall, range in n) or "u_n" (outline in u and n, horizontal, range in
    z). ``u`` is measured from the column's face towards the wall (so both ends of a wall mirror), with ``a_col``
    the column itself (not moved by keep_on_host); such plates are not clipped to the wall (a corner bracket reaches
    past the host wall's end, ADR-0036). A plate row may give ``dims_mm``: further sizes, ``d0``, ``d1``, … in the
    expressions."""
    shell = ctx.shell(args["host"])
    t_wall = shell.thickness
    stub = ctx.stub_section(args["columns"])
    stub_outline = section_outline(stub, "centred")
    depth, z_top = float(args["depth_mm"]), float(args["z_top_mm"])
    z_bottom = z_top - depth
    layouts = args["layout"]
    zones = ctx.zones.setdefault(eid, [])
    for point in ctx.points[args["columns"]]:
        panel = point.host
        out, _ = _outward(panel)
        along = _canonical_along(out)
        a_col = _dot((point.x, point.y, 0.0), along)
        across_stub = [_dot((u, v, 0.0), out) for u, v in stub_outline]
        extent = max(across_stub) - min(across_stub)
        n_stub = _dot((point.x, point.y, 0.0), out) - extent / 2
        along_stub = [_dot((u, v, 0.0), along) for u, v in stub_outline]
        toward = -1.0 if a_col > 0 else 1.0  # from the column towards the middle of the wall
        w_stub = max(along_stub) - min(along_stub)
        face_a = a_col + toward * w_stub / 2
        plates = args["plates"][panel.kind]
        env: dict[str, Any] = {
            "a_col": a_col,
            "n_stub": n_stub,
            "z_top": z_top,
            "z_bottom": z_bottom,
            "z_stub": point.z_stub,
            "w_stub": w_stub,
            "host_kind": panel.kind,
        }
        for role in layouts:
            specs = [p for p in plates if p["role"] == role]
            env[f"row_{role}"] = sum(float((p.get("size_mm") or [0, 0])[0]) * int(p.get("quantity", 1)) for p in specs)
            env[f"max_t_{role}"] = max((float(p["thickness_mm"]) for p in specs), default=0.0)

        n_unit, d = panel.normal, _dot(panel.normal, panel.points[0]) + t_wall

        def wall(z: float, n_unit: Vec3 = n_unit, d: float = d, out: Vec3 = out) -> float:
            return (d - n_unit[2] * z) / _dot(n_unit, out)

        functions: dict[str, Callable[..., Any]] = {"wall": wall}
        half = float(evaluate(str(args["half_width"]), env, functions))  # type: ignore[arg-type]
        a_c = a_col
        if evaluate(str(args["keep_on_host"]), env, functions):
            limit = _half_extent_at(panel, along, z_bottom) - half
            a_c = math.copysign(min(abs(a_col), max(limit, 0.0)), a_col)
        first_end = float(evaluate(str(args["first_end"]), env, functions))  # type: ignore[arg-type]
        env |= {"a_c": a_c, "half": half}
        cursor = {role: -float(env[f"row_{role}"]) / 2 for role in layouts}
        ends_count = 0
        zone_a: list[float] = []
        k = 0
        for spec in plates:
            role = spec["role"]
            lay = layouts[role]
            t = float(spec["thickness_mm"])
            l1, l2 = (float(v) for v in (spec.get("size_mm") or [0.0, 0.0]))
            local = {**env, "t": t, "l1": l1, "l2": l2, "level": float(spec.get("level_mm", 0.0))}
            left, right = a_c - half, a_c + half
            local |= {f"d{i}": float(v) for i, v in enumerate(spec.get("dims_mm", []))}
            for q in range(int(spec.get("quantity", 1))):
                if "plane" in lay:
                    k += 1
                    outline, extrude = _bracket_plate(lay, local, functions, along, out, face_a, toward)
                    ctx.fittings.append(
                        Plate(
                            name=str(args["name"]).format(tag=point.tag, k=f"{k:02d}"),
                            role=str(args["role"]),
                            zone=panel.name,
                            outline=outline,
                            extrude=extrude,
                            thickness_mm=t,
                            material=str(args["material"]),
                            density_kg_m3=float(args["density_kg_m3"]),
                            description=str(args["description"]),
                            bom_size_mm=(l1, l2, t),
                        )
                    )
                    continue
                if lay["a"] == "centred":
                    a0, a1 = a_c - t / 2, a_c + t / 2
                elif lay["a"] == "row":
                    a0 = a_c + cursor[role]
                    cursor[role] += l1
                    a1 = a0 + l1
                elif lay["a"] == "ends":
                    end = first_end if ends_count % 2 == 0 else -first_end
                    ends_count += 1
                    a0 = a_c + half if end > 0 else a_c - half - t
                    a1 = a0 + t
                elif lay["a"] == "beside":
                    if q % 2 == 0:
                        left -= l1
                        a0 = left
                    else:
                        a0 = right
                        right += l1
                    a1 = a0 + l1
                else:
                    raise ValueError(f"{eid}: unknown layout {lay['a']!r} for {role}")
                n0, n1 = (float(evaluate(e, local, functions)) for e in lay["n"])  # type: ignore[arg-type]
                z0, z1 = (float(evaluate(e, local, functions)) for e in lay["z"])  # type: ignore[arg-type]
                section = clip_to_wall([(n0, z0), (n1, z0), (n1, z1), (n0, z1)], wall)
                if len(section) < 3:
                    raise ValueError(f"column {point.tag}: a {role} plate lies entirely inside the wall")
                if lay.get("size") == "shape":
                    ns, zs = [p[0] for p in section], [p[1] for p in section]
                    size = (round(max(zs) - min(zs), 1), round(max(ns) - min(ns), 1))
                else:
                    size = (l1, l2)
                k += 1
                outline = [_add(_add(_scale(along, a0), _scale(out, n)), (0.0, 0.0, z)) for n, z in section]
                ctx.fittings.append(
                    Plate(
                        name=str(args["name"]).format(tag=point.tag, k=f"{k:02d}"),
                        role=str(args["role"]),
                        zone=panel.name,
                        outline=outline,
                        extrude=_scale(along, a1 - a0),
                        thickness_mm=t,
                        material=str(args["material"]),
                        density_kg_m3=float(args["density_kg_m3"]),
                        description=str(args["description"]),
                        bom_size_mm=(size[0], size[1], t),
                    )
                )
                if role in args.get("zone_roles", []):
                    zone_a += [a0, a1]
        if zone_a:
            zones.append(Zone(panel.name, along, min(zone_a), max(zone_a), z_bottom))


def _bracket_plate(
    lay: Mapping[str, Any],
    env: Mapping[str, Any],
    functions: Mapping[str, Callable[..., Any]],
    along: Vec3,
    out: Vec3,
    face_a: float,
    toward: float,
) -> tuple[list[Vec3], Vec3]:
    """A bracket plate given by its outline in one plane of the column's frame and its range across it."""

    def value(e: Any) -> float:
        return float(evaluate(str(e), dict(env), functions))  # type: ignore[arg-type]

    def at(u: float, n: float, z: float) -> Vec3:
        return _add(_add(_scale(along, face_a + toward * u), _scale(out, n)), (0.0, 0.0, z))

    pts = [(value(p), value(q)) for p, q in lay["outline"]]
    r0, r1 = (value(e) for e in lay["range"])
    plane = lay["plane"]
    if plane == "n_z":
        return [at(r0, n, z) for n, z in pts], _scale(along, toward * (r1 - r0))
    if plane == "u_z":
        return [at(u, r0, z) for u, z in pts], _scale(out, r1 - r0)
    if plane == "u_n":
        return [at(u, n, r0) for u, n in pts], (0.0, 0.0, r1 - r0)
    raise ValueError(f"bracket plate: unknown plane {plane!r} (n_z, u_z or u_n)")


def _panels_at(shell: Shell, point: Vec3, margin: float) -> list[ShellPanel]:
    """The panels whose inner face plane holds the point and whose outline is within ``margin`` of it, nearest first."""
    found = []
    for panel in shell.panels:
        n, p0 = panel.normal, panel.points[0]
        if abs(_dot(_sub(point, p0), n)) > 1.0:
            continue
        u = _unit(_sub(panel.points[1], p0))
        v = _cross(n, u)
        poly = [(_dot(_sub(q, p0), u), _dot(_sub(q, p0), v)) for q in panel.points]
        x, y = _dot(_sub(point, p0), u), _dot(_sub(point, p0), v)
        inside = False
        for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1], strict=True):
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside
        distance = (
            0.0
            if inside
            else min(_segment_distance((x, y), a, b) for a, b in zip(poly, poly[1:] + poly[:1], strict=True))
        )
        if distance <= margin:
            found.append((distance, panel))
    if not found:
        raise ValueError(f"no panel's inner face is within {margin:g} mm of {tuple(round(c, 1) for c in point)}")
    return [p for _, p in sorted(found, key=lambda f: f[0])]


def _segment_distance(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy or 1.0)))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy)


def clip_to_wall(polygon: list[tuple[float, float]], wall_n: Callable[[float], float]) -> list[tuple[float, float]]:
    """Part of a polygon in (n, z) on or outside the wall face n = wall_n(z) (wall_n linear in z)."""
    inside = [n - wall_n(z) >= -TOL for n, z in polygon]
    result = []
    for k, (p, p_in) in enumerate(zip(polygon, inside, strict=True)):
        q, q_in = polygon[(k + 1) % len(polygon)], inside[(k + 1) % len(polygon)]
        if p_in:
            result.append(p)
        if p_in != q_in:
            fp, fq = p[0] - wall_n(p[1]), q[0] - wall_n(q[1])
            r = fp / (fp - fq)
            result.append((p[0] + r * (q[0] - p[0]), p[1] + r * (q[1] - p[1])))
    cleaned: list[tuple[float, float]] = []
    for pt in result:
        if not cleaned or math.dist(pt, cleaned[-1]) > 1e-6:
            cleaned.append(pt)
    if len(cleaned) > 1 and math.dist(cleaned[0], cleaned[-1]) <= 1e-6:
        cleaned.pop()
    return cleaned


# --- spans -----------------------------------------------------------------------------------------------


def spans(eid: str, args: Mapping[str, Any], ctx: Context) -> None:
    """Members across the shell along ``direction`` (horizontal) at the positions ``at`` (measured along the
    horizontal axis square to it), between the opposite inner wall faces. Arguments: host; direction; at;
    struts (profile, division (none: every division), level_offset_mm, overhang_mm beyond the inner wall face,
    plate_projection_mm (end plate beyond the member end), end_plate_mm [length, height, thickness]);
    trusses (each: profile, upper_below_top_mm, depth_mm, end_clearance_mm, web_thickness_mm, web_end_inset_mm,
    end_plate_thickness_mm, end_plate_below_mm: at each end a connection plate in the truss plane joins the truss to
    the wall, from the inner wall face to the web's end and from the shell's top to that far below the lower member;
    the members are slotted over it, ADR-0033; or, with end_plate_width_mm, end_plate_height_mm and
    end_plate_above_top_mm, a rectangle through a slot in the wall from the wall's outer face at the shell's top,
    its top that far above the shell's top, ADR-0036); optional end_plate_role and end_plate_description: the connection
    plates are then parts of the wall panel they are welded to (its zone and sub-assembly);
    zone (formats with {tag}, the position's number from 1 in ascending order: one zone per position), role,
    mark_prefix, description, plate_role, plate_description, material, density_kg_m3, names (formats with {tag},
    {division}, {end}, {part})."""
    shell = ctx.shell(args["host"])
    d = _unit(tuple(float(v) for v in args["direction"]))  # type: ignore[arg-type]
    c = _cross(d, UP)  # the axis the positions are measured on
    zone = ""
    divisions = list(shell.bounds[1:-1])

    def tube(name: str, profile: str, origin: Vec3, length: float) -> None:
        section = ctx.section(profile)
        ctx.profiles.append(
            Tube(
                name=name,
                role=str(args["role"]),
                zone=zone,
                inside_allowed=True,
                section=bom_section(profile, section),
                mark_prefix=str(args["mark_prefix"]),
                description=str(args["description"]),
                origin=origin,
                direction=d,
                length_mm=length,
                outer_diameter_mm=section.depth_mm,
                wall_thickness_mm=section.web_thickness_mm,
            )
        )

    def plate(
        name: str, s: float, a0: float, a1: float, z0: float, z1: float, t: float, size: tuple[float, float]
    ) -> None:
        polygon(name, s, [(a0, z0), (a1, z0), (a1, z1), (a0, z1)], t, size)

    def polygon(
        name: str,
        s: float,
        section: list[tuple[float, float]],
        t: float,
        size: tuple[float, float],
        owner: tuple[str, str, str] | None = None,
    ) -> None:
        """A plate of thickness t centred on the plane at s on axis c, its outline given as (along d, z); ``owner``
        (zone, role, description) when it belongs to another part than the element's zone."""
        base = _scale(c, s - t / 2)
        outline = [_add(_add(base, _scale(d, a)), (0.0, 0.0, z)) for a, z in section]
        part_zone, role, description = owner or (zone, str(args["plate_role"]), str(args["plate_description"]))
        ctx.fittings.append(
            Plate(
                name=name,
                role=role,
                zone=part_zone,
                inside_allowed=True,
                outline=outline,
                extrude=_scale(c, t),
                thickness_mm=t,
                material=str(args["material"]),
                density_kg_m3=float(args["density_kg_m3"]),
                description=description,
                bom_size_mm=(size[0], size[1], t),
            )
        )

    def reach(s: float, z: float) -> float:
        """Half the distance between the inner walls along d, through the point at s on axis c."""
        origin = (c[0] * s, c[1] * s)
        return (shell.inner_reach(z, origin, (d[0], d[1])) + shell.inner_reach(z, origin, (-d[0], -d[1]))) / 2

    at = [float(v) for v in args["at"]]
    numbers = _grid_labels(at, eid, "at")
    for s in at:
        tag = numbers[s]
        zone = str(args["zone"]).format(tag=tag)
        for strut in args.get("struts", []):
            for division in [strut["division"]] if strut.get("division") is not None else range(1, len(divisions) + 1):
                if not 1 <= int(division) <= len(divisions):
                    raise ValueError(f"{eid}: strut at division {division}, but the shell has {len(divisions)}")
                z = divisions[int(division) - 1] + float(strut.get("level_offset_mm", 0.0))
                half = reach(s, z) + float(strut["overhang_mm"])
                projection = float(strut["plate_projection_mm"])
                length, height, t = (float(v) for v in strut["end_plate_mm"])
                name = str(args["strut_name"]).format(tag=tag, division=division)
                start = _add(_add(_scale(c, s), _scale(d, -(half - projection))), (0.0, 0.0, z))
                tube(name, str(strut["profile"]), start, 2 * (half - projection))
                for end in (-1.0, 1.0):
                    a0 = -half if end < 0 else half - length
                    label = str(args["end_labels"][0 if end > 0 else 1])
                    plate(f"{name}-{label}", s, a0, a0 + length, z - height / 2, z + height / 2, t, (length, height))
                    on_wall = _add(_add(_scale(c, s), _scale(d, end * reach(s, z))), (0.0, 0.0, z))
                    walls = tuple(p.name for p in _panels_at(shell, on_wall, height / 2))  # it may span a joint
                    ctx.joints += [
                        ("strut", f"{name}-{label}", (name,), "weld"),
                        ("strut-wall", f"{name}-{label}", walls, "weld"),
                    ]
        for truss in args.get("trusses", []):
            section = ctx.section(str(truss["profile"]))
            z_up = shell.levels[-1] - float(truss["upper_below_top_mm"])
            z_low = z_up - float(truss["depth_mm"])
            clearance = float(truss["end_clearance_mm"])
            for label, z in (("upper", z_up), ("lower", z_low)):
                half = reach(s, z) - clearance
                start = _add(_add(_scale(c, s), _scale(d, -half)), (0.0, 0.0, z))
                tube(str(args["truss_name"]).format(tag=tag, part=label), str(truss["profile"]), start, 2 * half)
            t = float(truss["web_thickness_mm"])
            web_half = reach(s, z_low) - clearance - float(truss["web_end_inset_mm"])
            z0, z1 = z_low + section.depth_mm / 2, z_up - section.depth_mm / 2
            size = (round(2 * web_half, 1), round(z1 - z0, 1))
            web = str(args["truss_name"]).format(tag=tag, part="web")
            upper, lower = (str(args["truss_name"]).format(tag=tag, part=p) for p in ("upper", "lower"))
            plate(web, s, -web_half, web_half, z0, z1, t, size)
            ctx.joints += [("truss-web", web, (upper,), "weld"), ("truss-web", web, (lower,), "weld")]
            # Connection plates (ADR-0033): from the web's end to the inner wall, following the wall through levels.
            top = shell.levels[-1]
            bottom = z_low - section.depth_mm / 2 - float(truss["end_plate_below_mm"])
            levels = [bottom, *(lv for lv in shell.levels if bottom < lv < top), top]
            t_end = float(truss["end_plate_thickness_mm"])
            for end, label in ((-1.0, str(args["end_labels"][1])), (1.0, str(args["end_labels"][0]))):
                if "end_plate_width_mm" in truss:
                    # A rectangle through a slot in the wall: from the wall's outer face at the top inwards.
                    k_slope = reach(s, top) - reach(s, top - 1.0)
                    outer = reach(s, top) + shell.thickness * math.hypot(1.0, k_slope)
                    plate_top = top + float(truss["end_plate_above_top_mm"])
                    plate_bottom = plate_top - float(truss["end_plate_height_mm"])
                    inner = outer - float(truss["end_plate_width_mm"])
                    section_az = [
                        (end * inner, plate_bottom),
                        (end * outer, plate_bottom),
                        (end * outer, plate_top),
                        (end * inner, plate_top),
                    ]
                    length = outer - inner
                else:
                    plate_bottom, plate_top = bottom, top
                    wall = [(end * reach(s, z), z) for z in levels]
                    section_az = [(end * web_half, bottom), *wall, (end * web_half, top)]
                    length = max(abs(a) for a, _ in wall) - web_half
                section_az = section_az if end > 0 else section_az[::-1]
                name = str(args["truss_name"]).format(tag=tag, part=f"end-{label}")
                owner = None
                z_mid = (plate_bottom + min(plate_top, top)) / 2
                on_wall = _add(_add(_scale(c, s), _scale(d, end * reach(s, z_mid))), (0.0, 0.0, z_mid))
                panel = _panels_at(shell, on_wall, plate_top - plate_bottom)[0]
                if "end_plate_role" in args:  # welded to the wall panel in the workshop: that panel's part
                    owner = (panel.name, str(args["end_plate_role"]), str(args["end_plate_description"]))
                ctx.joints += [
                    ("truss-end", name, (upper,), "weld"),
                    ("truss-end", name, (lower,), "weld"),
                    ("truss-end", name, (web,), "weld"),
                    ("truss-wall", name, (panel.name,), "weld"),
                ]
                size = (round(length, 1), round(plate_top - plate_bottom, 1))
                polygon(name, s, section_az, t_end, size, owner)


# --- sections and helpers -------------------------------------------------------------------------------


def section_outline(s: CatalogueSection, orientation: str) -> list[tuple[float, float]]:
    """Nominal outline of a rolled section in its local (x, y) plane.

    - "web_up" (channel): origin at the inner top corner, x outwards, y up; web on top, flanges hanging down; an
      angle the same with only its outer leg hanging down.
    - "leg_up" (angle): origin at the inner top corner, x outwards, y up; one leg on the edge plane outwards, the
      other standing up at the inner edge.
    - "leg_on_plate" (angle, flat bar): origin at the heel on the plate, x along the plate, y out of the plate; a
      channel lies with its web on the plate from the origin along x, its flanges standing out; an H section stands
      on the plate with a flange, centred on the origin.
    - "centred" (H section): origin at the centre, flanges parallel to x, web along y.
    - "standing" (channel): standing on a plate with a flange, origin at the back of the web on the plate, x towards
      the toes, y up (the web upright).
    """
    d, b, tw, tf = s.depth_mm, s.width_mm, s.web_thickness_mm, s.flange_thickness_mm
    if orientation == "web_up" and s.kind == "channel":
        return [(0, 0), (d, 0), (d, -b), (d - tf, -b), (d - tf, -tw), (tf, -tw), (tf, -b), (0, -b)]
    if orientation == "web_up" and s.kind == "angle":  # as the channel without its inner flange
        return [(0, 0), (d, 0), (d, -b), (d - tf, -b), (d - tf, -tw), (0, -tw)]
    if orientation == "leg_up" and s.kind == "angle":  # a flange frame: on the edge plane, standing at the inner edge
        return [(0, 0), (d, 0), (d, tf), (tw, tf), (tw, b), (0, b)]
    if orientation == "leg_on_plate" and s.kind == "angle":
        return [(-tw / 2, 0), (b - tw / 2, 0), (b - tw / 2, tw), (tw / 2, tw), (tw / 2, d), (-tw / 2, d)]
    if orientation == "leg_on_plate" and s.kind == "channel":  # web on the plate, flanges standing out
        return [(0, 0), (d, 0), (d, b), (d - tf, b), (d - tf, tw), (tf, tw), (tf, b), (0, b)]
    if orientation == "standing" and s.kind == "channel":
        return [(0, 0), (b, 0), (b, tf), (tw, tf), (tw, d - tf), (b, d - tf), (b, d), (0, d)]
    if orientation == "leg_on_plate" and s.kind == "flat_bar":
        return [(-b / 2, 0), (b / 2, 0), (b / 2, d), (-b / 2, d)]
    if orientation == "leg_on_plate" and s.kind == "h_section":  # standing on a plate: the centred outline raised
        return [(x, y + d / 2) for x, y in section_outline(s, "centred")]
    if orientation == "centred" and s.kind == "h_section":
        h, w, t2 = d / 2, b / 2, tw / 2
        return [
            (-w, -h), (w, -h), (w, -h + tf), (t2, -h + tf), (t2, h - tf), (w, h - tf),
            (w, h), (-w, h), (-w, h - tf), (-t2, h - tf), (-t2, -h + tf), (-w, -h + tf),
        ]  # fmt: skip
    raise ValueError(f"no {orientation} outline for a {s.kind} section")


def bom_section(name: str, s: CatalogueSection) -> Section:
    return Section(name=name, designation=s.designation, material=s.material, mass_per_m_kg=s.mass_per_m_kg)


def _zone_label(args: Mapping[str, Any], panel: ShellPanel) -> str | None:
    fmt = args.get("zone_label")
    return None if fmt is None else str(fmt).format(kind=panel.kind, tier=panel.tier, wall=panel.wall)


def _reaches(panel: ShellPanel, level: float) -> bool:
    return abs(_top_z(panel) - level) < TOL


def _lowest_of(shell: Shell, wall: str, tier: int) -> ShellPanel:
    found = [p for p in shell.panels if p.wall == wall and p.tier == tier]
    if not found:
        raise ValueError(f"wall {wall} has no plate in tier {tier}")
    return min(found, key=lambda p: min(q[2] for q in p.points))


def _top_z(panel: ShellPanel) -> float:
    return max(p[2] for p in panel.points)


def _top_edge(panel: ShellPanel) -> tuple[list[Vec3], Vec3]:
    """The two highest points, ordered so that ``along`` points the way z x n does."""
    top = sorted(panel.points, key=lambda p: p[2])[-2:]
    along = _unit(_sub(top[1], top[0]))
    if _dot(along, _cross(UP, panel.normal)) < 0:
        along, top = _neg(along), top[::-1]
    return list(top), along


def _outward(panel: ShellPanel) -> tuple[Vec3, float]:
    """Horizontal unit vector out of the plate, and the horizontal part of its normal."""
    n = panel.normal
    horizontal = math.hypot(n[0], n[1])
    return _unit((n[0], n[1], 0.0)), horizontal


def _canonical_along(out: Vec3) -> Vec3:
    """Horizontal unit vector square to ``out``, pointing to +x (or +y when it is square to x)."""
    a = (-out[1], out[0], 0.0)
    if a[0] < -TOL or (abs(a[0]) <= TOL and a[1] < 0):
        a = _neg(a)
    return a


def _face_axes(panel: ShellPanel) -> tuple[Vec3, Vec3]:
    """(up the plate square to its top edge, along the top edge), as the flat patterns."""
    across = _unit(_cross(UP, panel.normal))
    along = _cross(panel.normal, across)
    if along[2] < 0:
        along, across = _neg(along), _neg(across)
    return along, across


def _face_width(panel: ShellPanel) -> float:
    _, across = _face_axes(panel)
    us = [_dot(p, across) for p in panel.points]
    return max(us) - min(us)


def _highest(outline: list[tuple[float, float]], u: float) -> float:
    """Highest point of the outline on the line at u (outline in (across, along) coordinates)."""
    found = []
    for (u0, v0), (u1, v1) in zip(outline, [*outline[1:], outline[0]], strict=True):
        if min(u0, u1) - TOL <= u <= max(u0, u1) + TOL:
            found += [v0, v1] if abs(u1 - u0) < TOL else [v0 + (v1 - v0) * (u - u0) / (u1 - u0)]
    return max(found)


def _lowest(outline: list[tuple[float, float]], u: float) -> float:
    """Lowest point of the outline on the line at u (outline in (across, along) coordinates)."""
    found = []
    for (u0, v0), (u1, v1) in zip(outline, [*outline[1:], outline[0]], strict=True):
        if min(u0, u1) - TOL <= u <= max(u0, u1) + TOL:
            found += [v0, v1] if abs(u1 - u0) < TOL else [v0 + (v1 - v0) * (u - u0) / (u1 - u0)]
    return min(found)


def _half_extent_at(panel: ShellPanel, along: Vec3, z: float) -> float:
    """Largest distance from the axis, along ``along``, of the plate outline at height z."""
    found = []
    pts = list(panel.points)
    for p, q in zip(pts, [*pts[1:], pts[0]], strict=True):
        if min(p[2], q[2]) - TOL <= z <= max(p[2], q[2]) + TOL and abs(q[2] - p[2]) > TOL:
            r = (z - p[2]) / (q[2] - p[2])
            found.append(abs(_dot(along, p) + r * (_dot(along, q) - _dot(along, p))))
    if not found:
        raise ValueError(f"{panel.name}: no outline at z = {z:.1f}")
    return max(found)


def _host_beside(panels: list[ShellPanel], x: float, y: float) -> ShellPanel | None:
    """The top plate whose top edge the point (x, y) stands beside, outside the edge and within its length (in plan
    view); the nearest if several. None for a point beside no edge."""
    best: tuple[float, ShellPanel] | None = None
    for panel in panels:
        (a, b), _ = _top_edge(panel)
        out, _ = _outward(panel)
        ex, ey = b[0] - a[0], b[1] - a[1]
        length2 = ex * ex + ey * ey
        if length2 <= 0:
            continue
        along = ((x - a[0]) * ex + (y - a[1]) * ey) / length2
        distance = (x - a[0]) * out[0] + (y - a[1]) * out[1]
        if -TOL <= along <= 1 + TOL and distance > 0 and (best is None or distance < best[0]):
            best = (distance, panel)
    return best[1] if best else None


def _facing(panel: ShellPanel, dx: float, dy: float) -> float:
    out, _ = _outward(panel)
    return out[0] * dx + out[1] * dy


def _centroid2(pts: Sequence[tuple[float, float]]) -> tuple[float, float]:
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def _add(a: Vec3, b: Vec3) -> Vec3:
    return a[0] + b[0], a[1] + b[1], a[2] + b[2]


def _sub(a: Vec3, b: Vec3) -> Vec3:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def _scale(a: Vec3, k: float) -> Vec3:
    return a[0] * k, a[1] * k, a[2] * k


def _neg(a: Vec3) -> Vec3:
    return -a[0], -a[1], -a[2]


def _dot(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec3, b: Vec3) -> Vec3:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _unit(a: Vec3) -> Vec3:
    return _scale(a, 1 / math.sqrt(_dot(a, a)))


def _distance(a: Vec3, b: Vec3) -> float:
    return math.sqrt(_dot(_sub(a, b), _sub(a, b)))
