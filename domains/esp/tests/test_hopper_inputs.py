"""The hopper input set validates its own consistency before any design work (spec §27.3)."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from iaiep_esp.hopper.inputs import HopperCase

EXAMPLE = Path(__file__).parents[1] / "examples" / "hopper_synthetic.toml"


@pytest.fixture
def case() -> HopperCase:
    return HopperCase.load(EXAMPLE)


def test_every_value_needs_a_source(case: HopperCase) -> None:
    data = case.model_dump()
    data["parameters"]["height_mm"] = {"value": 4200}
    with pytest.raises(ValidationError, match="source"):
        HopperCase.model_validate(data)


def test_tiers_must_add_up_to_the_height(case: HopperCase) -> None:
    data = case.model_dump()
    data["parameters"]["tier_heights_mm"]["value"] = [1200, 1500]
    with pytest.raises(ValidationError, match="tier heights add up to"):
        HopperCase.model_validate(data)


def test_stiffening_must_use_profiles_of_the_right_kind(case: HopperCase) -> None:
    data = case.model_dump()
    data["stiffening"]["rules"]["standard_profile"] = "UPN200"
    with pytest.raises(ValidationError, match="'UPN200' must be a angle"):
        HopperCase.model_validate(data)
