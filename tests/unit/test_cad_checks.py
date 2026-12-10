"""General checks (ADR-0007 step 3, ADR-0008): a model that matches its plan passes; a wrong model, an unapproved rule,
an assumed input or a draft designation policy is never reported as a plain pass; parts carry persistent identities."""

import copy
import uuid
from pathlib import Path
from typing import Any

import pytest
from pypdf import PdfReader, PdfWriter

from iaiep.cad import plan_geometry as pg
from iaiep.cad.build import build
from iaiep.cad.checks import (
    assembly_checks,
    bom_checks,
    designation_check,
    dxf_checks,
    model_checks,
    pdf_checks,
    register_checks,
    rule_checks,
)
from iaiep.cad.cli import build_plan
from iaiep.cad.members import distribute
from iaiep.cad.plan import Assembly, BentPlate, DrawingDefinition, Plan, Plate, Section, Tube, letters
from iaiep.cad.register import drawing_register
from iaiep.cad.worker import merge_sheets
from iaiep.checks import CheckStatus
from iaiep.designation import find_policies
from iaiep.ekm.content import Content
from iaiep.ekm.library import find_items
from iaiep.ekm.model import EkmRecord, Parameter, Status, derive, part_uuid
from iaiep.rules.model import find_packages

ESP = Path(__file__).parents[2] / "domains" / "esp"
CASING = ESP / "examples" / "casing_wall_synthetic.toml"
RULES = ESP / "src" / "iaiep_esp" / "data" / "rules"
LIBRARY = ESP / "src" / "iaiep_esp" / "data" / "library"
POLICIES = ESP / "src" / "iaiep_esp" / "data" / "designation-policies"
DESIGN_BASIS = ESP / "src" / "iaiep_esp" / "data" / "design-basis"


@pytest.fixture(scope="module")
def casing() -> tuple[EkmRecord, Any, Plan]:
    content = Content.load(rules=[RULES], bases=[DESIGN_BASIS])
    ekm, evaluation = derive(content.with_design_basis(EkmRecord.load(CASING)), content.packages)
    built = build(ekm, find_items(LIBRARY))
    return ekm, evaluation, build_plan(ekm, built)


def measured_as_planned(plan: Plan) -> tuple[dict[str, Any], list[list[Any]]]:
    """Measurements as the worker reports them for a model that is exactly the plan."""
    panels, signature = {}, []
    for p in plan.parts:
        signature.append([p.name, pg.volume(p, plan.cuts), 0.0, list(pg.box(p))])
        if isinstance(p, Plate) and p.flat_pattern:
            contour = pg.flat_contour(p.outline, p.extrude)
            size, area = list(pg.flat_size(contour)), pg.polygon_area(contour) / 1e6
            panels[p.name] = {"flat_size_mm": size, "flat_area_m2": area}
    openings: dict[str, list[dict[str, Any]]] = {}
    plates = {p.name: p for p in plan.parts if isinstance(p, Plate)}
    for c in plan.cuts:
        if c.outline is not None:  # doors: cut square to the plate, so the outline is the opening
            size = list(pg.flat_size(pg.flat_contour(c.outline, plates[c.target].extrude)))
            openings.setdefault(c.target, []).append({"size_mm": size})
    names = {p.name for p in plan.parts if not (isinstance(p, Plate) and p.flat_pattern)}
    m = {
        "solids_valid": True,
        "interferences": [],
        "inside_hopper": [],
        "panels": panels,
        "profiles": {name: {} for name in names},
        "fittings": {},
        "bought_in": {},
        "openings": openings,
    }
    return m, signature


def failed(results: list[Any]) -> list[str]:
    return [r.id for r in results if r.status is CheckStatus.FAIL]


def test_a_model_that_matches_its_plan_passes(casing: tuple[EkmRecord, Any, Plan]) -> None:
    _, _, plan = casing
    m, signature = measured_as_planned(plan)
    assert failed(model_checks(plan, m, signature)) == []


def test_an_instrument_rod_must_be_protected_by_a_shield(casing: tuple[EkmRecord, Any, Plan]) -> None:
    _, _, plan = casing
    rod = Tube(
        name="level-rod",
        role="instrument rod",
        zone="SideLeft-T2",
        inside_allowed=True,
        section=Section(
            name="level-rod-section",
            designation="ROD D20",
            material="S235",
            mass_per_m_kg=2.47,
        ),
        mark_prefix="R",
        description="Instrument sensing rod",
        origin=(0, 0, 100),
        direction=(0, 1, 0),
        length_mm=300,
        outer_diameter_mm=20,
        wall_thickness_mm=20,
        solid=True,
        uuid=uuid.uuid4(),
    )
    shield = Plate(
        name="level-shield",
        role="shield plate",
        zone="SideLeft-T2",
        inside_allowed=True,
        outline=[(-100, 0, 100), (100, 0, 100), (100, 300, 100), (-100, 300, 100)],
        extrude=(0, 0, 4),
        thickness_mm=4,
        material="S235",
        density_kg_m3=7850,
        description="Protective cover plate",
        bom_size_mm=(300, 200, 4),
        uuid=uuid.uuid4(),
    )
    protected = Plan.model_validate(
        {**plan.model_dump(), "parts": [*plan.model_dump()["parts"], rod.model_dump(), shield.model_dump()]}
    )
    assert "model.instrument_rod_protected" not in failed(
        model_checks(protected, measured_as_planned(protected)[0], [])
    )
    unprotected = protected.model_copy(update={"parts": [p for p in protected.parts if p.name != "level-shield"]})
    assert "model.instrument_rod_protected" in failed(
        model_checks(unprotected, measured_as_planned(unprotected)[0], [])
    )


def test_a_moved_stiffener_a_wrong_plate_or_a_missing_part_fails(casing: tuple[EkmRecord, Any, Plan]) -> None:
    _, _, plan = casing
    m, signature = measured_as_planned(plan)
    moved = copy.deepcopy(signature)
    row = next(r for r in moved if r[0].startswith("Stiff-"))
    row[3][0] += 2.0
    assert failed(model_checks(plan, m, moved)) == ["model.stiffener"]

    wrong = copy.deepcopy(m)
    first = next(iter(wrong["panels"]))
    wrong["panels"][first]["flat_size_mm"][1] += 1.0
    assert failed(model_checks(plan, wrong, signature)) == ["model.plates"]

    missing = copy.deepcopy(m)
    missing["profiles"].pop(next(iter(missing["profiles"])))
    assert "model.part_set" in failed(model_checks(plan, missing, signature))


def test_unapproved_rules_and_assumed_inputs_are_never_a_plain_pass(casing: tuple[EkmRecord, Any, Plan]) -> None:
    ekm, evaluation, _ = casing
    results = {r.id: r for r in rule_checks(ekm, evaluation, find_packages(RULES))}
    assert results["rule.door-sill-height@0.2.0"].unapproved
    assert results["design.assumed_values"].unapproved  # the stiffener layouts
    assert results["design.structural_sizing"].status is CheckStatus.NOT_RUN
    assert "NOT SIZED" in results["design.structural_sizing"].detail

    low = ekm.model_copy(
        update={
            "parameters": {
                **ekm.parameters,
                "door_sill_above_row_mm": Parameter(value=100, unit="mm", status=Status.SELECTED, rationale="test"),
            }
        }
    )
    packages = find_packages(RULES)
    low, low_evaluation = derive(low, packages)
    assert "rule.door-sill-height@0.2.0" in failed(rule_checks(low, low_evaluation, packages))


def test_a_constraint_is_checked_again_on_the_measured_value(casing: tuple[EkmRecord, Any, Plan]) -> None:
    ekm, evaluation, _ = casing
    results = rule_checks(ekm, evaluation, find_packages(RULES), measured={"door_sill_above_row_mm": 250.0})
    assert "rule.door-sill-height@0.2.0.measured" in failed(results)


def test_distribute_puts_members_on_the_fixed_lines_and_even_bays_between() -> None:
    positions = distribute(4000, [-1500, 1500], 1000)
    assert [x for x, on_line in positions if on_line] == [-1500, 1500]
    xs = [x for x, _ in positions]
    assert xs == pytest.approx([-3166.667, -2333.333, -1500, -500, 500, 1500, 2333.333, 3166.667], abs=1e-3)


def test_parts_carry_the_identity_and_designation_of_their_owner(casing: tuple[EkmRecord, Any, Plan]) -> None:
    ekm, _, plan = casing
    door = next(c for c in ekm.components if c.id == "door_side")
    owner = uuid.uuid5(ekm.uuid, "component:door_side")
    parts = {p.name: p for p in plan.parts}
    assert parts["door_side"].uuid == part_uuid(owner, "")
    assert parts["door_side"].reference_designation == "-CS1-DR1"
    assert parts["CasingSideRight-R1"].reference_designation == "-CS1-WL1"
    assert build_plan(ekm, build(ekm, find_items(LIBRARY))).parts == plan.parts  # repeatable (F-6)

    renamed = door.model_copy(update={"id": "door_inlet", "uuid": owner})
    others = [c for c in ekm.components if c.id != "door_side"]
    again = build(ekm.model_copy(update={"components": [renamed, *others]}), find_items(LIBRARY))
    assert {p.uuid for p in again.parts if p.name == "door_inlet"} == {parts["door_side"].uuid}


def test_every_part_uuid_must_be_listed_in_the_bom(casing: tuple[EkmRecord, Any, Plan]) -> None:
    _, _, plan = casing
    uuids = [str(p.uuid) for p in plan.parts]
    bom: list[dict[str, Any]] = [{"kind": "x", "quantity": 0, "total_mass_kg": 0, "part_uuids": uuids}]
    assert "bom.identities" not in failed(bom_checks(plan, bom))
    bom[0]["part_uuids"] = uuids[1:]
    assert "bom.identities" in failed(bom_checks(plan, bom))


def test_designations_are_checked_against_the_draft_policy(casing: tuple[EkmRecord, Any, Plan]) -> None:
    ekm, _, _ = casing
    policies = find_policies(POLICIES)
    assert designation_check(ekm, policies).unapproved
    unknown = ekm.model_copy(update={"designations": {"product": "-ZZ1"}})
    assert designation_check(unknown, policies).status is CheckStatus.FAIL
    assert designation_check(ekm, {}).status is CheckStatus.FAIL
    with pytest.raises(ValueError, match="letter code and number"):
        EkmRecord.model_validate({**ekm.model_dump(), "designations": {"product": "-CS"}})


def test_the_overview_parts_list_must_group_exactly_the_planned_sub_assemblies(
    casing: tuple[EkmRecord, Any, Plan],
) -> None:
    _, _, plan = casing
    bom = [
        {"mark": p.name, "parts": [p.name], "unit_mass_kg": 2.0, "total_mass_kg": 2.0, "quantity": 1}
        for p in plan.parts
    ]
    walls = [p.name for p in plan.parts if p.assembly == "Casing-walls"]
    loose = [p.name for p in plan.parts if p.assembly is None]
    assert [a.id for a in plan.assemblies] == ["Casing-walls"] and loose == ["door_side", "door_end"]
    listed: dict[str, Any] = {
        "items": [
            {
                "mark": "A1",
                "assemblies": ["Casing-walls"],
                "quantity": 1,
                "parts": [{"mark": n, "quantity": 1} for n in walls],
                "unit_mass_kg": 2.0 * len(walls),
                "total_mass_kg": 2.0 * len(walls),
            }
        ],
        "loose": [{"mark": n, "quantity": 1, "total_mass_kg": 2.0} for n in loose],
    }
    assert failed(assembly_checks(plan, bom, listed)) == []
    wrong = copy.deepcopy(listed)
    wrong["items"][0]["parts"].pop()  # a wall part neither in the sub-assembly nor loose
    wrong["items"][0]["unit_mass_kg"] -= 2.0
    assert failed(assembly_checks(plan, bom, wrong)) == ["bom.assemblies", "bom.assemblies_mass"]


def test_a_bought_in_item_is_never_welded_into_a_sub_assembly(casing: tuple[EkmRecord, Any, Plan]) -> None:
    _, _, plan = casing
    parts = [p.model_copy(update={"assembly": "Casing-walls"}) if p.name == "door_side" else p for p in plan.parts]
    with pytest.raises(ValueError, match="door_side is delivered loose"):
        Plan.model_validate({**plan.model_dump(), "parts": [p.model_dump() for p in parts]})


def nested(plan: Plan) -> Plan:
    """The casing with its walls welded into one outer sub-assembly that has no parts of its own."""
    outer = Assembly(id="Casing", uuid=uuid.uuid4(), description="Casing")
    walls = plan.assemblies[0].model_copy(update={"parent": "Casing"})
    return plan.model_copy(update={"assemblies": [outer, walls]})


def test_a_sub_assembly_must_nest_in_a_planned_parent_and_never_in_itself(casing: tuple[EkmRecord, Any, Plan]) -> None:
    _, _, plan = casing
    data = nested(plan).model_dump()
    Plan.model_validate(data)
    data["assemblies"][1]["parent"] = "Roof"
    with pytest.raises(ValueError, match="Casing-walls: no parent 'Roof'"):
        Plan.model_validate(data)
    data["assemblies"][1]["parent"] = "Casing"
    data["assemblies"][0]["parent"] = "Casing-walls"
    with pytest.raises(ValueError, match="Casing contains itself"):
        Plan.model_validate(data)


def listed_nested(plan: Plan) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """BOM (one mark per part, 2 kg each) and the worker's items for the nested casing."""
    bom = [
        {"mark": p.name, "parts": [p.name], "unit_mass_kg": 2.0, "total_mass_kg": 2.0, "quantity": 1, "kind": "fitting"}
        | {"description": p.name, "section": "-"}
        for p in plan.parts
    ]
    walls = [p.name for p in plan.parts if p.assembly == "Casing-walls"]
    mass = 2.0 * len(walls)
    item = {"quantity": 1, "unit_mass_kg": mass, "total_mass_kg": mass}
    listed = {
        "items": [
            item
            | {
                "mark": "A1",
                "description": "Casing",
                "drawing_number": "D-A1",
                "assemblies": ["Casing"],
                "assembly_uuids": [str(plan.assemblies[0].uuid)],
                "top_level_quantity": 1,
                "parts": [],
                "children": [{"mark": "A2", "quantity": 1}],
            },
            item
            | {
                "mark": "A2",
                "description": "Casing walls",
                "drawing_number": "D-A2",
                "assemblies": ["Casing-walls"],
                "assembly_uuids": [str(plan.assemblies[1].uuid)],
                "top_level_quantity": 0,
                "parts": [{"mark": n, "quantity": 1} for n in walls],
                "children": [],
            },
        ],
        "loose": [{"mark": p.name, "quantity": 1, "total_mass_kg": 2.0} for p in plan.parts if p.assembly is None],
    }
    return bom, listed


def test_nested_sub_assemblies_are_grouped_with_their_children_and_counted_once(
    casing: tuple[EkmRecord, Any, Plan],
) -> None:
    plan = nested(casing[2])
    bom, listed = listed_nested(plan)
    assert failed(assembly_checks(plan, bom, listed)) == []
    wrong = copy.deepcopy(listed)
    wrong["items"][0]["children"] = []  # the walls neither nested nor on the general arrangement
    wrong["items"][1]["top_level_quantity"] = 1
    assert failed(assembly_checks(plan, bom, wrong)) == ["bom.assemblies"]


def drawings_for(plan: Plan, listed: dict[str, Any]) -> list[dict[str, Any]]:
    ga = plan.drawing.title_block["drawing_number"]
    return [
        {"number": ga, "revision": "A", "kind": "general_arrangement", "title": "Casing", "scope": "record"}
        | {"assemblies": [], "page": "Drawing", "pdf": "ga.pdf", "sheet": "A1", "scale": "1:20"}
        | {"parts_list": ["D-A1", "-", "-"]},
        *[
            {"number": a["drawing_number"], "revision": "A", "kind": "assembly", "title": a["description"]}
            | {"scope": a["assemblies"][0], "assemblies": a["assemblies"], "page": f"{a['mark']}_Drawing"}
            | {"pdf": f"{a['mark']}.pdf", "sheet": "A3", "scale": "1:20"}
            | {"parts_list": [listed["items"][int(c["mark"][1:]) - 1]["drawing_number"] for c in a["children"]]}
            for a in listed["items"]
        ],
    ]


def test_every_sub_assembly_has_one_drawing_whose_parts_list_shows_its_direct_children(
    casing: tuple[EkmRecord, Any, Plan], tmp_path: Path
) -> None:
    plan = nested(casing[2])
    _, listed = listed_nested(plan)
    drawings = drawings_for(plan, listed)
    for d in drawings:
        (tmp_path / d["pdf"]).write_bytes(b"%PDF")
    assert failed(register_checks(plan, listed, drawings, tmp_path)) == []
    wrong = copy.deepcopy(drawings)
    wrong[0]["parts_list"].append("D-A2")  # a nested sub-assembly on the general arrangement
    wrong[2]["assemblies"] = []  # the walls in no drawing
    assert failed(register_checks(plan, listed, wrong, tmp_path)) == ["drawing.register", "drawing.parts_lists"]


def test_a_sub_assembly_with_its_own_drawing_number_is_drawn_elsewhere(
    casing: tuple[EkmRecord, Any, Plan], tmp_path: Path
) -> None:
    """ADR-0022: a subsystem in a system's arrangement keeps its own drawing; with everything nested in it, it is in
    none of the arrangement's drawings, and the general arrangement's parts list shows its number."""
    plan = nested(casing[2])
    outer = next(a for a in plan.assemblies if a.parent is None)
    plan = plan.model_copy(
        update={
            "assemblies": [
                a.model_copy(update={"drawing_number": "SUB-1"}) if a is outer else a for a in plan.assemblies
            ]
        }
    )
    _, listed = listed_nested(plan)
    for item in listed["items"]:
        if outer.id in item["assemblies"]:
            item["drawing_number"] = "SUB-1"
    ga = drawings_for(plan, listed)[0] | {"parts_list": ["SUB-1", "-", "-"]}
    (tmp_path / ga["pdf"]).write_bytes(b"%PDF")
    assert failed(register_checks(plan, listed, [ga], tmp_path)) == []
    drawn_again = [ga, *drawings_for(plan, listed)[1:]]  # the subsystem's sub-assemblies drawn here as well
    for d in drawn_again:
        (tmp_path / d["pdf"]).write_bytes(b"%PDF")
    assert failed(register_checks(plan, listed, drawn_again, tmp_path)) == ["drawing.register"]


def test_the_delivery_list_holds_the_delivered_pieces_and_each_drawing_its_part_uuids(
    casing: tuple[EkmRecord, Any, Plan],
) -> None:
    ekm, _, plan = casing
    plan = nested(plan)
    bom, listed = listed_nested(plan)
    result = {"assemblies": listed, "bom": bom, "drawings": drawings_for(plan, listed)}
    register = drawing_register(ekm, plan, result, {"ga.pdf": "x", "casing.step": "y"})
    assert [d["reference"] for d in register["delivery_list"]] == ["D-A1", "-", "-"]  # the casing and two doors
    assert register["sub_drawing_list"] == [
        {"number": "D-A2", "description": "Casing walls", "quantity": 1, "assembly_of": "D-A1"}
    ]
    ga, outer, walls = register["drawings"]
    assert ga["scope"]["uuids"] == [str(ekm.uuid)] and len(ga["part_uuids"]) == len(plan.parts)
    assert outer["part_uuids"] == walls["part_uuids"] and len(walls["part_uuids"]) == len(plan.parts) - 2
    assert register["other_documents"] == [{"file": "casing.step", "kind": "3D model (STEP AP242)", "sha256": "y"}]


def test_view_letters_skip_i_o_and_q() -> None:
    assert "".join(letters(10)) == "ABCDEFGHJK"
    assert letters(25)[-3:] == ["Z", "AA", "AB"] and not {"I", "O", "Q"} & set(letters(23))


def test_a_section_must_be_cut_across_its_main_view_at_a_preferred_scale(casing: tuple[EkmRecord, Any, Plan]) -> None:
    drawing = casing[2].drawing.model_dump()
    section = {"letter": "A", "view": "front", "point": (0, 0, 0), "normal": (1, 0, 0), "x_direction": (0, 1, 0)}
    detail = {"letter": "B", "view": "A", "centre": (0, 0, 0), "radius_mm": 100, "scale_denominator": 5}
    DrawingDefinition.model_validate({**drawing, "sections": [section], "details": [detail]})
    along = {**section, "normal": (0, -1, 0), "x_direction": (1, 0, 0)}  # the front view's own direction
    with pytest.raises(ValueError, match="perpendicular to the front view direction"):
        DrawingDefinition.model_validate({**drawing, "sections": [along]})
    with pytest.raises(ValueError, match="1:25 is not a preferred scale"):
        DrawingDefinition.model_validate({**drawing, "sections": [{**section, "scale_denominator": 25}]})
    with pytest.raises(ValueError, match="detail B: no main view or section 'C'"):
        DrawingDefinition.model_validate({**drawing, "sections": [section], "details": [{**detail, "view": "C"}]})


def _pdf(path: Path, texts: list[str]) -> None:
    """A PDF with one page per text, written as a small text content stream."""
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    for text in texts:
        page = writer.add_blank_page(width=200, height=100)
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
        )
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 6 Tf 5 50 Td ({text}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(stream)
    with path.open("wb") as fh:
        writer.write(fh)


def test_the_sheets_of_a_drawing_are_merged_in_order_and_checked(
    casing: tuple[EkmRecord, Any, Plan], tmp_path: Path
) -> None:
    _, _, plan = casing
    drawing = DrawingDefinition.model_validate(
        {
            **plan.drawing.model_dump(),
            "sections": [
                {"letter": "A", "view": "front", "point": (0, 0, 0), "normal": (1, 0, 0), "x_direction": (0, 1, 0)}
            ],
        }
    )
    plan = plan.model_copy(update={"drawing": drawing})
    marked = "DRAFT - NOT FOR FABRICATION"
    _pdf(tmp_path / "ga.sheet1.pdf", [f"{marked} " + " ".join(f"{d.expected_mm:.0f}" for d in plan.drawing.dimensions)])
    _pdf(tmp_path / "ga.sheet2.pdf", [f"{marked} SECTION A-A SCALE 1:20"])
    result = {"drawings": [{"pdf": "ga.pdf", "sheets": [{"pdf": "ga.sheet1.pdf"}, {"pdf": "ga.sheet2.pdf"}]}]}
    merge_sheets(result, tmp_path)
    assert len(PdfReader(tmp_path / "ga.pdf").pages) == 2 and not list(tmp_path.glob("*.sheet*.pdf"))
    assert failed(pdf_checks(plan, [(tmp_path / "ga.pdf", 2)], "1:20")) == []
    assert failed(pdf_checks(plan, [(tmp_path / "ga.pdf", 2)], "1:50")) == ["pdf.views"]  # labelled at another scale
    assert failed(pdf_checks(plan, [(tmp_path / "ga.pdf", 3)], "1:20")) == ["pdf.sheets"]


def test_a_bent_plate_flat_pattern_needs_every_hole_and_bend_line(tmp_path: Path) -> None:
    from ezdxf.filemanagement import new as new_dxf

    from iaiep.cad.plan_geometry import developed_size

    holes = [{"diameter_mm": 20, "u_mm": 100 + 100 * i, "v_mm": 250} for i in range(3)]
    plate = BentPlate.model_validate(
        {
            "name": "Channel",
            "role": "screen plate",
            "zone": "Channel",
            "uuid": str(uuid.uuid4()),
            "origin": (0, 0, 0),
            "x_axis": (1, 0, 0),
            "y_axis": (0, 1, 0),
            "direction": (0, 0, 1),
            "length_mm": 500,
            "legs_mm": [100, 300, 100],
            "bends_deg": [90, 90],
            "thickness_mm": 2,
            "inner_radius_mm": 2,
            "k_factor": 0.33,
            "holes": holes,
            "material": "S235",
            "density_kg_m3": 7850,
            "description": "Channel",
        }
    )
    length, width = developed_size(plate)
    drawing = DrawingDefinition(title_block={}, status="DRAFT", views=[], dimensions=[], notes=[])
    plan = Plan(generator={"id": "t", "version": "0"}, name="t", parts=[plate], drawing=drawing)
    bom = [{"kind": "plate", "mark": "P1", "panels": ["Channel"], "flat_size_mm": [length, round(width, 1)]}]

    def dxf(n_holes: int, n_bends: int) -> list[str]:
        doc = new_dxf("R12")
        msp = doc.modelspace()
        msp.add_polyline2d([(0, 0), (length, 0), (length, width), (0, width)], close=True, dxfattribs={"layer": "CUT"})
        for h in holes[:n_holes]:
            msp.add_circle((h["u_mm"], h["v_mm"]), 10, dxfattribs={"layer": "CUT"})
        for v in (101.0, 403.0)[:n_bends]:
            msp.add_line((0, v), (length, v), dxfattribs={"layer": "BEND"})
        doc.saveas(tmp_path / "flat_P1.dxf")
        return failed(dxf_checks(plan, bom, [{"mark": "P1", "file": "flat_P1.dxf"}], tmp_path))

    assert dxf(3, 2) == []
    assert dxf(2, 2) == ["dxf.P1"]  # a hole missing
    assert dxf(3, 1) == ["dxf.P1"]  # a bend line missing


def test_a_design_value_written_as_a_number_is_found(casing: tuple[EkmRecord, Any, Plan]) -> None:
    """ADR-0032: numbers are allowed only for construction bookkeeping, zero reference positions, and 0/1/2/0.5 or
    list indices inside expressions."""
    from iaiep.cad.checks import hidden_values, hidden_values_check

    ekm, _, _ = casing
    assert hidden_values(ekm) == [] and not hidden_values_check(ekm).failed
    e = ekm.elements[0]
    args = {
        "x_axis": [1, 0, 0],
        "walls": [{"edge": 2}],
        "origin": [0, 0, 0],
        "pick": "=lengths_mm[3] / 2",
        "min_length_mm": 300,
        "offset": [0, 5, 0],
        "origin_shifted": "=width_mm + 50",
    }
    hidden = ekm.model_copy(update={"elements": [e.model_copy(update={"args": args}), *ekm.elements[1:]]})
    found = hidden_values(hidden)
    assert found == [
        f"{e.id}:min_length_mm = 300",
        f"{e.id}:offset = [0, 5, 0]",
        f"{e.id}:origin_shifted: 50 in =width_mm + 50",
    ]
    assert hidden_values_check(hidden).failed
