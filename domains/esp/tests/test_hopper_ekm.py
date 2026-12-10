"""The hopper as an EKM record (ADR-0007): a record naming the pattern esp.hopper-trough, rules as data, general
capabilities, the drawing layout and the saved regression plans (``golden/hopper_plans.json``, recorded when the
programmed generator was removed; it had been shown equal to the capabilities within 0.0011 mm on 9 cases)."""

import copy
import json
import math
import tomllib
from pathlib import Path
from typing import Any

import pytest

from iaiep.cad.build import build
from iaiep.cad.cli import plan_for
from iaiep.cad.plan import BentPlate, Plan, Plate, Profile, Tube
from iaiep.cad.plan_geometry import box, volume
from iaiep.cad.sheet import developed_width
from iaiep.cad.verification import verifier_for
from iaiep.checks import CheckStatus
from iaiep.ekm import design_basis
from iaiep.ekm.content import Content
from iaiep.ekm.model import EkmRecord, Status, derive
from iaiep.rules.engine import Evaluation, RuleError, run_tests
from iaiep_esp.content import esp_content
from iaiep_esp.hopper.checks import verify
from iaiep_esp.hopper.key_values import key_values

EXAMPLES = Path(__file__).parents[1] / "examples"
CONTENT = esp_content()
VARIANTS: dict[str, dict[str, Any]] = {
    "synthetic": {},
    "no vertical end wall part": {"end_wall_vertical_height_mm": 0},
    "end wall bends inside a tier": {"end_wall_vertical_height_mm": 800},
    "2 tiers": {"tier_heights_mm": [2000, 2200]},
    "4 tiers": {"tier_heights_mm": [1000, 1000, 1100, 1100]},
    "thicker plate": {"plate_thickness_mm": 8},
    "square outlet": {"slot_length_inside_mm": 400, "end_wall_vertical_height_mm": 0},
}


def raw() -> dict[str, Any]:
    with (EXAMPLES / "hopper_synthetic.toml").open("rb") as fh:
        return tomllib.load(fh)


def basis_value(name: str) -> Any:
    """A value of the design basis in effect (ADR-0019), as a copy."""
    return copy.deepcopy(design_basis.resolve(design_basis.in_effect(CONTENT.bases))[name][0].value)


def variant(changes: dict[str, Any]) -> dict[str, Any]:
    """The synthetic hopper record with changed values, without its accessories (they are tested separately). A
    value the record takes from the design basis is overridden in the record."""
    data = raw()
    data["components"] = []
    for name, value in changes.items():
        given = data["parameters"].get(name, {"status": "selected", "rationale": "test variant"})
        data["parameters"][name] = given | {"value": value}
    return data


def derived(data: dict[str, Any]) -> tuple[EkmRecord, Evaluation]:
    return derive(CONTENT.compose(data), CONTENT.packages)


def plan(data: dict[str, Any]) -> Plan:
    return plan_for(CONTENT.compose(data), CONTENT)[1]


def test_a_record_naming_a_pattern_is_composed_and_reloads_without_it(tmp_path: Path) -> None:
    ekm = CONTENT.compose(raw())
    pattern = CONTENT.patterns["esp.hopper-trough"]
    assert ekm.based_on == pattern.ref
    assert [e.id for e in ekm.elements] == [e.id for e in pattern.elements]
    assert ekm.rule_packages == pattern.rule_packages and ekm.drawing_layout == pattern.drawing_layout
    written = tmp_path / "ekm.json"
    written.write_text(ekm.model_dump_json(), encoding="utf-8")
    assert EkmRecord.load(written) == ekm  # as iaiep-build writes it: no pattern needed
    with pytest.raises(ValueError, match="give the pattern directory"):
        EkmRecord.compose(raw())


def test_the_hopper_drawing_defines_sections_then_details_with_lettering() -> None:
    hopper = plan(raw())
    assert [s.letter for s in hopper.drawing.sections] == ["A", "B"]
    assert [d.letter for d in hopper.drawing.details] == ["C", "D", "E", "F"]
    assert [d.view for d in hopper.drawing.details] == ["A", "A", "A", "A"]


def test_bracing_that_does_not_fit_between_the_walls_is_refused() -> None:
    """A pyramid narrower than the bracing positions: the old generator placed tubes outside the hopper."""
    ekm, _ = derived(variant(VARIANTS["square outlet"]))
    with pytest.raises(ValueError, match="no wall in direction"):
        build(ekm)


def test_derived_values_carry_their_rule_and_inputs() -> None:
    ekm, evaluation = derived(variant({}))
    angle = ekm.parameters["valley_angle_deg"]
    assert angle.status is Status.DERIVED and angle.rule == "valley-angle@0.1.0"
    assert "inner_top_length_mm" in angle.inputs
    assert angle.value == pytest.approx(key_values(ekm.values()).valley_angle_deg, abs=1e-9)
    assert ekm.parameters["height_mm"].status is Status.SPECIFIED
    assert {c.rule: c.passed for c in evaluation.constraints} == {
        "tiers-positive@0.1.0": True,
        "slot-within-top@0.1.0": True,
        "end-wall-vertical-below-top@0.1.0": True,
        "tiers-fill-height@0.1.0": True,
        "min-valley-angle@0.1.0": True,
        "tier-beam-extensions-per-joint@0.1.0": True,
        "bracket-within-top-tier@0.1.0": True,
    }


@pytest.mark.parametrize(
    ("changes", "rule"),
    [
        ({"tier_heights_mm": [1200, 1500, 1400]}, "tiers-fill-height@0.1.0"),
        ({"bracket_depth_mm": 1600}, "bracket-within-top-tier@0.1.0"),
    ],
    ids=["tiers_do_not_fill_the_height", "bracket_below_the_top_tier"],
)
def test_an_inconsistent_record_fails_its_geometric_constraint(changes: dict[str, Any], rule: str) -> None:
    _, evaluation = derived(variant(changes))
    assert [c.rule for c in evaluation.failed_constraints] == [rule]


def test_a_derivation_that_fails_names_the_constraint_the_given_values_break() -> None:
    with pytest.raises(RuleError, match=r"the given values break: end-wall-vertical-below-top@0\.1\.0"):
        derived(variant({"end_wall_vertical_height_mm": 4200}))


def test_a_section_missing_from_the_record_or_a_duplicate_layout_is_refused_by_name() -> None:
    data = variant({"stub_profile": "HEB999"})
    with pytest.raises(ValueError, match=r"element supports: section 'HEB999' is not in the record's \[sections\]"):
        build(derived(data)[0])
    layouts = basis_value("hopper_stiffener_layouts")
    layouts.append(copy.deepcopy(layouts[0]))
    data = variant({"hopper_stiffener_layouts": layouts})
    with pytest.raises(ValueError, match="two layouts for the same plate kind and position"):
        build(derived(data)[0])


def test_every_esp_rule_package_and_library_item_is_valid_and_its_rule_tests_pass() -> None:
    assert {"esp.hopper-shell", "esp.hopper-structure", "esp.casing-shell"} <= set(CONTENT.packages)
    for package in CONTENT.packages.values():
        assert run_tests(package) == [], package.id
    assert "esp.inspection-door-synthetic" in CONTENT.library
    assert "esp.hopper-trough" in CONTENT.patterns


def test_the_casing_example_builds_with_the_same_machinery() -> None:
    """Second sub-system (ADR-0007 step 1): vertical casing walls with two standard doors, no casing code."""
    ekm, evaluation = derive(
        CONTENT.with_design_basis(EkmRecord.load(EXAMPLES / "casing_wall_synthetic.toml")), CONTENT.packages
    )
    built = build(ekm, CONTENT.library)
    assert len(built.plates) == 12 and not evaluation.failed_constraints
    roles = [p.role for p in built.profiles]
    assert roles.count("beam") == 8 and roles.count("stiffener") == 48  # same capabilities as the hopper
    assert [(b.name, b.item) for b in built.bought_in] == [
        ("door_side", "esp.inspection-door-synthetic"),
        ("door_end", "esp.inspection-door-synthetic"),
    ]
    assert sorted(c.target for c in built.cuts if c.outline is not None) == ["CasingOutlet-R2", "CasingSideRight-R1"]
    assert len(built.regions) == 2  # one clearance zone per door
    assert verifier_for(ekm) is None  # no pattern, no domain verification


def test_the_screen_plate_is_bent_plates_with_holes_and_an_assumed_k_factor() -> None:
    """Inlet screen, first slice (ADR-0017): no screen code, only the general bent_plate capability."""
    data = CONTENT.compose(tomllib.loads((EXAMPLES / "screen_plate_synthetic.toml").read_text()))
    ekm, built = plan_for(data, CONTENT)
    plate, *hooks = built.parts
    assert isinstance(plate, BentPlate) and len(plate.holes) == 3 * (24 + 22) + 4
    setback = (2 + 2) * math.tan(math.radians(85 / 2))  # outer face: (R + T) tan(angle / 2) at each bend
    assert plate.legs_mm == pytest.approx([90 - setback, 300 - 2 * setback, 90 - setback])
    assert [h.bends_deg for h in hooks if isinstance(h, BentPlate)] == [[180], [180]]
    assert {p.assembly for p in built.parts} == {"ScreenPlate"}
    # The bend rule is the platform default of the design basis (ADR-0019), assumed until the company gives its own.
    table = ekm.parameters["bend_k_factors"]
    assert table.status is Status.ASSUMED and "iaiep.platform-defaults@" in (table.source or "")
    assert {p.k_factor for p in built.parts if isinstance(p, BentPlate)} == {0.33}


def test_a_company_bend_table_changes_the_flat_patterns_without_changing_the_record() -> None:
    """ADR-0019: the company's design basis replaces the platform's bend rule; every bend looks up its own K."""
    company = Content.for_domain("esp", {"design_basis": [EXAMPLES / "design-basis"]})
    data = tomllib.loads((EXAMPLES / "inlet_screen_synthetic.toml").read_text())
    ekm, built = plan_for(company.compose(data), company)
    k = {p.name: p.k_factor for p in built.parts if isinstance(p, BentPlate)}
    assert (k["ScreenPlate-1"], k["Hook-L1"], k["SuspensionPlate"]) == (0.40, 0.42, 0.42)  # t 2 r 2, t 5, t 6
    assert ekm.parameters["bend_k_factors"].source.startswith(  # type: ignore[union-attr]
        "design basis company.design-basis-synthetic@0.1.0 (company)"
    )
    default = {p.name: p for p in plan_for(CONTENT.compose(data), CONTENT)[1].parts}

    def width(p: Any) -> float:
        return developed_width(p.legs_mm, p.bends_deg, p.inner_radius_mm, p.thickness_mm, p.k_factor)

    by_name = {p.name: p for p in built.parts}
    assert width(by_name["ScreenPlate-1"]) > width(default["ScreenPlate-1"])  # a larger K develops a wider blank


def test_an_element_repeated_with_each_numbers_its_parts_assemblies_and_designations() -> None:
    """The screen field (ADR-0017): plates and hooks repeated per web centre, hung through a slotted flat bar."""
    data = CONTENT.compose(tomllib.loads((EXAMPLES / "inlet_screen_synthetic.toml").read_text()))
    _, built = plan_for(data, CONTENT)
    parts = {p.name: p for p in built.parts}
    assert [n for n in parts if n.startswith("ScreenPlate")] == [f"ScreenPlate-{i}" for i in range(1, 5)]
    assert parts["ScreenPlate-2"].reference_designation == "-GS1-SP2"
    assert (parts["Hook-L4"].reference_designation, parts["Hook-R1"].reference_designation) == ("-GS1-HK4", "-GS1-HK5")
    assert parts["Hook-R3"].assembly == parts["ScreenPlate-3"].assembly == "ScreenPlate-3"
    assert len({p.uuid for p in built.parts}) == len(built.parts)
    bar = parts["SuspensionPlate"]
    assert isinstance(bar, BentPlate) and [h.size_mm for h in bar.holes] == [(50, 28)] * 8


def test_baffles_flaps_and_the_guide_bar_are_data_on_general_capabilities() -> None:
    """Inlet screen, third slice: baffles in a grid on triangle supports, flaps with a round bar and hooks below the
    plates, a notched angle as guide bar. No screen code: flat_plate, bent_plate, member and the rules of the
    package esp.screen-field."""
    data = CONTENT.compose(tomllib.loads((EXAMPLES / "inlet_screen_synthetic.toml").read_text()))
    ekm, built = plan_for(data, CONTENT)
    parts = {p.name: p for p in built.parts}
    assert [n for n in parts if n.startswith("Baffle-")] == [f"Baffle-{i}" for i in range(1, 9)]  # 4 plates x 2 rows
    assert parts["Baffle-6"].reference_designation == "-GS1-BF6"
    assert {parts[f"BaffleSupport-{s}5"].assembly for s in "LR"} == {"Baffle-5"}
    # The support's triangle closes: foot and return lie on the web's upstream face (y = 0), nothing passes it.
    support = parts["BaffleSupport-L1"]
    assert box(support)[4] == pytest.approx(0, abs=1e-9)
    # The baffle lies on the supports' diagonal, its thickness outwards (up and upstream).
    baffle = parts["Baffle-1"]
    assert isinstance(baffle, Plate) and baffle.extrude == pytest.approx((0, -math.sqrt(0.5) * 2, math.sqrt(0.5) * 2))
    assert box(baffle)[4] < 0  # upstream of the web
    y0, z0 = -ekm.values()["baffle_centre_out_mm"], 1000 + ekm.values()["baffle_centre_rise_mm"]  # type: ignore[operator]
    assert [(z - z0) - (y - y0) for _, y, z in baffle.outline] == pytest.approx([0] * 4, abs=1e-9)  # on the 45° line
    assert ekm.parameters["baffle_support_diagonal_mm"].rule == "baffle-support-diagonal@0.1.0"
    flap, rod = parts["Flap-2"], parts["FlapBar-2"]
    assert isinstance(rod, Tube) and rod.solid and rod.assembly == flap.assembly == "Flap-2"
    assert box(flap)[5] == pytest.approx(-60) and box(rod)[2] == pytest.approx(-60)  # the bar rests on the flap
    guide = parts["GuideBar"]
    assert isinstance(guide, Profile) and guide.length_mm == ekm.values()["suspension_length_mm"]
    notches = [c for c in built.cuts if c.target == "GuideBar"]
    assert len(notches) == 8 and volume(guide, built.cuts) < volume(guide)


GOLDEN = Path(__file__).parent / "golden" / "hopper_plans.json"
TOL_MM = 0.01


@pytest.mark.parametrize("name", ["synthetic", "end-wall-bend-in-tier", "four-tiers"])
def test_the_plan_is_unchanged_from_the_saved_regression_plan(name: str) -> None:
    saved = json.loads(GOLDEN.read_text(encoding="utf-8"))[name]
    built = plan(variant(saved["changes"]))
    assert [(p.name, p.op, p.role, p.zone) for p in built.parts] == [
        (p["name"], p["op"], p["role"], p["zone"]) for p in saved["parts"]
    ]
    for part, old in zip(built.parts, saved["parts"], strict=True):
        if isinstance(part, Plate):
            assert _flat(part.outline) == pytest.approx(_flat(old["outline"]), abs=TOL_MM), part.name
        elif isinstance(part, Profile):
            assert part.section.name == old["section"], part.name
            assert part.length_mm == pytest.approx(old["length_mm"], abs=TOL_MM), part.name
            assert list(part.origin) == pytest.approx(old["origin"], abs=TOL_MM), part.name
        elif isinstance(part, Tube):
            assert list(part.origin) == pytest.approx(old["origin"], abs=TOL_MM), part.name
    assert [c.target for c in built.cuts] == saved["cuts"]
    assert _flat([s for r in built.regions for s in r.sections]) == pytest.approx(_flat(saved["regions"]), abs=TOL_MM)
    dims = [[d.name, d.kind, d.view, d.row, d.side] for d in built.drawing.dimensions]
    assert dims == [[d[0], d[1], d[2], d[6], d[7]] for d in saved["dimensions"]]
    assert [d.expected_mm for d in built.drawing.dimensions] == pytest.approx(
        [d[5] for d in saved["dimensions"]], abs=TOL_MM
    )
    assert built.drawing.notes == saved["notes"]


def test_the_key_values_satisfy_their_defining_relations() -> None:
    """Independent of the rules: the outer plate face lies t / sin(slope) outside the inner top edge."""
    values = CONTENT.compose(variant({})).values()
    k = key_values(values)
    t, h = float(values["plate_thickness_mm"]), float(values["height_mm"])  # type: ignore[arg-type]
    side = math.radians(k.side_wall_slope_deg)
    assert k.inner_top_width_mm + 2 * t / math.sin(side) == pytest.approx(values["top_width_outside_mm"], abs=1e-9)
    assert math.tan(side) == pytest.approx(h / ((k.inner_top_width_mm - values["slot_width_inside_mm"]) / 2))  # type: ignore[operator]


def test_the_hopper_verifier_checks_the_key_values_against_the_rules_and_the_model() -> None:
    ekm, _ = derived(variant({}))
    assert verifier_for(ekm) is verify
    key = key_values(ekm.values())
    planes = {
        # Plate normals giving the independent slopes: side wall in the y-z plane, sloped end wall in the x-z plane.
        "SideLeft-T2": (
            0.0,
            math.sin(math.radians(key.side_wall_slope_deg)),
            -math.cos(math.radians(key.side_wall_slope_deg)),
        ),
        "EndOutlet-T2": (
            math.sin(math.radians(key.end_wall_slope_deg)),
            0.0,
            -math.cos(math.radians(key.end_wall_slope_deg)),
        ),
    }
    panels = {
        n: {
            "normal": v,
            "slope_to_horizontal_deg": key.side_wall_slope_deg if n.startswith("Side") else key.end_wall_slope_deg,
        }
        for n, v in planes.items()
    }
    result = {"ok": True, "measurements": {"panels": panels}, "bom": []}
    done = verify(ekm, result, None)
    assert set(done.measured) == {"side_wall_slope_deg", "end_wall_slope_deg", "valley_angle_deg"}
    assert {c.id: c.status for c in done.checks} == {
        f"key.{n}": CheckStatus.PASS
        for n in ("inner_top_length_mm", "inner_top_width_mm", "side_wall_slope_deg", "end_wall_slope_deg")
    } | {"key.valley_angle_deg": CheckStatus.PASS, "key.capacity_m3": CheckStatus.PASS}
    assert done.report["key_values"]["capacity_m3"] == pytest.approx(key.capacity_m3, abs=1e-6)


def _flat(values: Any) -> list[float]:
    if isinstance(values, list | tuple):
        return [x for v in values for x in _flat(v)]
    return [float(values)]


@pytest.mark.parametrize(
    "changes",
    [
        {"top_length_outside_mm": 6000, "slot_length_inside_mm": 4500},
        {"top_width_outside_mm": 4800},
        {"tier_heights_mm": [2000, 2200]},
        {"tier_heights_mm": [1200, 1000, 1000, 1000]},
    ],
    ids=["shorter", "wider", "two_tiers", "four_tiers"],
)
def test_the_rules_adapt_the_design_to_a_change_of_size(changes: dict[str, Any]) -> None:
    data = variant(changes)
    ekm, evaluation = derived(data)
    built = plan(data)  # raises if a member does not fit its plate
    grid_y = ekm.parameters["support_grid_y_mm"]
    width = data["parameters"]["top_width_outside_mm"]["value"]
    assert grid_y.status is Status.DERIVED
    assert grid_y.value == pytest.approx([-(width / 2 + 100), width / 2 + 100])
    tiers = len(data["parameters"]["tier_heights_mm"]["value"])
    assert {p.zone.split("-")[1][:2] for p in built.parts if p.role == "stiffener"} == {
        f"T{k}" for k in range(1, tiers + 1)
    }
    assert not evaluation.failed_constraints


def test_an_explicit_layout_overrides_the_rule_for_its_wall_and_tier() -> None:
    explicit = {
        "kind": "side",
        "tier": 2,
        "bays": [1000, 1000],
        "profiles": ["L75x50x6"] * 3,
        "bottom_clearance_mm": 0,
        "top_extension_mm": 10,
    }
    data = variant({"hopper_stiffener_layouts": [explicit, *basis_value("hopper_stiffener_layouts")]})
    built = plan(data)
    side_2 = [p for p in built.parts if p.role == "stiffener" and p.zone == "SideLeft-T2"]
    assert len(side_2) == 3
    assert len([p for p in built.parts if p.role == "stiffener" and p.zone == "SideLeft-T1"]) > 3  # rule still applies


def test_accessories_are_library_items_placed_on_the_panels() -> None:
    """Step 4 (ADR-0007): doors and level indicator nozzles come from the library; no hopper code."""
    built = plan(raw())
    openings = sorted(c.target for c in built.cuts if c.outline is not None)
    assert openings == ["EndOutlet-T2", "SideLeft-T2", "SideLeft-T2", "SideRight-T2"]
    roles = [p.role for p in built.parts]
    assert roles.count("standard_product") == 2 and roles.count("instrument") == 2
    assert roles.count("nozzle pipe") == 2 and roles.count("flange") == 2 and roles.count("shield plate") == 4
    regions = {r.id for r in built.regions}
    assert {"door_side-clearance", "level_1-withdrawal"} <= regions
    # The stiffener at the side door is interrupted around it; both pieces are shorter than the minimum length
    # (the door fills most of the panel height), so it is left out there.
    names = {p.name for p in built.parts}
    assert "Stiff-SideRight-T2-01" in names and not any(n.startswith("Stiff-SideRight-T2-02") for n in names)
    assert any("DOORS AND LEVEL PROBES" in n for n in built.drawing.notes)


def test_a_door_that_does_not_fit_its_panel_is_refused() -> None:
    data = raw()
    data["components"][0]["placement"] |= {"part": "EndOutlet-T1", "u_mm": 684, "v_mm": 600}  # narrow lower end wall
    with pytest.raises(ValueError, match="does not fit on EndOutlet-T1"):
        plan(data)


def test_every_panel_with_its_welded_parts_and_every_bracing_frame_is_a_sub_assembly() -> None:
    built = plan(raw())
    parts = {p.name: p for p in built.parts}
    panels = [p.name for p in built.parts if p.role == "panel"]
    assert [a.id for a in built.assemblies] == ["LowerPart", *panels, "Bracing-1", "Bracing-2"]
    parents = {a.id: a.parent for a in built.assemblies}
    assert [a for a, p in parents.items() if p == "LowerPart"] == panels[:4]  # the bottom tier is nested
    assert parents["LowerPart"] is None and parents["SideLeft-T2"] is None
    descriptions = {a.id: a.description for a in built.assemblies}
    assert (descriptions["SideLeft-T1"], descriptions["Bracing-2"]) == ("Side wall panel, tier 1", "Bracing frame")
    assert parts["Stiff-SideLeft-T1-01"].assembly == parts["Beam-SideLeft-J1"].assembly == "SideLeft-T1"
    assert parts["level_1-pipe"].assembly == "SideLeft-T2"  # welded nozzle of a library item joins its panel
    assert parts["Truss-2-web"].assembly == "Bracing-2"
    assert [p.name for p in built.parts if p.assembly is None] == [
        "level_1-instrument-rod",
        "level_2-instrument-rod",
        "door_side",
        "door_end",
        "level_1",
        "level_2",
    ]


def test_support_and_bracing_parts_keep_their_names_and_uuids_when_the_hopper_is_resized() -> None:
    """Names (and so part UUIDs) follow grid positions, not coordinates: a longer hopper moves its columns,
    brackets and bracing frames instead of replacing them, so change tracking sees them as changed."""
    base = {p.name: p.uuid for p in plan(raw()).parts}
    longer = raw()
    longer["parameters"]["top_length_outside_mm"]["value"] = 12000
    longer["parameters"]["slot_length_inside_mm"]["value"] = 10500
    moved = {p.name: p.uuid for p in plan(longer).parts}
    support = [n for n in base if n.split("-")[0] in ("Stub", "ColumnPlate", "BasePlate", "Bracket", "Strut", "Truss")]
    assert "Stub-A1" in support and "Truss-2-web" in support
    assert {n: moved.get(n) for n in support} == {n: base[n] for n in support}


def test_a_grid_with_the_same_line_twice_is_refused() -> None:
    data = variant({})
    data["parameters"]["support_grid_y_mm"] = {
        "value": [-2000, -2000],
        "unit": "mm",
        "status": "specified",
        "source": "test",
    }
    with pytest.raises(ValueError, match="grid_y has the same line twice"):
        plan(data)


def test_a_nesting_declaration_must_match_and_may_not_put_a_sub_assembly_in_two_parents() -> None:
    data = raw()
    data["assemblies"] = [{"id": "Upper", "description": "Upper part", "contains": ["*-T9"]}]
    with pytest.raises(ValueError, match="Upper: no sub-assembly matches"):
        plan(data)
    data["assemblies"] = [{"id": "Left", "description": "Left walls", "contains": ["SideLeft-*"]}]
    with pytest.raises(ValueError, match="SideLeft-T1 would be in both LowerPart and Left"):
        plan(data)


def test_a_reference_group_matches_the_numbered_frames_the_model_generates() -> None:
    """A reference item for "Bracing" was reported as not generated after the frames became Bracing-1 and -2."""
    from iaiep_esp.hopper.reference import Reference, compare

    reference = Reference(
        name="synthetic",
        drawing="D1",
        data_classification="internal",
        plates=[],
        profiles=[
            {
                "description": "struts",
                "drawing": "D2",
                "panel": "Bracing",
                "profile": "D89",
                "quantity": 2,
                "length_mm": 1000,
                "mass_kg": 20,
            },
        ],
    )
    struts = {f"Strut-{i}": {"panel": f"Bracing-{i}", "profile": "D89", "length_mm": 1000.0} for i in (1, 2)}
    others = {"Strut-x": {"panel": "Bracing-extra", "profile": "D89", "length_mm": 1000.0}}
    result = {
        "measurements": {"panels": {}, "profiles": struts | others},
        "bom": [{"unit_mass_kg": 10.0, "parts": list(struts)}],
    }
    (row,) = compare(reference, result, 7850, 6)
    assert row.generated.startswith("2 x L=1000") and row.difference.startswith("qty +0")
