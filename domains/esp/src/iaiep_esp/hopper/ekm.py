"""The hopper input set as an EKM record (ADR-0007, ADR-0008).

An adapter from the input-set format: the hopper's UUID and designations become the record's, every value becomes
a parameter with its source, the profiles become the
section catalogue, and the trough pattern adds the elements; the rule packages in ``iaiep_esp/data/rules``
derive the rest. It maps fields only and computes no geometry. Values the input set leaves to a rule (for
example a support grid given as a number of bays) are not set here, so the rule derives them.
"""

from pathlib import Path
from typing import Any

from iaiep.designation import Policy, find_policies
from iaiep.ekm.model import (
    EKM_SCHEMA_VERSION,
    Component,
    EkmRecord,
    Parameter,
    Pattern,
    Placement,
    Section,
    Status,
    derive,
)
from iaiep.rules.engine import Evaluation
from iaiep.rules.model import RulePackage, find_packages
from iaiep_esp.hopper.inputs import HopperCase

DATA = Path(__file__).parents[1] / "data"
TROUGH_PATTERN = DATA / "patterns" / "hopper-trough.toml"
LIBRARY = DATA / "library"
POLICIES = DATA / "designation-policies"
DESIGNATION_POLICY = "esp.designation-draft"


def rule_packages() -> dict[str, RulePackage]:
    return find_packages(DATA / "rules")


def designation_policies() -> dict[str, Policy]:
    return find_policies(POLICIES)


def ekm_from_case(case: HopperCase, pattern: Path = TROUGH_PATTERN) -> EkmRecord:
    params: dict[str, Parameter] = {}
    for name, field in case.parameters:
        if field is not None:
            params[name] = Parameter(
                value=field.value, unit="mm", status=Status.SPECIFIED, source=f"input set: {field.source}"
            )
    if "top_gap_mm" not in params:
        params["top_gap_mm"] = Parameter(
            value=0.0, unit="mm", status=Status.ASSUMED, source="not in the input set; no gap at the top"
        )
    m = case.material
    params["material"] = Parameter(value=f"{m.designation} {m.standard}", status=Status.SPECIFIED, source="input set")
    params["material_density_kg_m3"] = Parameter(
        value=m.density_kg_m3.value,
        unit="kg/m3",
        status=Status.SPECIFIED,
        source=f"input set: {m.density_kg_m3.source}",
    )
    criterion = case.design_basis.min_valley_angle_deg
    params["min_valley_angle_deg"] = Parameter(
        value=criterion.value,
        unit="deg",
        status=Status.SPECIFIED if criterion.approved else Status.ASSUMED,
        source=f"design basis: {criterion.source}",
    )
    basis = case.design_basis
    params["general_tolerances"] = Parameter(
        value=basis.general_tolerances.value,
        status=Status.SPECIFIED,
        source=f"design basis: {basis.general_tolerances.source}",
    )
    params["standard_notes"] = Parameter(
        value=list(basis.standard_notes.value),
        status=Status.SPECIFIED,
        source=f"design basis: {basis.standard_notes.source}",
    )
    params |= _structure(case)
    d = case.drawing
    drawing = {
        "title": d.title,
        "supplementary_title_1": d.subtitle,
        "drawing_number": d.drawing_number,
        "revision_index": d.revision,
        "date_of_issue": d.date,
        "creator": d.author,
        "responsible_department": d.department,
        "general_tolerances": basis.general_tolerances.value,
        "part_material": m.designation,
        "legal_owner_1": d.owner,
    }
    sections = {name: Section.model_validate(prof.model_dump()) for name, prof in case.profiles.items()}
    p = Pattern.load(pattern)
    return EkmRecord(
        schema_version=EKM_SCHEMA_VERSION,
        uuid=case.uuid,
        id="hopper",
        designations=case.designations,
        designation_policy=DESIGNATION_POLICY,
        domain="esp",
        data_classification=case.data_classification,
        rule_packages=p.rule_packages,
        parameters=params,
        sections=sections,
        elements=p.elements,
        components=[*p.components, *_components(case)],
        drawing=drawing,
        drawing_layout=p.drawing_layout,
    )


def _components(case: HopperCase) -> list[Component]:
    """Placed library items of the input set: their positions were chosen by a person (``specified``)."""
    return [
        Component(
            id=c.id,
            uuid=c.uuid,
            designations=c.designations,
            item=c.item,
            revision=c.revision,
            assembly="Accessories",
            placement=Placement(element="shell", part=c.panel, u_mm=c.u_mm, v_mm=c.v_mm, axis_tilt_deg=c.axis_tilt_deg),
            status="specified",
            rationale=f"input set: {c.source}",
        )
        for c in case.components
    ]


def _structure(case: HopperCase) -> dict[str, Parameter]:
    """Beams, supports, brackets, bracing and stiffener layouts of the input set as parameters."""
    out: dict[str, Parameter] = {}
    st = case.stiffening

    def put(name: str, value: Any, source: str, unit: str = "") -> None:
        out[name] = Parameter(value=value, unit=unit, status=Status.SPECIFIED, source=f"input set: {source}")

    def flag(name: str, on: bool) -> None:
        out[name] = Parameter(value=on, status=Status.SPECIFIED, source="input set: part present or not")

    for name in ("tier_beams", "top_beams", "supports", "brackets", "bracing"):
        flag(f"has_{name}", st is not None and getattr(st, name) is not None)
    flag("has_stiffeners", st is not None and bool(st.stiffeners or st.rules))
    if st is None:
        return out
    if (b := st.tier_beams) is not None:
        put("tier_beam_side_profile", b.side_profile, b.source)
        put("tier_beam_end_profile", b.end_profile, b.source)
        for kind, single, per_joint in (
            ("side", b.side_end_extension_mm, b.side_end_extensions_mm),
            ("end", b.end_end_extension_mm, b.end_end_extensions_mm),
        ):
            if per_joint is not None:
                put(f"tier_beam_{kind}_extensions_mm", per_joint, b.source, "mm")
            else:
                put(f"tier_beam_{kind}_extension_mm", single, b.source, "mm")
    if (t := st.top_beams) is not None:
        put("top_beam_side_profile", t.side_profile, t.source)
        put("top_beam_end_profile", t.end_profile, t.source)
        put("top_beam_side_extension_mm", t.side_end_extension_mm, t.source, "mm")
        put("top_beam_end_extension_mm", t.end_end_extension_mm, t.source, "mm")
        if not t.split_at_columns:
            put("top_beam_side_splits_mm", t.side_splits_mm, t.source, "mm")
        put("top_beam_end_splits_mm", t.end_splits_mm, t.source, "mm")
    if (sup := st.supports) is not None:
        if sup.grid_x_mm is not None and sup.grid_y_mm is not None:
            put("support_grid_x_mm", sup.grid_x_mm, sup.source, "mm")
            put("support_grid_y_mm", sup.grid_y_mm, sup.source, "mm")
        else:
            put("support_column_bays", sup.column_bays, sup.source)
            put("support_corner_offset_x_mm", sup.corner_offset_x_mm, sup.source, "mm")
            put("support_side_offset_y_mm", sup.side_offset_y_mm, sup.source, "mm")
        put("stub_profile", sup.stub_profile, sup.source)
        put("stub_length_mm", sup.stub_length_mm, sup.source, "mm")
        put("column_plate_top_above_top_mm", sup.column_plate_top_above_top_mm, sup.source, "mm")
        put("corner_column_plate_mm", sup.corner_column_plate_mm, sup.source, "mm")
        put("side_column_plate_mm", sup.side_column_plate_mm, sup.source, "mm")
        put("side_column_plate_outward_offset_mm", sup.side_column_plate_outward_offset_mm, sup.source, "mm")
        put("base_plate_mm", sup.base_plate_mm, sup.source, "mm")
        put("support_plate_material", sup.plate_material, sup.source)
    if (br := st.brackets) is not None:
        put("bracket_depth_mm", br.depth_mm, br.source, "mm")
        put("bracket_plates_side", [p.model_dump() for p in br.side], br.source)
        put("bracket_plates_corner", [p.model_dump() for p in br.corner], br.source)
        put("bracket_material", br.material, br.source)
    if (bc := st.bracing) is not None:
        if not bc.at_columns:
            put("bracing_x_mm", bc.x_mm, bc.source, "mm")
        struts = [
            {
                "profile": s.tube_profile,
                "division": s.joint,
                "level_offset_mm": s.level_offset_mm,
                "overhang_mm": s.overhang_mm,
                "plate_projection_mm": s.plate_projection_mm,
                "end_plate_mm": s.end_plate_mm,
            }
            for s in bc.struts
        ]
        put("bracing_struts", struts, bc.source)
        truss = bc.top_truss
        trusses = []
        if truss is not None:
            trusses.append({**truss.model_dump(exclude={"tube_profile"}), "profile": truss.tube_profile})
        put("bracing_trusses", trusses, bc.source)
        put("bracing_material", bc.material, bc.source)
    layouts: list[dict[str, Any]] = [
        {
            "kind": lay.wall,
            "tier": lay.tier,
            "bays": lay.bays_mm,
            "profiles": lay.profiles,
            "bottom_clearance_mm": lay.bottom_clearance_mm,
            "top_extension_mm": lay.top_extension_mm,
            **({"stops_mm": lay.stops_below_top_mm} if lay.stops_below_top_mm else {}),
        }
        for lay in st.stiffeners
    ]
    if (rules := st.rules) is not None:
        for rule in sorted(rules.spacing, key=lambda r: r.wall != "side"):
            spacing: dict[str, Any] = {"max_mm": rule.max_spacing_mm, "profile": rules.standard_profile}
            if rule.wall == "side" and st.supports is not None:
                spacing |= {"fixed": "=inner_column_lines_mm", "fixed_profile": rules.column_profile}
            layout: dict[str, Any] = {
                "kind": rule.wall,
                "position": rule.position,
                "spacing": spacing,
                "bottom_clearance_mm": rule.bottom_clearance_mm,
                "top_extension_mm": rule.top_extension_mm,
            }
            if rule.stop_under_brackets_mm is not None and rule.wall == "side" and rule.position == "top":
                layout["stop_below"] = {"element": "brackets", "clearance_mm": rule.stop_under_brackets_mm}
            layouts.append(layout)
        out["stiffener_layouts"] = Parameter(
            value=layouts,
            status=Status.SPECIFIED if rules.approved else Status.ASSUMED,
            source=f"input set: explicit layouts and stiffening rules ({rules.source})",
        )
    else:
        put("stiffener_layouts", layouts, "explicit stiffener layouts")
    return out


def derived_ekm(case: HopperCase) -> tuple[EkmRecord, Evaluation]:
    return derive(ekm_from_case(case), rule_packages())
