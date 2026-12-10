"""Plan builder: EKM elements to operation-plan parts through general capabilities (ADR-0007, ADR-0008; v4 §9.1).

Each element names a capability and gives its arguments (literal values or ``=expressions`` on the EKM
parameters). The builder evaluates the arguments and calls the capability in element order; later elements may
refer to earlier ones (for example stiffeners to the shell they stand on). It knows no equipment.
"""

import math
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from typing import Any, cast
from uuid import UUID

from iaiep.cad import arguments, folded, members, sheet
from iaiep.cad.placement import face_frame, place
from iaiep.cad.plan import Assembly, BentPlate, BoughtIn, Cut, FoldedPlate, Hole, Plate, Profile, Region, Tube, Vec3
from iaiep.cad.shell import Shell, Wall, inset_sections, rectangles, reflex_mitres, shell_from_sections
from iaiep.cad.transform import Rigid, move_cut, move_part, move_region
from iaiep.designation import Aspect
from iaiep.ekm.library import LibraryItem
from iaiep.ekm.model import EkmRecord, Element, assembly_uuid, part_uuid, resolve_args
from iaiep.rules.expressions import Value, evaluate


@dataclass
class Built:
    plates: list[Plate] = field(default_factory=list)  # flat-pattern plates
    bent: list[BentPlate] = field(default_factory=list)  # plates bent along straight lines (ADR-0017)
    folded: list[FoldedPlate] = field(default_factory=list)  # plates folded between facets (ADR-0023)
    profiles: list[Profile | Tube] = field(default_factory=list)
    fittings: list[Plate] = field(default_factory=list)  # other plates
    cuts: list[Cut] = field(default_factory=list)
    regions: list[Region] = field(default_factory=list)
    bought_in: list[BoughtIn] = field(default_factory=list)
    shells: dict[str, Shell] = field(default_factory=dict)
    element_parts: dict[str, list[str]] = field(default_factory=dict)  # element ID -> part names
    # Joints the capabilities and placements made (ADR-0034): (element or component, label, part, partner, kind).
    joints: list[tuple[str, str, str, tuple[str, ...], str]] = field(default_factory=list)
    assemblies: list[Assembly] = field(default_factory=list)  # fabrication sub-assemblies, in parts-list order
    assembly_descriptions: dict[str, str] = field(default_factory=dict)  # from the elements' assembly_description

    @property
    def parts(self) -> list[Plate | BentPlate | FoldedPlate | Profile | Tube | BoughtIn]:
        return [*self.plates, *self.bent, *self.folded, *self.profiles, *self.fittings, *self.bought_in]


Capability = Callable[[Element, dict[str, Any], Built, members.Context], None]


def build(ekm: EkmRecord, library: Mapping[str, LibraryItem] | None = None) -> Built:
    """Build every element in order; right after an element, place the components (library items) on its
    plates, so that later elements can avoid them (members standing on a face are interrupted at components).
    Within each kind of part (plates, members, other plates) the parts follow the elements' ``sequence``
    (default: their order), then the components' parts; this fixes the order of the parts list."""
    values: dict[str, Value] = ekm.values()
    functions = ekm.functions()
    built = Built()
    ctx = members.Context(catalogue=ekm.sections, shells=built.shells)
    staged: list[tuple[int, int, list[Profile | Tube], list[Plate]]] = []
    component_profiles: list[Profile | Tube] = []
    component_fittings: list[Plate] = []
    known = {e.id for e in ekm.elements}
    for c in ekm.components:
        if c.placement.element not in known:
            raise ValueError(f"component {c.id}: no element {c.placement.element!r}")
    for index, element in enumerate(ekm.elements):
        if element.capability not in CAPABILITIES:
            raise ValueError(f"element {element.id}: unknown capability {element.capability!r}")
        if element.when is not None and not evaluate(element.when, values):
            continue
        before = len(built.plates)
        own: list[Plate | BentPlate | FoldedPlate | Profile | Tube] = []
        for i, env in _instances(element, values):
            ctx.profiles, ctx.fittings, ctx.joints = [], [], []
            start, start_bent, start_folded = len(built.plates), len(built.bent), len(built.folded)
            args = resolve_args(element.args, env, functions)
            designation = ekm.designation_of(element, Aspect.PRODUCT)
            assembly = element.assembly
            if i is not None:
                args = _numbered(args, i)
                designation, assembly = _renumbered(designation, i), assembly.replace("{i}", str(i))
            arguments.check(element.id, element.capability, args)
            try:
                CAPABILITIES[element.capability](element, args, built, ctx)
            except KeyError as exc:
                raise ValueError(
                    f"element {element.id}: capability {element.capability} needs the argument {exc.args[0]!r}"
                ) from exc
            except ValueError as exc:
                if str(exc).startswith(element.id):
                    raise
                raise ValueError(f"element {element.id}: {exc}") from exc
            owner = (ekm.uuid_of(element), designation, assembly)
            built.plates[start:] = _identify(built.plates[start:], *owner)
            built.bent[start_bent:] = _identify(built.bent[start_bent:], *owner)
            built.folded[start_folded:] = _identify(built.folded[start_folded:], *owner)
            ctx.profiles, ctx.fittings = _identify(ctx.profiles, *owner), _identify(ctx.fittings, *owner)
            built.joints += [(element.id, label, a, b, kind) for label, a, b, kind in ctx.joints]
            sequence = element.sequence if element.sequence is not None else index
            staged.append((sequence, index, ctx.profiles, ctx.fittings))
            own += [*built.plates[start:], *built.bent[start_bent:], *built.folded[start_folded:]]
            own += [*ctx.profiles, *ctx.fittings]
        built.element_parts[element.id] = [p.name for p in own]
        if element.assembly_description:
            for p in own:
                if p.assembly:
                    built.assembly_descriptions.setdefault(p.assembly, element.assembly_description)
        plates = {p.name: p for p in built.plates[before:]}
        placed_here = [c for c in ekm.components if c.placement.element == element.id]
        for c in (c for c in placed_here if c.when is None or evaluate(c.when, values)):
            item = (library or {}).get(c.item)
            if item is None or item.revision != c.revision:
                raise ValueError(f"component {c.id}: library item {c.item} rev {c.revision} not found")
            where = c.placement
            if where.part not in plates:
                raise ValueError(f"component {c.id}: element {where.element} has no plate {where.part!r}")
            if where.face != "outer":
                raise ValueError(f"component {c.id}: only the outer face is supported")
            env = {**values, **item.values(), **_host_values(plates[where.part])}
            u, v = (float(resolve_args(x, env)) for x in (where.u_mm, where.v_mm))
            tilt = None if where.axis_tilt_deg is None else float(resolve_args(where.axis_tilt_deg, env))
            placed = place(c.id, item, plates[where.part], u, v, tilt)
            ident = (ekm.uuid_of(c), ekm.designation_of(c, Aspect.PRODUCT), c.assembly, c.id)
            placed.bought_in = _identify(placed.bought_in, *ident)
            placed.tubes = _identify(placed.tubes, *ident)
            placed.tubes = [
                tube.model_copy(update={"assembly": None}) if tube.role == "instrument rod" else tube
                for tube in placed.tubes
            ]
            placed.plates = _identify(placed.plates, *ident)
            built.bought_in += placed.bought_in
            component_profiles += placed.tubes
            component_fittings += placed.plates
            built.cuts += placed.cuts
            built.regions += placed.regions
            if placed.zone is not None:
                ctx.component_zones.setdefault(placed.zone.host, []).append(placed.zone)
            built.element_parts[c.id] = [p.name for p in [*placed.bought_in, *placed.tubes, *placed.plates]]
            built.joints += [(c.id, label, a, b, kind) for label, a, b, kind in placed.joints]
    for _, _, profiles, fittings in sorted(staged, key=lambda s: (s[0], s[1])):
        built.profiles += profiles
        built.fittings += fittings
    built.profiles += component_profiles
    built.fittings += component_fittings
    built.assemblies = _assemblies(ekm, built.parts, built.assembly_descriptions)
    if ekm.build_frame is not None:
        _to_record_frame(built, Rigid.from_axes(ekm.build_frame.x_axis, ekm.build_frame.y_axis, ekm.build_frame.origin))
    return built


def _to_record_frame(built: Built, m: Rigid) -> None:
    """Turn every built part, cut and keep-out region from the local build frame into the record's frame (ADR-0023).
    The shells stay in the local frame."""
    built.plates = [cast(Plate, move_part(p, m)) for p in built.plates]
    built.bent = [cast(BentPlate, move_part(p, m)) for p in built.bent]
    built.folded = [cast(FoldedPlate, move_part(p, m)) for p in built.folded]
    built.profiles = [cast(Profile | Tube, move_part(p, m)) for p in built.profiles]
    built.fittings = [cast(Plate, move_part(p, m)) for p in built.fittings]
    built.bought_in = [cast(BoughtIn, move_part(p, m)) for p in built.bought_in]
    built.cuts = [move_cut(c, m) for c in built.cuts]
    built.regions = [move_region(r, m) for r in built.regions]


def _assembly_id(template: str, part: Plate | BentPlate | FoldedPlate | Profile | Tube | BoughtIn) -> str | None:
    """The part's fabrication sub-assembly from its owner's ``assembly`` (see ``iaiep.ekm.model.ASSEMBLY_HELP``)."""
    if isinstance(part, BoughtIn):
        return None
    text = template.replace("{zone}", part.zone)
    if "{" in text or "}" in text:
        raise ValueError(f"part {part.name}: sub-assembly {template!r} may only use {{zone}}")
    return re.sub(r"[^A-Za-z0-9_-]+", "-", text).strip("-")


def _assemblies(
    ekm: EkmRecord,
    parts: list[Plate | BentPlate | FoldedPlate | Profile | Tube | BoughtIn],
    descriptions: Mapping[str, str],
) -> list[Assembly]:
    """The sub-assemblies in the order of their first part, each nested one right after its parent (the record's
    ``assemblies`` declare the nesting). One standing on a part of the same name (a panel) is described like that
    part; a declared one by its declaration; any other by its element's ``assembly_description``, or by its name."""
    by_name = {p.name: p for p in parts}
    ordered = list(dict.fromkeys(p.assembly for p in parts if p.assembly))
    parent: dict[str, str] = {}
    declared: dict[str, str] = {}
    for spec in ekm.assemblies:
        children = [a for a in ordered if a != spec.id and any(fnmatchcase(a, pat) for pat in spec.contains)]
        if not children:
            raise ValueError(f"sub-assembly {spec.id}: no sub-assembly matches {', '.join(spec.contains)}")
        for child in children:
            if child in parent:
                raise ValueError(f"sub-assembly {child} would be in both {parent[child]} and {spec.id}")
            parent[child] = spec.id
        declared[spec.id] = spec.description
        if spec.id not in ordered:
            ordered.insert(ordered.index(children[0]), spec.id)

    def description(a: str) -> str:
        if a in declared:
            return declared[a]
        return by_name[a].description if a in by_name else descriptions.get(a, a.replace("-", " "))

    return [
        Assembly(id=a, uuid=assembly_uuid(ekm.uuid, a), description=description(a), parent=parent.get(a))
        for a in ordered
    ]


def _identify[P: Plate | BentPlate | FoldedPlate | Profile | Tube | BoughtIn](
    parts: list[P], owner: UUID, designation: str | None, assembly: str, prefix: str = ""
) -> list[P]:
    """The parts with their persistent UUID, the owner's full product designation (ADR-0008) and their fabrication
    sub-assembly (ADR-0015). The UUID comes from the owner's UUID and the part's name within the owner: a component's
    part names start with the component ID, which is removed so that renaming the component keeps its parts'
    identities."""
    return [
        cast(
            P,
            p.model_copy(
                update={
                    "reference_designation": designation,
                    "uuid": part_uuid(owner, p.name.removeprefix(prefix)),
                    "assembly": _assembly_id(assembly, p),
                }
            ),
        )
        for p in parts
    ]


def _shell(element: Element, args: dict[str, Any], built: Built, ctx: members.Context) -> None:
    """Arguments: levels, sections (``rectangles`` with lengths, widths and optional centres, or ``polygons``),
    divisions, walls (edge, name, kind; plates are listed in this order), thickness_mm, joint_gap_mm,
    top_gap_mm, material, density_kg_m3, description and description_mixed (formats with {wall}, {kind},
    {Kind}, {tier}), optional role (default "panel"), name_format (default "{wall}-T{tier}"), split_suffixes (names of
    the plates of a wall that bends inside a tier, bottom first; default "-lower", "-upper", then "-3", …; an empty
    list numbers them "-1", "-2", …), mitre_with (earlier shells of the same thickness: plates of this shell that meet
    one of theirs at a reflex corner are mitred, as the walls of one shell are) and keep_out
    ({id, inset_mm}: the inside of the shell, moved inwards, as a keep-out region)."""
    sections = args["sections"]
    if "rectangles" in sections:
        r = sections["rectangles"]
        outlines = rectangles(r["lengths"], r["widths"], r.get("centres_x"), r.get("centres_y"))
    else:
        outlines = [[(float(p[0]), float(p[1])) for p in polygon] for polygon in sections["polygons"]]
    # A wall with ``when`` false gets no plates (an open side, for example a casing end inside an ESP, ADR-0023).
    walls = [Wall(int(w["edge"]), str(w["name"]), str(w["kind"])) for w in args["walls"] if w.get("when", True)]
    t = float(args["thickness_mm"])
    shell = shell_from_sections(
        levels=[float(z) for z in args["levels"]],
        outlines=outlines,
        divisions=[float(z) for z in args.get("divisions", [])],
        walls=walls,
        thickness=t,
        joint_gap=float(args.get("joint_gap_mm", 0.0)),
        top_gap=float(args.get("top_gap_mm", 0.0)),
        name_format=str(args.get("name_format", "{wall}-T{tier}")),
        split_suffixes=tuple(str(s) for s in args.get("split_suffixes", ("-lower", "-upper"))),
    )
    built.shells[element.id] = shell
    mitres = dict(shell.mitres)
    for other in args.get("mitre_with", []):  # earlier shells this one meets at reflex corners
        earlier = ctx.shell(str(other))
        if abs(earlier.thickness - t) > 1e-9:
            raise ValueError(f"mitre_with {other}: the shells' plates differ in thickness")
        reflex_mitres(shell.panels, earlier.panels, t, mitres)
    for panel in shell.panels:
        fields = {"wall": panel.wall, "kind": panel.kind, "Kind": panel.kind.capitalize(), "tier": panel.tier}
        n = panel.normal
        built.plates.append(
            Plate(
                name=panel.name,
                role=str(args.get("role", "panel")),
                zone=panel.name,
                outline=list(panel.points),
                extrude=(n[0] * t, n[1] * t, n[2] * t),
                thickness_mm=t,
                material=str(args["material"]),
                density_kg_m3=float(args["density_kg_m3"]),
                flat_pattern=True,
                description=str(args["description"]).format(**fields),
                description_mixed=str(args.get("description_mixed", args["description"])).format(**fields),
                sort_key=(panel.tier, panel.wall),
            )
        )
    for name, planes in mitres.items():
        built.cuts += [Cut(target=name, point=point, normal=normal) for point, normal in planes]
    keep_out = args.get("keep_out")
    if keep_out:
        sections = inset_sections(shell, float(keep_out["inset_mm"]))
        built.regions.append(Region(id=str(keep_out["id"]), purpose="keep_out", sections=sections))


def _bent_plate(element: Element, args: dict[str, Any], built: Built, ctx: members.Context) -> None:
    """One plate bent along straight lines (ADR-0017). Arguments: name, description, material, density_kg_m3,
    thickness_mm, inner_radius_mm, k_factor, length_mm, legs_mm and bends_deg (signed; positive towards the
    thickness), legs_measured ("tangent", default, or "mould": to the virtual sharp corners of the walked face), the
    section frame x_axis and y_axis, and either origin (where the walk starts) or anchor ({leg, at}: the centre of that
    leg on the walked face at the point ``at``, at the start of the length); optional role (default "bent plate"),
    zone (default: name) and holes: [{diameter_mm or size_mm (along the length, along the leg) with
    corner_radius_mm, leg, across_mm, u_mm}], ``across_mm`` from the leg's centre along the leg, ``u_mm`` along the
    length; each a number, a list, runs {start, pitch, count} or fills {from, to, pitch}. A flat bar is one leg
    without bends."""
    t, r, k = float(args["thickness_mm"]), float(args["inner_radius_mm"]), float(args["k_factor"])
    bends = [float(b) for b in args.get("bends_deg", [])]
    legs = [float(x) for x in args["legs_mm"]]
    measured = str(args.get("legs_measured", "tangent"))
    if measured == "mould":
        legs = _tangent_legs(legs, bends, r, t)
    elif measured != "tangent":
        raise ValueError(f"legs_measured must be 'tangent' or 'mould', not {measured!r}")
    x_axis, y_axis = _vec(args["x_axis"]), _vec(args["y_axis"])
    direction = _cross(x_axis, y_axis)
    steps = sheet.walk(legs, bends, r, t, k)
    if "anchor" in args:
        leg = steps[int(args["anchor"]["leg"])]
        dx, dy = leg.direction
        cx, cy = leg.start[0] + dx * leg.length / 2, leg.start[1] + dy * leg.length / 2
        at = _vec(args["anchor"]["at"])
        origin = tuple(at[i] - x_axis[i] * cx - y_axis[i] * cy for i in range(3))
    else:
        origin = _vec(args["origin"])
    holes = []
    for grid in args.get("holes", []):
        leg = steps[int(grid["leg"])]
        shape: dict[str, Any] = (
            {"diameter_mm": float(grid["diameter_mm"])}
            if "diameter_mm" in grid
            else {"size_mm": _vec2(grid["size_mm"]), "corner_radius_mm": float(grid.get("corner_radius_mm", 0))}
        )
        for across in _positions(grid["across_mm"]):
            for u in _positions(grid["u_mm"]):
                holes.append(Hole(u_mm=u, v_mm=leg.v_start + leg.length / 2 + across, **shape))
    name = str(args["name"])
    built.bent.append(
        BentPlate(
            name=name,
            role=str(args.get("role", "bent plate")),
            zone=str(args.get("zone", name)),
            origin=(origin[0], origin[1], origin[2]),
            x_axis=x_axis,
            y_axis=y_axis,
            direction=direction,
            length_mm=float(args["length_mm"]),
            legs_mm=legs,
            bends_deg=bends,
            thickness_mm=t,
            inner_radius_mm=r,
            k_factor=k,
            holes=holes,
            material=str(args["material"]),
            density_kg_m3=float(args["density_kg_m3"]),
            description=str(args["description"]),
            sort_key=(len(built.bent), name),
        )
    )


def _round_to_rectangle(element: Element, args: dict[str, Any], built: Built, ctx: members.Context) -> None:
    """A round-to-rectangle transition of two folded plates (ADR-0023 slice C; ``iaiep.cad.folded``). Arguments:
    base_centre_mm, base_length_mm (x), base_width_mm (y): the rectangle of the inner face at the bottom; top_centre_mm,
    top_diameter_mm: the circle of the inner face at the top; segments_per_corner (default 6); seams ("x" or "y",
    default "y": the halves are split at the middle of the sides facing ±y); thickness_mm, material, density_kg_m3,
    name (format with {half}: 1, 2), description, optional role (default "transition plate"); seat (optional: a shell
    built earlier whose top plates the transition stands on; they are trimmed flush at the base plane); flange
    (optional: a flat ring on the circle in two halves split at the seams: outer_diameter_mm, thickness_mm, name
    (format with {half}), description, optional material, arc_segments per half (default 48) and holes {count,
    diameter_mm, pitch_diameter_mm, optional start_deg from the first seam (default half the pitch, a quarter for an
    odd count), segments
    (default 24)}); corner_members (optional: a member standing on the middle fold of each corner's fan, from the base
    to the circle: section, name (format with {k}), description, mark_prefix, optional role, end_clearance_mm)."""
    t = float(args["thickness_mm"])
    base, top = _vec(args["base_centre_mm"]), _vec(args["top_centre_mm"])
    seams = str(args.get("seams", "y"))
    segments = int(args.get("segments_per_corner", 6))
    diameter = float(args["top_diameter_mm"])
    halves = folded.round_to_rectangle(
        base, float(args["base_length_mm"]), float(args["base_width_mm"]), top, diameter, segments, seams
    )
    axis = (top[0] - base[0], top[1] - base[1], top[2] - base[2])
    names = []
    for k, facets in enumerate(halves, start=1):
        shape = folded.folded(facets, base, axis)
        folded.fold_wedges(shape.facets, shape.outward, t)  # refuses a fold towards the thickness
        name = str(args["name"]).format(half=k)
        names.append(name)
        built.folded.append(
            FoldedPlate(
                name=name,
                role=str(args.get("role", "transition plate")),
                zone=name,
                facets=shape.facets,
                outward=shape.outward,
                thickness_mm=t,
                material=str(args["material"]),
                density_kg_m3=float(args["density_kg_m3"]),
                description=str(args["description"]),
                sort_key=(len(built.folded), name),
                flat_outline=shape.outline,
                fold_lines=shape.fold_lines,
            )
        )
    # Trimmed flush at the circle's plane (the flange sits on it) and the seat's plates at the base plane.
    built.cuts += [Cut(target=n, point=top, normal=(0.0, 0.0, 1.0)) for n in names]
    if args.get("seat"):
        seat = ctx.shell(str(args["seat"]))
        level = seat.bounds[-1]
        built.cuts += [
            Cut(target=p.name, point=base, normal=(0.0, 0.0, 1.0))
            for p in seat.panels
            if abs(max(q[2] for q in p.points) - level) < 1e-6 and abs(level - base[2]) < 1e-6
        ]
    flange = args.get("flange")
    if flange:
        _ring_flange(flange, top, diameter, seams, args, built)
    corner = args.get("corner_members")
    if corner:
        _corner_members(
            corner, base, top, diameter, float(args["base_length_mm"]), float(args["base_width_mm"]), t, ctx
        )


def _ring_flange(
    spec: Mapping[str, Any], centre: Vec3, inner: float, seams: str, args: Mapping[str, Any], built: Built
) -> None:
    """A flat ring flange on the transition's circle in two halves, split where the transition's halves meet."""
    outer, tf = float(spec["outer_diameter_mm"]), float(spec["thickness_mm"])
    if outer <= inner:
        raise ValueError("flange: the outer diameter must exceed the circle's")
    n = int(spec.get("arc_segments", 48))
    first = 90.0 if seams == "y" else 0.0  # the transition's seams lie above the middle of the sides facing ±seams
    cx, cy, z = centre

    def at(radius: float, deg: float, dz: float = 0.0) -> Vec3:
        return (cx + radius * math.cos(math.radians(deg)), cy + radius * math.sin(math.radians(deg)), z + dz)

    holes = spec.get("holes")
    hole_angles: list[float] = []
    if holes:
        count = int(holes["count"])
        pitch = 360.0 / count
        # Half a pitch from the seam; with an odd count a quarter, else a hole would lie on the opposite seam.
        start = float(holes.get("start_deg", pitch / 2 if count % 2 == 0 else pitch / 4))
        hole_angles = [first + start + pitch * i for i in range(count)]
        half_width = math.degrees(float(holes["diameter_mm"]) / float(holes["pitch_diameter_mm"]))
        for a in hole_angles:
            for seam in (first, first + 180.0):
                if abs((a - seam + 180.0) % 360.0 - 180.0) <= half_width:
                    raise ValueError(f"flange: a hole at {a % 360:g} deg lies on a seam")
    for k in (1, 2):
        a0 = first + 180.0 * (k - 1)
        outline = [at(outer / 2, a0 + 180.0 * j / n) for j in range(n + 1)]
        outline += [at(inner / 2, a0 + 180.0 * (n - j) / n) for j in range(n + 1)]
        name = str(spec["name"]).format(half=k)
        built.plates.append(
            Plate(
                name=name,
                role="flange",
                zone=name,
                outline=outline,
                extrude=(0.0, 0.0, tf),
                thickness_mm=tf,
                material=str(spec.get("material", args["material"])),
                density_kg_m3=float(args["density_kg_m3"]),
                flat_pattern=True,
                description=str(spec["description"]),
                sort_key=(1000 + k, name),
            )
        )
        if not holes:
            continue
        r, d, m = float(holes["pitch_diameter_mm"]) / 2, float(holes["diameter_mm"]), int(holes.get("segments", 24))
        for a in hole_angles:
            if not 0.0 < (a - a0) % 360.0 < 180.0:
                continue
            hx, hy, _ = at(r, a)
            ring = [(hx + d / 2 * math.cos(2 * math.pi * j / m), hy + d / 2 * math.sin(2 * math.pi * j / m), z - 1.0)
                    for j in range(m)]  # fmt: skip
            built.cuts.append(Cut(target=name, outline=ring, extrude=(0.0, 0.0, tf + 2.0)))


def _corner_members(
    spec: Mapping[str, Any],
    base: Vec3,
    top: Vec3,
    diameter: float,
    length: float,
    width: float,
    t: float,
    ctx: members.Context,
) -> None:
    """A member on the outer face of each corner's fan, along the line from the corner to the circle point in the
    middle of its arc, standing square to the fan there."""
    section_name = str(spec["section"])
    section = ctx.section(section_name)
    clearance = float(spec.get("end_clearance_mm", 0.0))
    signs = [(1, -1), (1, 1), (-1, 1), (-1, -1)]  # corner k, counter-clockwise from (+x, -y)
    for k, (sx, sy) in enumerate(signs):
        corner = (base[0] + sx * length / 2, base[1] + sy * width / 2, base[2])
        mid = math.radians(90.0 * k - 45.0)
        point = (top[0] + diameter / 2 * math.cos(mid), top[1] + diameter / 2 * math.sin(mid), top[2])
        along = _unit((point[0] - corner[0], point[1] - corner[1], point[2] - corner[2]))
        radial = _unit((math.cos(mid), math.sin(mid), 0.0))
        across = _unit(_cross(along, radial))
        out = _cross(across, along)
        if out[0] * radial[0] + out[1] * radial[1] < 0:
            across, out = (-across[0], -across[1], -across[2]), (-out[0], -out[1], -out[2])
        full = math.dist(corner, point)
        origin = tuple(c + o * t + a * clearance for c, o, a in zip(corner, out, along, strict=True))
        name = str(spec["name"]).format(k=k + 1)
        ctx.profiles.append(
            Profile(
                name=name,
                role=str(spec.get("role", "stiffener")),
                zone=name,
                section=members.bom_section(section_name, section),
                mark_prefix=str(spec["mark_prefix"]),
                description=str(spec["description"]),
                outline=members.section_outline(section, "leg_on_plate"),
                origin=cast(Vec3, origin),
                x_axis=across,
                y_axis=out,
                direction=along,
                length_mm=full - 2 * clearance,
            )
        )


def _openings(element: Element, args: dict[str, Any], built: Built, ctx: members.Context) -> None:
    """An opening cut through plates built earlier (for example a hole for a suspension through a roof plate and the
    support plate on it). Arguments: targets (part names), centre_mm ([x, y, z], on the cut's axis), axis (the cut's
    direction, default up), through_mm (length of the cut, centred on centre_mm), and either diameter_mm (a round
    opening, as a polygon of ``segments``, default 32) or size_mm ([width, length]: a rectangle, length along
    length_axis, default x)."""
    centre, axis = _vec(args["centre_mm"]), _unit(_vec(args.get("axis", (0.0, 0.0, 1.0))))
    through = float(args["through_mm"])
    along = _unit(_vec(args.get("length_axis", (1.0, 0.0, 0.0))))
    if abs(sum(a * b for a, b in zip(along, axis, strict=True))) > 1e-6:
        raise ValueError("length_axis must be square to the axis")
    across = _cross(axis, along)
    if "diameter_mm" in args:
        r, n = float(args["diameter_mm"]) / 2, int(args.get("segments", 32))
        shape = [(r * math.cos(2 * math.pi * k / n), r * math.sin(2 * math.pi * k / n)) for k in range(n)]
    else:
        w, length = (float(v) for v in args["size_mm"])
        shape = [(-length / 2, -w / 2), (length / 2, -w / 2), (length / 2, w / 2), (-length / 2, w / 2)]
    start = tuple(c - a * through / 2 for c, a in zip(centre, axis, strict=True))
    outline = [_local(cast(Vec3, start), along, across, u, v) for u, v in shape]
    known = {p.name for p in built.parts}
    for target in args["targets"]:
        if str(target) not in known:
            raise ValueError(f"no part {target!r} built before this opening")
        built.cuts.append(
            Cut(target=str(target), outline=outline, extrude=(axis[0] * through, axis[1] * through, axis[2] * through))
        )


def _flat_plate(element: Element, args: dict[str, Any], built: Built, ctx: members.Context) -> None:
    """One flat plate cut from an outline (a flat-pattern part with its own DXF). Arguments: name, description,
    material, density_kg_m3, thickness_mm, outline_mm ([[x, y], …] in the plane through ``origin`` spanned by
    ``x_axis`` and ``y_axis``; the thickness goes towards x_axis x y_axis); optional role (default "plate") and zone
    (default: name)."""
    x_axis, y_axis = _unit(_vec(args["x_axis"])), _unit(_vec(args["y_axis"]))
    if abs(sum(a * b for a, b in zip(x_axis, y_axis, strict=True))) > 1e-6:
        raise ValueError("x_axis and y_axis must be perpendicular")
    origin, t = _vec(args["origin"]), float(args["thickness_mm"])
    flat = [_vec2(q) for q in args["outline_mm"]]
    if len(flat) < 3 or abs(_area2(flat)) < 1e-6:
        raise ValueError("the outline needs at least 3 points enclosing an area")
    n = _cross(x_axis, y_axis)
    name = str(args["name"])
    built.plates.append(
        Plate(
            name=name,
            role=str(args.get("role", "plate")),
            zone=str(args.get("zone", name)),
            outline=[_local(origin, x_axis, y_axis, u, v) for u, v in flat],
            extrude=(n[0] * t, n[1] * t, n[2] * t),
            thickness_mm=t,
            material=str(args["material"]),
            density_kg_m3=float(args["density_kg_m3"]),
            flat_pattern=True,
            description=str(args["description"]),
            sort_key=(len(built.plates), name),
        )
    )


def _member(element: Element, args: dict[str, Any], built: Built, ctx: members.Context) -> None:
    """One straight member of a catalogue section. Arguments: section (name in the record's [sections]), name,
    description, mark_prefix, length_mm, and the section plane: origin, x_axis and y_axis (the member runs along
    x_axis x y_axis); optional role (default "member"), zone (default: name), orientation of the section outline
    (``members.section_outline``; default by kind: channel "web_up", angle "leg_on_plate", H section "centred"; a
    tube or round bar is centred on the origin), and notches: [{u_mm (centre along the length: a number, a list, runs
    or fills as for holes), width_mm (along the length), outline_mm (a convex polygon [[x, y], …] in the section
    plane: the material inside it is cut away)}]."""
    section_name = str(args["section"])
    section = ctx.section(section_name)
    x_axis, y_axis = _unit(_vec(args["x_axis"])), _unit(_vec(args["y_axis"]))
    if abs(sum(a * b for a, b in zip(x_axis, y_axis, strict=True))) > 1e-6:
        raise ValueError("x_axis and y_axis must be perpendicular")
    direction = _cross(x_axis, y_axis)
    origin, length, name = _vec(args["origin"]), float(args["length_mm"]), str(args["name"])
    common: dict[str, Any] = {
        "name": name,
        "role": str(args.get("role", "member")),
        "zone": str(args.get("zone", name)),
        "section": members.bom_section(section_name, section),
        "mark_prefix": str(args["mark_prefix"]),
        "description": str(args["description"]),
        "origin": origin,
        "direction": direction,
        "length_mm": length,
    }
    if section.kind in ("tube", "round_bar"):
        if args.get("notches"):
            raise ValueError(f"{name}: notches are supported on open sections only")
        ctx.profiles.append(
            Tube(
                **common,
                outer_diameter_mm=section.depth_mm,
                wall_thickness_mm=section.web_thickness_mm,
                solid=section.kind == "round_bar",
            )
        )
        return
    default = {"channel": "web_up", "angle": "leg_on_plate", "h_section": "centred", "flat_bar": "leg_on_plate"}[
        section.kind
    ]
    outline = members.section_outline(section, str(args.get("orientation", default)))
    ctx.profiles.append(Profile(**common, outline=outline, x_axis=x_axis, y_axis=y_axis))
    for notch in args.get("notches", []):
        width, shape = float(notch["width_mm"]), [_vec2(q) for q in notch["outline_mm"]]
        if not _convex(shape):
            raise ValueError(f"{name}: a notch outline must be a convex polygon")
        for u in _positions(notch["u_mm"]):
            if not (u - width / 2 >= 0 and u + width / 2 <= length):
                raise ValueError(f"{name}: notch at {u:g} mm is not within the length {length:g} mm")
            start = u - width / 2
            built.cuts.append(
                Cut(
                    target=name,
                    outline=[
                        tuple(
                            c + d * start for c, d in zip(_local(origin, x_axis, y_axis, a, b), direction, strict=True)
                        )
                        for a, b in shape
                    ],
                    extrude=(direction[0] * width, direction[1] * width, direction[2] * width),
                )
            )


def _local(origin: Vec3, x_axis: Vec3, y_axis: Vec3, u: float, v: float) -> Vec3:
    return (
        origin[0] + x_axis[0] * u + y_axis[0] * v,
        origin[1] + x_axis[1] * u + y_axis[1] * v,
        origin[2] + x_axis[2] * u + y_axis[2] * v,
    )


def _area2(points: list[tuple[float, float]]) -> float:
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1], strict=True)) / 2


def _convex(points: list[tuple[float, float]]) -> bool:
    if len(points) < 3 or abs(_area2(points)) < 1e-9:
        return False
    turns = [
        (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        for a, b, c in zip(points, points[1:] + points[:1], points[2:] + points[:2], strict=True)
    ]
    return all(t >= -1e-9 for t in turns) or all(t <= 1e-9 for t in turns)


def _unit(v: Vec3) -> Vec3:
    n = math.sqrt(sum(c * c for c in v))
    if n == 0:
        raise ValueError("an axis must not be zero")
    return v[0] / n, v[1] / n, v[2] / n


def _host_values(host: Plate) -> dict[str, Value]:
    """The host plate's size on its flat pattern, for placement expressions: positions relative to the plate
    (``host.width_mm / 2``: centred; ``host.width_mm - 500``: 500 from the right edge) follow it when it is resized."""
    flat = face_frame(host).flat(host.outline)
    return {"host.width_mm": max(u for u, _ in flat), "host.height_mm": max(v for _, v in flat)}


def _instances(element: Element, values: dict[str, Value]) -> list[tuple[int | None, dict[str, Value]]]:
    """The element's instances: one without ``each``, else one per item of its list with ``item`` and ``i``."""
    if element.each is None:
        return [(None, values)]
    items = evaluate(element.each, values)
    if not isinstance(items, list):
        raise ValueError(f"element {element.id}: 'each' must give a list")
    return [(i, {**values, "i": i, "item": item}) for i, item in enumerate(items, start=1)]


def _numbered(value: Any, i: int) -> Any:
    """``value`` with "{i}" replaced by the instance number in every string."""
    if isinstance(value, str):
        return value.replace("{i}", str(i))
    if isinstance(value, Mapping):
        return {k: _numbered(v, i) for k, v in value.items()}
    if isinstance(value, list):
        return [_numbered(v, i) for v in value]
    return value


def _renumbered(designation: str | None, i: int) -> str | None:
    """The designation of instance ``i``: its last level counts on from its number."""
    if designation is None:
        return None
    return re.sub(r"(\d+)$", lambda m: str(int(m.group(1)) + i - 1), designation)


def _tangent_legs(legs: list[float], bends: list[float], radius: float, thickness: float) -> list[float]:
    """Straight lengths from lengths to the virtual sharp corners of the walked face: each bend sets the face back
    by its face radius x tan(angle / 2) on both sides (not defined for 180° bends)."""
    out = list(legs)
    for i, b in enumerate(bends):
        if abs(b) >= 180:
            raise ValueError(f"bend {i}: a 180° bend has no sharp corner; give tangent lengths")
        face_radius = radius + thickness if b > 0 else radius
        setback = face_radius * math.tan(math.radians(abs(b)) / 2)
        out[i] -= setback
        out[i + 1] -= setback
    if any(x <= 0 for x in out):
        raise ValueError(f"legs {legs} are too short for their bends")
    return out


def _positions(spec: Any) -> list[float]:
    """A number, a list, a run ``{start, pitch, count}``, or a fill ``{from, to, pitch}``: from ``from`` at the pitch
    as far as ``to`` (the count follows the length)."""
    if isinstance(spec, int | float):
        return [float(spec)]
    if isinstance(spec, Mapping) and "from" in spec:
        start, stop, pitch = float(spec["from"]), float(spec["to"]), float(spec["pitch"])
        if pitch <= 0:
            raise ValueError("a fill needs a positive pitch")
        return (
            [start + i * pitch for i in range(math.floor((stop - start) / pitch + 1e-9) + 1)] if stop >= start else []
        )
    if isinstance(spec, Mapping):
        return [float(spec["start"]) + i * float(spec["pitch"]) for i in range(int(spec["count"]))]
    return [x for item in spec for x in _positions(item)]


def _vec2(v: Any) -> tuple[float, float]:
    x, y = (float(c) for c in v)
    return x, y


def _vec(v: Any) -> tuple[float, float, float]:
    x, y, z = (float(c) for c in v)
    return x, y, z


def _cross(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _members(fn: Callable[[str, Mapping[str, Any], members.Context], None]) -> Capability:
    def run(element: Element, args: dict[str, Any], built: Built, ctx: members.Context) -> None:
        fn(element.id, args, ctx)

    return run


CAPABILITIES: dict[str, Capability] = {
    "shell_from_sections": _shell,
    "edge_members": _members(members.edge_members),
    "joint_strips": _members(members.joint_strips),
    "face_pattern": _members(members.face_pattern),
    "level_members": _members(members.level_members),
    "corner_members": _members(members.corner_members),
    "column_stubs": _members(members.column_stubs),
    "wall_brackets": _members(members.wall_brackets),
    "spans": _members(members.spans),
    "bent_plate": _bent_plate,
    "round_to_rectangle": _round_to_rectangle,
    "flat_plate": _flat_plate,
    "openings": _openings,
    "member": _member,
}
