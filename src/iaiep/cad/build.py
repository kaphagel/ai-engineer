"""Plan builder: EDM elements to operation-plan parts through general capabilities (ADR-0007; spec §12.3).

Each element names a capability and gives its arguments (literal values or ``=expressions`` on the EDM
parameters). The builder evaluates the arguments and calls the capability in element order; later elements may
refer to earlier ones (for example stiffeners to the shell they stand on). It knows no equipment.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from iaiep.cad import members
from iaiep.cad.placement import place
from iaiep.cad.plan import BoughtIn, Cut, Plate, Profile, Region, Tube
from iaiep.cad.shell import Shell, Wall, inset_sections, rectangles, shell_from_sections
from iaiep.edm.library import LibraryItem
from iaiep.edm.model import Edm, Element, resolve_args
from iaiep.rules.expressions import Value, evaluate


@dataclass
class Built:
    plates: list[Plate] = field(default_factory=list)  # flat-pattern plates
    profiles: list[Profile | Tube] = field(default_factory=list)
    fittings: list[Plate] = field(default_factory=list)  # other plates
    cuts: list[Cut] = field(default_factory=list)
    regions: list[Region] = field(default_factory=list)
    bought_in: list[BoughtIn] = field(default_factory=list)
    shells: dict[str, Shell] = field(default_factory=dict)
    element_parts: dict[str, list[str]] = field(default_factory=dict)  # element ID -> part names

    @property
    def parts(self) -> list[Plate | Profile | Tube | BoughtIn]:
        return [*self.plates, *self.profiles, *self.fittings, *self.bought_in]


Capability = Callable[[Element, dict[str, Any], Built, members.Context], None]


def build(edm: Edm, library: Mapping[str, LibraryItem] | None = None) -> Built:
    """Build every element in order; right after an element, place the components (library items) on its
    plates, so that later elements can avoid them (members standing on a face are interrupted at components).
    Within each kind of part (plates, members, other plates) the parts follow the elements' ``sequence``
    (default: their order), then the components' parts; this fixes the order of the parts list."""
    values: dict[str, Value] = edm.values()
    built = Built()
    ctx = members.Context(catalogue=edm.sections, shells=built.shells)
    staged: list[tuple[int, int, list[Profile | Tube], list[Plate]]] = []
    component_profiles: list[Profile | Tube] = []
    component_fittings: list[Plate] = []
    known = {e.id for e in edm.elements}
    for c in edm.components:
        if c.placement.element not in known:
            raise ValueError(f"component {c.id}: no element {c.placement.element!r}")
    for index, element in enumerate(edm.elements):
        if element.capability not in CAPABILITIES:
            raise ValueError(f"element {element.id}: unknown capability {element.capability!r}")
        if element.when is not None and not evaluate(element.when, values):
            continue
        before = len(built.plates)
        ctx.profiles, ctx.fittings = [], []
        CAPABILITIES[element.capability](element, resolve_args(element.args, values), built, ctx)
        sequence = element.sequence if element.sequence is not None else index
        staged.append((sequence, index, ctx.profiles, ctx.fittings))
        built.element_parts[element.id] = [p.name for p in [*built.plates[before:], *ctx.profiles, *ctx.fittings]]
        plates = {p.name: p for p in built.plates[before:]}
        for c in (c for c in edm.components if c.placement.element == element.id):
            item = (library or {}).get(c.item)
            if item is None or item.revision != c.revision:
                raise ValueError(f"component {c.id}: library item {c.item} rev {c.revision} not found")
            where = c.placement
            if where.part not in plates:
                raise ValueError(f"component {c.id}: element {where.element} has no plate {where.part!r}")
            if where.face != "outer":
                raise ValueError(f"component {c.id}: only the outer face is supported")
            env = {**values, **item.values()}
            u, v = (float(resolve_args(x, env)) for x in (where.u_mm, where.v_mm))
            tilt = None if where.axis_tilt_deg is None else float(resolve_args(where.axis_tilt_deg, env))
            placed = place(c.id, item, plates[where.part], u, v, tilt)
            built.bought_in += placed.bought_in
            component_profiles += placed.tubes
            component_fittings += placed.plates
            built.cuts += placed.cuts
            built.regions += placed.regions
            if placed.zone is not None:
                ctx.component_zones.setdefault(placed.zone.host, []).append(placed.zone)
            built.element_parts[c.id] = [p.name for p in [*placed.bought_in, *placed.tubes, *placed.plates]]
    for _, _, profiles, fittings in sorted(staged, key=lambda s: (s[0], s[1])):
        built.profiles += profiles
        built.fittings += fittings
    built.profiles += component_profiles
    built.fittings += component_fittings
    return built


def _shell(element: Element, args: dict[str, Any], built: Built, ctx: members.Context) -> None:
    """Arguments: levels, sections (``rectangles`` with lengths, widths and optional centres, or ``polygons``),
    divisions, walls (edge, name, kind; plates are listed in this order), thickness_mm, joint_gap_mm,
    top_gap_mm, material, density_kg_m3, description and description_mixed (formats with {wall}, {kind},
    {Kind}, {tier}), optional role (default "panel"), name_format (default "{wall}-T{tier}") and keep_out
    ({id, inset_mm}: the inside of the shell, moved inwards, as a keep-out region)."""
    sections = args["sections"]
    if "rectangles" in sections:
        r = sections["rectangles"]
        outlines = rectangles(r["lengths"], r["widths"], r.get("centres_x"), r.get("centres_y"))
    else:
        outlines = [[(float(p[0]), float(p[1])) for p in polygon] for polygon in sections["polygons"]]
    walls = [Wall(int(w["edge"]), str(w["name"]), str(w["kind"])) for w in args["walls"]]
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
    )
    built.shells[element.id] = shell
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
    for name, planes in shell.mitres.items():
        built.cuts += [Cut(target=name, point=point, normal=normal) for point, normal in planes]
    keep_out = args.get("keep_out")
    if keep_out:
        sections = inset_sections(shell, float(keep_out["inset_mm"]))
        built.regions.append(Region(id=str(keep_out["id"]), purpose="keep_out", sections=sections))


def _member(fn: Callable[[str, Mapping[str, Any], members.Context], None]) -> Capability:
    def run(element: Element, args: dict[str, Any], built: Built, ctx: members.Context) -> None:
        fn(element.id, args, ctx)

    return run


CAPABILITIES: dict[str, Capability] = {
    "shell_from_sections": _shell,
    "edge_members": _member(members.edge_members),
    "face_pattern": _member(members.face_pattern),
    "column_stubs": _member(members.column_stubs),
    "wall_brackets": _member(members.wall_brackets),
    "spans": _member(members.spans),
}
