"""The hopper as an EKM (ADR-0007): rules as data, general capabilities, the drawing layout and the saved regression
plans (``golden/hopper_plans.json``, recorded when the programmed generator was removed; it had been shown equal
to the capabilities within 0.0011 mm on 9 cases)."""

import json
import math
from pathlib import Path
from typing import Any

import pytest

from iaiep.cad.build import build
from iaiep.cad.plan import Plate, Profile, Tube
from iaiep.ekm.library import find_items
from iaiep.ekm.model import EkmRecord, Status, derive
from iaiep.rules.engine import run_tests
from iaiep_esp.hopper.ekm import DATA, derived_ekm, rule_packages
from iaiep_esp.hopper.inputs import HopperCase
from iaiep_esp.hopper.key_values import key_values
from iaiep_esp.hopper.plan import build_plan

EXAMPLES = Path(__file__).parents[1] / "examples"
VARIANTS: dict[str, dict[str, Any]] = {
    "synthetic": {},
    "no vertical end wall part": {"end_wall_vertical_height_mm": 0},
    "end wall bends inside a tier": {"end_wall_vertical_height_mm": 800},
    "2 tiers": {"tier_heights_mm": [2000, 2200]},
    "4 tiers": {"tier_heights_mm": [1000, 1000, 1100, 1100]},
    "thicker plate": {"plate_thickness_mm": 8},
    "square outlet": {"slot_length_inside_mm": 400, "end_wall_vertical_height_mm": 0},
}


def variant(changes: dict[str, Any]) -> HopperCase:
    """The synthetic hopper with changed parameters, without its accessories (they are tested separately)."""
    data = json.loads(HopperCase.load(EXAMPLES / "hopper_synthetic.toml").model_dump_json())
    data["components"] = []
    for name, value in changes.items():
        data["parameters"][name]["value"] = value
    return HopperCase.model_validate(data)


def test_bracing_that_does_not_fit_between_the_walls_is_refused() -> None:
    """A pyramid narrower than the bracing positions: the old generator placed tubes outside the hopper."""
    ekm, _ = derived_ekm(variant(VARIANTS["square outlet"]))
    with pytest.raises(ValueError, match="no wall in direction"):
        build(ekm)


def test_derived_values_carry_their_rule_and_inputs() -> None:
    ekm, evaluation = derived_ekm(variant({}))
    angle = ekm.parameters["valley_angle_deg"]
    assert angle.status is Status.DERIVED and angle.rule == "valley-angle@0.1.0"
    assert "inner_top_length_mm" in angle.inputs
    assert angle.value == pytest.approx(key_values(variant({}).parameters).valley_angle_deg, abs=1e-9)
    assert ekm.parameters["height_mm"].status is Status.SPECIFIED
    assert {c.rule: c.passed for c in evaluation.constraints} == {
        "tiers-fill-height@0.1.0": True,
        "min-valley-angle@0.1.0": True,
    }


def test_every_esp_rule_package_and_library_item_is_valid_and_its_rule_tests_pass() -> None:
    packages = rule_packages()
    assert {"esp.hopper-shell", "esp.casing-shell"} <= set(packages)
    for package in packages.values():
        assert run_tests(package) == [], package.id
    assert "esp.inspection-door-synthetic" in find_items(DATA / "library")


def test_the_casing_example_builds_with_the_same_machinery() -> None:
    """Second sub-system (ADR-0007 step 1): vertical casing walls with two standard doors, no casing code."""
    ekm, evaluation = derive(EkmRecord.load(EXAMPLES / "casing_wall_synthetic.toml"), rule_packages())
    built = build(ekm, find_items(DATA / "library"))
    assert len(built.plates) == 12 and not evaluation.failed_constraints
    roles = [p.role for p in built.profiles]
    assert roles.count("beam") == 8 and roles.count("stiffener") == 48  # same capabilities as the hopper
    assert [(b.name, b.item) for b in built.bought_in] == [
        ("door_side", "esp.inspection-door-synthetic"),
        ("door_end", "esp.inspection-door-synthetic"),
    ]
    assert sorted(c.target for c in built.cuts if c.outline is not None) == ["CasingOutlet-R2", "CasingSideRight-R1"]
    assert len(built.regions) == 2  # one clearance zone per door


GOLDEN = Path(__file__).parent / "golden" / "hopper_plans.json"
TOL_MM = 0.01


@pytest.mark.parametrize("name", ["synthetic", "end-wall-bend-in-tier", "four-tiers"])
def test_the_plan_is_unchanged_from_the_saved_regression_plan(name: str) -> None:
    saved = json.loads(GOLDEN.read_text(encoding="utf-8"))[name]
    plan = build_plan(variant(saved["changes"]))
    assert [(p.name, p.op, p.role, p.zone) for p in plan.parts] == [
        (p["name"], p["op"], p["role"], p["zone"]) for p in saved["parts"]
    ]
    for part, old in zip(plan.parts, saved["parts"], strict=True):
        if isinstance(part, Plate):
            assert _flat(part.outline) == pytest.approx(_flat(old["outline"]), abs=TOL_MM), part.name
        elif isinstance(part, Profile):
            assert part.section.name == old["section"], part.name
            assert part.length_mm == pytest.approx(old["length_mm"], abs=TOL_MM), part.name
            assert list(part.origin) == pytest.approx(old["origin"], abs=TOL_MM), part.name
        elif isinstance(part, Tube):
            assert list(part.origin) == pytest.approx(old["origin"], abs=TOL_MM), part.name
    assert [c.target for c in plan.cuts] == saved["cuts"]
    assert _flat([s for r in plan.regions for s in r.sections]) == pytest.approx(_flat(saved["regions"]), abs=TOL_MM)
    dims = [[d.name, d.kind, d.view, d.row, d.side] for d in plan.drawing.dimensions]
    assert dims == [[d[0], d[1], d[2], d[6], d[7]] for d in saved["dimensions"]]
    assert [d.expected_mm for d in plan.drawing.dimensions] == pytest.approx(
        [d[5] for d in saved["dimensions"]], abs=TOL_MM
    )
    assert plan.drawing.notes == saved["notes"]


def test_the_key_values_satisfy_their_defining_relations() -> None:
    """Independent of the rules: the outer plate face lies t / sin(slope) outside the inner top edge."""
    p = variant({}).parameters
    k = key_values(p)
    t, h = p.plate_thickness_mm.value, p.height_mm.value
    side = math.radians(k.side_wall_slope_deg)
    assert k.inner_top_width_mm + 2 * t / math.sin(side) == pytest.approx(p.top_width_outside_mm.value, abs=1e-9)
    assert math.tan(side) == pytest.approx(h / ((k.inner_top_width_mm - p.slot_width_inside_mm.value) / 2))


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
    case = variant(changes)
    ekm, evaluation = derived_ekm(case)
    plan = build_plan(case)  # raises if a member does not fit its plate
    grid_y = ekm.parameters["support_grid_y_mm"]
    assert grid_y.status is Status.DERIVED
    assert grid_y.value == pytest.approx(
        [-(case.parameters.top_width_outside_mm.value / 2 + 100), case.parameters.top_width_outside_mm.value / 2 + 100]
    )
    tiers = len(case.parameters.tier_heights_mm.value)
    assert {p.zone.split("-")[1][:2] for p in plan.parts if p.role == "stiffener"} == {
        f"T{k}" for k in range(1, tiers + 1)
    }
    assert not evaluation.failed_constraints


def test_an_explicit_layout_overrides_the_rule_for_its_wall_and_tier() -> None:
    data = json.loads(HopperCase.load(EXAMPLES / "hopper_synthetic.toml").model_dump_json())
    data["components"] = []
    data["stiffening"]["stiffeners"] = [
        {
            "wall": "side",
            "tier": 2,
            "bays_mm": [1000, 1000],
            "profiles": ["L75x50x6"] * 3,
            "bottom_clearance_mm": 0,
            "top_extension_mm": 10,
            "source": "test",
        }
    ]
    plan = build_plan(HopperCase.model_validate(data))
    side_2 = [p for p in plan.parts if p.role == "stiffener" and p.zone == "SideLeft-T2"]
    assert len(side_2) == 3
    assert len([p for p in plan.parts if p.role == "stiffener" and p.zone == "SideLeft-T1"]) > 3  # rule still applies


def test_accessories_are_library_items_placed_on_the_panels() -> None:
    """Step 4 (ADR-0007): doors and level indicator nozzles come from the library; no hopper code."""
    plan = build_plan(HopperCase.load(EXAMPLES / "hopper_synthetic.toml"))
    openings = sorted(c.target for c in plan.cuts if c.outline is not None)
    assert openings == ["EndOutlet-T2", "SideLeft-T2", "SideLeft-T2", "SideRight-T2"]
    roles = [p.role for p in plan.parts]
    assert roles.count("standard_product") == 2 and roles.count("instrument") == 2
    assert roles.count("nozzle pipe") == 2 and roles.count("flange") == 2 and roles.count("shield plate") == 4
    regions = {r.id for r in plan.regions}
    assert {"door_side-clearance", "level_1-withdrawal"} <= regions
    # The stiffener at the side door is interrupted around it; both pieces are shorter than the minimum length
    # (the door fills most of the panel height), so it is left out there.
    names = {p.name for p in plan.parts}
    assert "Stiff-SideRight-T2-01" in names and not any(n.startswith("Stiff-SideRight-T2-02") for n in names)
    assert any("DOORS AND LEVEL PROBES" in n for n in plan.drawing.notes)


def test_a_door_that_does_not_fit_its_panel_is_refused() -> None:
    data = json.loads(HopperCase.load(EXAMPLES / "hopper_synthetic.toml").model_dump_json())
    data["components"][0] |= {"panel": "EndOutlet-T1", "u_mm": 684, "v_mm": 600}  # narrow lower end wall
    with pytest.raises(ValueError, match="does not fit on EndOutlet-T1"):
        build_plan(HopperCase.model_validate(data))


def test_every_panel_with_its_welded_parts_and_every_bracing_frame_is_a_sub_assembly() -> None:
    plan = build_plan(HopperCase.load(EXAMPLES / "hopper_synthetic.toml"))
    parts = {p.name: p for p in plan.parts}
    panels = [p.name for p in plan.parts if p.role == "panel"]
    assert [a.id for a in plan.assemblies] == [*panels, "Bracing-M1375", "Bracing-P1375"]
    descriptions = {a.id: a.description for a in plan.assemblies}
    assert (descriptions["SideLeft-T1"], descriptions["Bracing-P1375"]) == ("Side wall panel, tier 1", "Bracing frame")
    assert parts["Stiff-SideLeft-T1-01"].assembly == parts["Beam-SideLeft-J1"].assembly == "SideLeft-T1"
    assert parts["level_1-pipe"].assembly == "SideLeft-T2"  # welded nozzle of a library item joins its panel
    assert parts["Truss-P1375-web"].assembly == "Bracing-P1375"
    assert [p.name for p in plan.parts if p.assembly is None] == ["door_side", "door_end", "level_1", "level_2"]
