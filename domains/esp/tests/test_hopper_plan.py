"""Operation plan of the hopper (ADR-0005): general operations only, consistent with the independent calculation."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from iaiep.cad.plan import Plan, Plate, Profile, Tube
from iaiep_esp.hopper.calculation import calculate
from iaiep_esp.hopper.inputs import HopperCase
from iaiep_esp.hopper.plan import build_plan

EXAMPLE = Path(__file__).parents[1] / "examples" / "hopper_synthetic.toml"


@pytest.fixture
def case() -> HopperCase:
    return HopperCase.load(EXAMPLE)


def test_the_plan_has_exactly_the_calculated_parts(case: HopperCase) -> None:
    plan = Plan.model_validate_json(build_plan(case).model_dump_json())  # what the worker receives
    calc = calculate(case)
    plates = {p.name for p in plan.parts if isinstance(p, Plate) and p.flat_pattern}
    fittings = {p.name for p in plan.parts if isinstance(p, Plate) and not p.flat_pattern}
    profiles = {p.name: p for p in plan.parts if isinstance(p, Profile | Tube)}
    assert plates == set(calc.panels)
    assert fittings == set(calc.fittings)
    assert set(profiles) == set(calc.profiles)
    for name, part in profiles.items():
        assert (part.role, part.zone, part.section.name) == (
            calc.profiles[name].kind,
            calc.profiles[name].panel,
            calc.profiles[name].profile,
        )
        assert part.length_mm == pytest.approx(calc.profiles[name].length_mm, abs=1e-6)


def test_a_cut_must_target_a_part(case: HopperCase) -> None:
    data = build_plan(case).model_dump(mode="json")
    data["cuts"] = [{"target": "Nothing", "point": [0, 0, 0], "normal": [0, 0, 1]}]
    with pytest.raises(ValidationError, match="cut target 'Nothing' is not a part"):
        Plan.model_validate(data)
