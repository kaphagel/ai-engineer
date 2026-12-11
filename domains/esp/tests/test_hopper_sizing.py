"""Hopper sizing from the requirement-analysis result (synthetic data only, D-15)."""

import json
import tomllib
from pathlib import Path
from typing import Any

import pytest

from iaiep.cad.cli import plan_for
from iaiep.ekm.model import EkmRecord, Status
from iaiep_esp.content import esp_content
from iaiep_esp.hopper.sizing import HopperSizing, SizingError, SizingOutcome, size_hopper

ROOT = Path(__file__).parents[3]
RUN = ROOT / "tests" / "evaluation" / "requirement-analysis" / "tsd-synthetic-1" / "run-2026-11-23"
SIZING = ROOT / "domains" / "esp" / "examples" / "hopper_sizing_synthetic.toml"
CONTENT = esp_content()


@pytest.fixture
def run() -> tuple[dict[str, Any], dict[str, Any]]:
    result = json.loads(RUN.with_suffix(".result.json").read_text(encoding="utf-8"))
    record = json.loads(RUN.with_suffix(".record.json").read_text(encoding="utf-8"))
    return result, record


@pytest.fixture
def sizing() -> HopperSizing:
    return HopperSizing.load(SIZING)


def _base(sizing: HopperSizing) -> dict[str, Any]:
    with (SIZING.parent / sizing.base_record).open("rb") as fh:
        return tomllib.load(fh)


def _size(run: tuple[dict[str, Any], dict[str, Any]], sizing: HopperSizing) -> SizingOutcome:
    return size_hopper(run[0], run[1], sizing, _base(sizing), CONTENT)


def test_extracted_values_and_decisions_drive_the_hopper(
    run: tuple[dict[str, Any], dict[str, Any]], sizing: HopperSizing
) -> None:
    p = _size(run, sizing).ekm.parameters
    assert p["plate_thickness_mm"].value == 6
    assert str(p["plate_thickness_mm"].source).startswith(
        "extraction: casing.hopper_plate_thickness_mm found, DS-ESP-001"
    )
    assert (p["height_mm"].value, p["tier_heights_mm"].value) == (3600, [1200, 1200, 1200])
    assert "NOT APPROVED" in str(p["height_mm"].source)
    assert (p["min_valley_angle_deg"].value, p["min_valley_angle_deg"].status) == (60, Status.ASSUMED)

    not_sticky = sizing.model_copy(
        update={
            "decisions": {
                "mechanical.sticky_dust": sizing.decisions["mechanical.sticky_dust"].model_copy(update={"value": False})
            }
        }
    )
    assert _size(run, not_sticky).ekm.parameters["height_mm"].value < p["height_mm"].value  # type: ignore[operator]


def test_the_sized_hopper_has_the_identity_of_the_sizing_not_of_the_base_record(
    run: tuple[dict[str, Any], dict[str, Any]], sizing: HopperSizing
) -> None:
    ekm = _size(run, sizing).ekm
    assert ekm.uuid == sizing.uuid and str(ekm.uuid) != _base(sizing)["uuid"]
    assert ekm.designations == sizing.designations


def test_the_sized_record_names_the_pattern_builds_and_asks_for_accessory_positions(
    run: tuple[dict[str, Any], dict[str, Any]], sizing: HopperSizing, tmp_path: Path
) -> None:
    outcome = _size(run, sizing)
    assert _base(sizing)["components"] and not outcome.record["components"]  # base positions fit only the base
    written = tmp_path / "ekm_record.json"
    written.write_text(json.dumps(outcome.record), encoding="utf-8")
    ekm = EkmRecord.load(written, CONTENT.patterns)  # as iaiep-build reads it
    assert ekm.based_on == "esp.hopper-trough@0.8.0"
    assert plan_for(ekm, CONTENT)[1].parts
    assert any("level indicators" in i and "positions are not chosen" in i for i in outcome.open_issues)


def test_an_unsettled_critical_field_needs_a_decision(
    run: tuple[dict[str, Any], dict[str, Any]], sizing: HopperSizing
) -> None:
    with pytest.raises(SizingError, match=r"mechanical\.sticky_dust is ambiguous .* no decision"):
        _size(run, sizing.model_copy(update={"decisions": {}}))


def test_a_decision_cannot_override_a_found_value(
    run: tuple[dict[str, Any], dict[str, Any]], sizing: HopperSizing
) -> None:
    decision = sizing.decisions["mechanical.sticky_dust"].model_copy(update={"value": 8.0})
    decisions = sizing.decisions | {"casing.hopper_plate_thickness_mm": decision}
    with pytest.raises(SizingError, match="found in the documents"):
        _size(run, sizing.model_copy(update={"decisions": decisions}))
