"""The first workbench test part (ADR-0028): a synthetic L-bracket from one bent plate, checked against the fictional
rule sets on facts of its built geometry. Expected values are worked out by hand, not taken from the code."""

import math
import tomllib
from pathlib import Path
from typing import Any

import pytest

from iaiep.acceptance import acceptance_checks, load_rule_sets
from iaiep.cad.cli import plan_for
from iaiep.cad.facts import geometry_facts
from iaiep.cad.plan import BentPlate, Plan
from iaiep.cad.plan_geometry import volume
from iaiep.checks import CheckStatus
from iaiep.ekm.model import EkmRecord
from iaiep_esp.content import esp_content

RECORD = Path(__file__).parents[1] / "examples" / "bracket_synthetic.toml"
SETS = load_rule_sets()


def bracket(change: dict[str, Any] | None = None, inputs: dict[str, Any] | None = None) -> tuple[EkmRecord, Plan]:
    data = tomllib.loads(RECORD.read_text(encoding="utf-8"))
    for name, value in (change or {}).items():
        data["parameters"][name]["value"] = value
    data["acceptance"]["inputs"] |= inputs or {}
    content = esp_content()
    return plan_for(content.compose(data), content)


def verdicts(ekm: EkmRecord, plan: Plan) -> dict[str, CheckStatus]:
    return {c.id.removeprefix("acceptance."): c.status for c in acceptance_checks(ekm, plan, SETS)}


def test_the_bracket_is_one_bent_plate_with_the_hand_calculated_flat_pattern_and_volume() -> None:
    _, plan = bracket()
    (plate,) = plan.parts
    assert isinstance(plate, BentPlate) and plate.legs_mm == pytest.approx([64, 104])  # mould minus r + t
    allowance = math.pi / 2 * (8 + 0.33 * 8)  # K = 0.33 from the design basis (ASSUMED)
    facts = {k: f.value for k, f in geometry_facts(plan).items()}
    assert facts["Bracket.developed_width_mm"] == pytest.approx(168 + allowance)
    assert facts["Bracket.hole_edge_distance_min_mm"] == pytest.approx(25)  # u = 25 from the side
    assert facts["Bracket.hole_spacing_min_mm"] == pytest.approx(50)  # the two holes of one leg
    section = 8 * 168 + math.pi / 4 * (16**2 - 8**2)  # straight legs plus the bend
    holes = 4 * math.pi / 4 * 11**2 * 8
    assert volume(plate) == pytest.approx(section * 100 - holes, rel=1e-6)


def test_the_geometry_rules_pass_and_the_strength_rules_wait_for_a_simulation() -> None:
    v = verdicts(*bracket())
    assert {k: s for k, s in v.items() if k.startswith("TEST-GEO")} == {
        f"TEST-GEO@2.0/GEO-0{i}": CheckStatus.PASS for i in range(1, 6)
    }
    assert v["TEST-STR@1.0/STR-01"] is CheckStatus.PASS  # material data from the datasheet (record)
    assert v["TEST-STR@1.0/STR-02"] is v["TEST-STR@1.0/STR-03"] is CheckStatus.INCONCLUSIVE
    assert v["acceptance"] is CheckStatus.INCONCLUSIVE  # the overall result


def test_a_thicker_plate_changes_the_geometry_facts_and_holes_too_near_the_edge_fail() -> None:
    ekm, plan = bracket({"plate_thickness_mm": 10})
    facts = {k: f.value for k, f in geometry_facts(plan).items()}
    assert facts["Bracket.thickness_mm"] == 10
    assert facts["Bracket.developed_width_mm"] == pytest.approx(80 + 120 - 2 * 18 + math.pi / 2 * (8 + 3.3))
    assert verdicts(ekm, plan)["TEST-GEO@2.0/GEO-04"] is CheckStatus.PASS  # 8 >= 0.6 x 10

    near = verdicts(*bracket({"hole_u_mm": [20, 80]}))
    assert near["TEST-GEO@2.0/GEO-02"] is CheckStatus.FAIL  # 20 < 2.1 x 11 = 23.1
    assert near["acceptance"] is CheckStatus.FAIL


def test_binding_a_geometry_input_to_a_record_value_is_inconclusive() -> None:
    """A good number typed into the record cannot satisfy a rule that needs the built geometry."""
    v = verdicts(*bracket(inputs={"hole_center_to_edge_min": {"parameter": "bracket_width_mm"}}))
    assert v["TEST-GEO@2.0/GEO-02"] is CheckStatus.INCONCLUSIVE
