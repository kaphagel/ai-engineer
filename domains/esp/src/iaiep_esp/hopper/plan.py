"""Plan generator of the ESP hopper (ADR-0005 step 2): the input set becomes an operation plan for the generic
CAD worker (``iaiep.cad.plan``), with the drawing definition.

The geometry rules are in ``geometry`` (wall panels) and ``parts`` (beams, stiffeners, supports, brackets,
bracing); this module only maps their results onto general operations. ``calculation`` stays an independent
implementation that the model is checked against.
"""

import itertools
from typing import Any

from iaiep.cad.plan import (
    Cut,
    Dimension,
    DrawingDefinition,
    Plan,
    Plate,
    Profile,
    Region,
    Section,
    Tube,
    Vec3,
    View,
)
from iaiep_esp.hopper import GENERATOR_ID, GENERATOR_VERSION
from iaiep_esp.hopper import geometry as geo
from iaiep_esp.hopper import parts as hp
from iaiep_esp.hopper.inputs import DRAFT_STATUS, HopperCase
from iaiep_esp.hopper.rules import resolve

INSIDE_TOLERANCE_MM = 5.0  # tier beams legitimately touch the bulk material through the panel gaps
UP: Vec3 = (0.0, 0.0, 1.0)


def stiffening_job(case: HopperCase) -> dict[str, Any] | None:
    """The resolved stiffening in the form ``parts.Stiffening.from_job`` reads."""
    st = case.stiffening
    if st is None:
        return None
    return {
        "profiles": {name: p.model_dump(exclude={"source"}) for name, p in case.profiles.items()},
        "tier_beams": st.tier_beams.model_dump(exclude={"source"}) if st.tier_beams else None,
        "top_beams": st.top_beams.model_dump(exclude={"source"}) if st.top_beams else None,
        "supports": st.supports.model_dump(exclude={"source"}) if st.supports else None,
        "brackets": st.brackets.model_dump(exclude={"source"}) if st.brackets else None,
        "bracing": st.bracing.model_dump(exclude={"source"}) if st.bracing else None,
        "stiffeners": [layout.model_dump(exclude={"source"}) for layout in st.stiffeners],
    }


def geometry_inputs(case: HopperCase) -> tuple[geo.HopperSpec, hp.Stiffening]:
    case = resolve(case)
    return geo.HopperSpec.from_parameters(case.parameters.values()), hp.Stiffening.from_job(stiffening_job(case))


def derived(case: HopperCase) -> dict[str, float]:
    """Values of the inner surface from the plan geometry (not measured on the model)."""
    shape = geo.inner_shape(geometry_inputs(case)[0])
    return {
        "valley_angle_deg": shape.valley_angle_deg(),
        "side_wall_slope_deg": shape.side_wall_slope_deg(),
        "end_wall_slope_deg": shape.end_wall_slope_deg(),
        "capacity_m3": shape.capacity_m3(),
    }


def _section(s: hp.Section) -> Section:
    return Section(name=s.name, designation=s.designation, material=s.material, mass_per_m_kg=s.mass_per_m)


def _zone_label(panel: str) -> str | None:
    if panel == hp.BRACING_PANEL:
        return None
    wall, tier = panel.split("-T")
    return f"{hp.wall_kind(wall)} wall tier {int(tier.split('-')[0])}"


def build_plan(case: HopperCase) -> Plan:
    case = resolve(case)
    spec, stiffening = geometry_inputs(case)
    material = f"{case.material.designation} {case.material.standard}"
    density = case.material.density_kg_m3.value
    t = spec.plate_thickness
    panels = geo.panels(spec)

    plates: list[Plate] = []
    for panel in panels:
        kind = hp.wall_kind(panel.wall)
        plates.append(
            Plate(
                name=panel.name,
                role="panel",
                zone=panel.name,
                outline=list(panel.points),
                extrude=(panel.normal[0] * t, panel.normal[1] * t, panel.normal[2] * t),
                thickness_mm=t,
                material=material,
                density_kg_m3=density,
                flat_pattern=True,
                description=f"{kind.capitalize()} wall panel, tier {panel.tier}",
                description_mixed=f"Wall panel, tier {panel.tier}",
                sort_key=(panel.tier, panel.wall),
            )
        )
    cuts = [
        Cut(target=name, point=point, normal=normal)
        for name, planes in geo.mitre_cuts(spec, panels).items()
        for point, normal in planes
    ]

    profiles: list[Profile | Tube] = []
    for role, prefix, text, beams in (
        ("beam", "B", "Tier beam", hp.tier_beams(spec, panels, stiffening)),
        ("top_beam", "T", "Top beam", hp.top_beams(spec, panels, stiffening)),
    ):
        profiles += [
            Profile(
                name=b.name,
                role=role,
                zone=b.panel,
                section=_section(b.section),
                mark_prefix=prefix,
                description=text,
                zone_label=_zone_label(b.panel),
                outline=hp.beam_section(b),
                origin=b.origin,
                x_axis=b.outward,
                y_axis=UP,
                direction=b.along,
                length_mm=b.length,
            )
            for b in beams
        ]
    profiles += [
        Profile(
            name=s.name,
            role="stiffener",
            zone=s.panel,
            section=_section(s.section),
            mark_prefix="S",
            description="Stiffener",
            zone_label=_zone_label(s.panel),
            outline=hp.stiffener_section(s),
            origin=s.origin,
            x_axis=s.across,
            y_axis=s.normal,
            direction=s.along,
            length_mm=s.length,
        )
        for s in hp.stiffeners(spec, panels, stiffening)
    ]
    stubs, boxes = hp.supports(spec, panels, stiffening)
    profiles += [
        Profile(
            name=s.name,
            role="stub",
            zone=s.panel,
            section=_section(s.section),
            mark_prefix="C",
            description="Column stub",
            zone_label=_zone_label(s.panel),
            outline=hp.h_section(s.section),
            origin=s.origin,
            x_axis=(1.0, 0.0, 0.0),
            y_axis=(0.0, 1.0, 0.0),
            direction=s.along,
            length_mm=s.length,
        )
        for s in stubs
    ]
    tubes, bracing_plates = hp.bracing(spec, stiffening)
    profiles += [
        Tube(
            name=tube.name,
            role="bracing",
            zone=tube.panel,
            inside_allowed=True,
            section=_section(tube.section),
            mark_prefix="R",
            description="Bracing tube",
            origin=tube.origin,
            direction=tube.along,
            length_mm=tube.length,
            outer_diameter_mm=tube.section.depth,
            wall_thickness_mm=tube.section.web_thickness,
        )
        for tube in tubes
    ]

    fittings: list[Plate] = []
    for box in boxes:
        (cx, cy, z), (sx, sy, bt) = box.centre, box.size
        x0, y0 = cx - sx / 2, cy - sy / 2
        fittings.append(
            Plate(
                name=box.name,
                role=box.kind,
                zone=box.panel,
                outline=[(x0, y0, z), (x0 + sx, y0, z), (x0 + sx, y0 + sy, z), (x0, y0 + sy, z)],
                extrude=(0.0, 0.0, bt),
                thickness_mm=bt,
                material=box.material,
                density_kg_m3=density,
                description=f"{box.kind.capitalize()} at support",
                bom_size_mm=box.size,
            )
        )
    for slab in [*hp.brackets(spec, panels, stiffening), *bracing_plates]:
        where = {"bracket plate": " of support bracket", "bracing plate": ""}[slab.kind]
        fittings.append(
            Plate(
                name=slab.name,
                role=slab.kind,
                zone=slab.panel,
                inside_allowed=slab.panel == hp.BRACING_PANEL,
                outline=list(slab.outline),
                extrude=slab.extrude,
                thickness_mm=slab.thickness,
                material=slab.material,
                density_kg_m3=density,
                description=f"{slab.kind.capitalize()}{where}",
                bom_size_mm=(*slab.plate_size, slab.thickness),
            )
        )

    # As in the parts list: every material other than the flat-pattern plates' material.
    other_materials = sorted({p.section.material for p in profiles} | {f.material for f in fittings})
    return Plan(
        generator={"id": GENERATOR_ID, "version": GENERATOR_VERSION},
        name="hopper",
        parts=[*plates, *profiles, *fittings],
        cuts=cuts,
        regions=[_keep_out(spec)],
        drawing=_drawing(case, spec, stiffening, other_materials),
        record={name: str(value) for name, value in case.parameters.values().items()},
    )


def _keep_out(spec: geo.HopperSpec) -> Region:
    """The space the bulk material fills: the inner plate surfaces moved inwards by the tolerance."""
    shape = geo.inner_shape(spec)
    hv, h = shape.end_wall_vertical_height, shape.height

    def rectangle(z: float) -> list[Vec3]:
        lx, ly = shape.half_length(z) - INSIDE_TOLERANCE_MM, shape.half_width(z) - INSIDE_TOLERANCE_MM
        return [(-lx, -ly, z), (lx, -ly, z), (lx, ly, z), (-lx, ly, z)]

    levels = [0.0, *([hv] if 0 < hv < h else []), h]
    return Region(id="bulk", purpose="keep_out", sections=[rectangle(z) for z in levels])


def _drawing(
    case: HopperCase, spec: geo.HopperSpec, stiffening: hp.Stiffening, other_materials: list[str]
) -> DrawingDefinition:
    d = case.drawing
    shape = geo.inner_shape(spec)
    lt, wt = shape.top_length / 2, shape.top_width / 2
    ls, ws = shape.slot_length / 2, shape.slot_width / 2
    h, hv = spec.height, spec.end_wall_vertical_height

    def dim(name: str, kind: str, view: str, a: Vec3, b: Vec3, expected: float, row: int, side: int = 1) -> Dimension:
        return Dimension.model_validate(
            {
                "name": name,
                "kind": kind,
                "view": view,
                "a": a,
                "b": b,
                "expected_mm": expected,
                "row": row,
                "side": side,
            }
        )

    dims = [
        dim("top_length_inside", "DistanceX", "top", (-lt, wt, h), (lt, wt, h), 2 * lt, 0),
        dim("top_width_inside", "DistanceY", "top", (lt, -wt, h), (lt, wt, h), 2 * wt, 0),
        dim("slot_length_inside", "DistanceX", "top", (-ls, -ws, 0), (ls, -ws, 0), 2 * ls, 0, -1),
        dim("slot_width_inside", "DistanceY", "top", (-ls, -ws, 0), (-ls, ws, 0), 2 * ws, 0, -1),
        dim("height", "DistanceY", "front", (ls, -ws, 0), (lt, -wt, h), h, 1),
    ]
    if hv > 0:
        dims.append(
            dim("end_wall_vertical_height", "DistanceY", "front", (ls, -ws, 0), (ls, -shape.half_width(hv), hv), hv, 0)
        )
    z = 0.0
    for tier, tier_height in enumerate(spec.tier_heights, start=1):
        a, b = (0.0, -shape.half_width(z), z), (0.0, -shape.half_width(z + tier_height), z + tier_height)
        dims.append(dim(f"tier_{tier}_height", "DistanceY", "side", a, b, tier_height, 0))
        z += tier_height
    sup = stiffening.supports
    if sup is not None:
        level = spec.height + sup.top_above_hopper_top
        gx, (y0, y1) = sup.grid_x, sup.grid_y
        for k, (xa, xb) in enumerate(itertools.pairwise(gx), start=1):
            dims.append(dim(f"support_bay_{k}", "DistanceX", "top", (xa, y1, level), (xb, y1, level), xb - xa, 1))
        dims.append(
            dim("support_grid_length", "DistanceX", "top", (gx[0], y1, level), (gx[-1], y1, level), gx[-1] - gx[0], 2)
        )
        dims.append(dim("support_grid_width", "DistanceY", "top", (gx[-1], y0, level), (gx[-1], y1, level), y1 - y0, 1))

    return DrawingDefinition(
        title_block={
            "title": d.title,
            "supplementary_title_1": d.subtitle,
            "supplementary_title_2": f"Generator {GENERATOR_ID} {GENERATOR_VERSION}",
            "drawing_number": d.drawing_number,
            "revision_index": d.revision,
            "date_of_issue": d.date,
            "document_status": DRAFT_STATUS,
            "document_type": "Weldment drawing",
            "creator": d.author,
            "approval_person": "-",
            "responsible_department": d.department,
            "general_tolerances": case.design_basis.general_tolerances.value,
            "part_material": case.material.designation,
            "language_code": "EN",
            "sheet_number": "1/1",
            "legal_owner_1": d.owner,
            "legal_owner_2": "",
            "legal_owner_3": "",
            "legal_owner_4": "",
        },
        status=DRAFT_STATUS,
        views=[
            View(name="front", direction=(0, -1, 0), x_direction=(1, 0, 0)),
            View(name="top", direction=(0, 0, 1), x_direction=(1, 0, 0)),
            View(name="side", direction=(-1, 0, 0), x_direction=(0, -1, 0)),
            View(name="iso", direction=(1, -1, 1), x_direction=(1, 1, 0)),
        ],
        dimensions=dims,
        notes=_notes(case, spec, shape, other_materials),
    )


def _notes(case: HopperCase, spec: geo.HopperSpec, shape: geo.InnerShape, other_materials: list[str]) -> list[str]:
    m = case.material
    notes = [
        "NOTES",
        "1. DIMENSIONS IN mm. INSIDE DIMENSIONS ON THE INNER PLATE SURFACE.",
        f"2. PLATES T={spec.plate_thickness:g} {m.designation} {m.standard}.",
        f"3. GENERAL TOLERANCES: {case.design_basis.general_tolerances.value}.",
        f"4. GAP BETWEEN PANEL PLATES {spec.panel_gap:g} mm.",
        f"5. VALLEY ANGLE {round(shape.valley_angle_deg(), 4):.1f}°, WALL SLOPES "
        f"{round(shape.side_wall_slope_deg(), 4):.1f}° (SIDE) / {round(shape.end_wall_slope_deg(), 4):.1f}° (END).",
        f"6. CAPACITY {round(shape.capacity_m3(), 4):.1f} m³.",
    ]
    if other_materials:
        notes.append(f"{len(notes)}. PROFILES {', '.join(other_materials)}; MASS FROM CATALOGUE kg/m.")
    notes.append(f"{len(notes)}. SUPPORT BRACKETS SIMPLIFIED. CORNER JOINTS, COPES AND WELDS NOT SHOWN.")
    # Standard notes come from the design basis (spec §12.8); never chosen by the generator.
    notes += [f"{len(notes) + i}. {text}" for i, text in enumerate(case.design_basis.standard_notes.value)]
    return notes
