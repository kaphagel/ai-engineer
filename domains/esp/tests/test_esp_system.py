"""A system record connects subsystem records (ADR-0020): the synthetic ESP drives the hopper and the casing, and the
interface between them is checked on their final values."""

import json
import tomllib
from pathlib import Path
from typing import Any

import pytest

from iaiep.cad import cli as build_cli
from iaiep.cad.cli import plan_for
from iaiep.cad.structure import stiffener_checks
from iaiep.cad.system import main, resolve_system
from iaiep.ekm.model import read_record
from iaiep_esp.content import esp_content

EXAMPLES = Path(__file__).parents[1] / "examples"
ESP = EXAMPLES / "esp_synthetic.toml"


def variant(tmp_path: Path, change: Any) -> Path:
    """The synthetic ESP with a change, written next to absolute paths of its subsystem records."""
    data = tomllib.loads(ESP.read_text(encoding="utf-8"))
    for sub in data["subsystems"]:
        sub["record"] = str(EXAMPLES / sub["record"])
    change(data)
    path = tmp_path / "esp.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def checks(result: Any) -> dict[str, str]:
    return {c.id: c.status.value for c in result.checks}


def test_the_esp_drives_its_subsystems_and_the_interface_holds() -> None:
    result = resolve_system(ESP)
    casing, hopper = result.subsystems["casing"], result.subsystems["hopper"]
    assert casing.ekm.parameters["casing_length_mm"].value == 7990
    assert casing.ekm.parameters["casing_length_mm"].status == "derived"
    assert {d.name: d.replaced for d in casing.driven}["casing_length_mm"] == 9000  # the record's own, reported
    assert all(d.replaced is None for d in hopper.driven)  # the synthetic hopper already fits this ESP
    assert checks(result)["interface.hopper-casing.1"] == "pass_unapproved_criterion"
    assert [(r.source, r.target) for r in result.system.derived_relationships() if r.kind == "interfaces_with"] == [
        ("hopper", "casing")
    ]


def test_resizing_the_esp_resizes_both_subsystems(tmp_path: Path) -> None:
    def longer(data: dict[str, Any]) -> None:
        data["parameters"]["field_length_mm"]["value"] = 8490

    result = resolve_system(variant(tmp_path, longer))
    assert result.subsystems["hopper"].ekm.parameters["top_length_outside_mm"].value == 8500
    assert result.subsystems["casing"].ekm.parameters["casing_length_mm"].value == 8490
    assert not [c for c in result.checks if c.failed]


def test_the_interface_catches_a_subsystem_that_does_not_follow_the_esp(tmp_path: Path) -> None:
    def hopper_not_driven(data: dict[str, Any]) -> None:
        data["parameters"]["field_length_mm"]["value"] = 8490
        data["subsystems"][0]["drives"] = {}

    result = resolve_system(variant(tmp_path, hopper_not_driven))
    failed = {c.id: c.detail for c in result.checks if c.failed}
    assert list(failed) == ["interface.hopper-casing.1"]
    assert "hopper.top_length_outside_mm = 8000" in failed["interface.hopper-casing.1"]


def test_a_more_confidential_subsystem_and_a_system_record_in_iaiep_build_are_refused(tmp_path: Path) -> None:
    secret = tmp_path / "secret.toml"
    secret.write_text(
        (EXAMPLES / "casing_wall_synthetic.toml").read_text().replace('"public"', '"confidential"'), encoding="utf-8"
    )

    def confidential_casing(data: dict[str, Any]) -> None:
        data["subsystems"][1]["record"] = str(secret)

    with pytest.raises(ValueError, match="above the system's 'public'"):
        resolve_system(variant(tmp_path, confidential_casing))
    assert build_cli.main([str(ESP), "--out", str(tmp_path / "build")]) == 2


def test_the_written_subsystem_records_build_as_resolved(tmp_path: Path) -> None:
    assert main([str(ESP), "--out", str(tmp_path)]) == 0
    content = esp_content()
    ekm, plan = plan_for(content.compose(read_record(tmp_path / "records" / "casing.json")), content)
    assert ekm.parameters["casing_width_mm"].value == 3790
    assert plan.parts and (tmp_path / "system.md").is_file()


def test_the_esp_load_checks_the_wall_stiffeners_of_its_subsystems(tmp_path: Path) -> None:
    """ADR-0021: the project load comes from the ESP; without one a wall is NOT CHECKED, never passed."""
    content = esp_content()

    def structure(path: Path, sid: str) -> Any:
        sub = resolve_system(path).subsystems[sid]
        ekm, plan = plan_for(content.compose(sub.data), content)
        return stiffener_checks(ekm, plan, content.bases)[0]

    ok = structure(ESP, "casing")
    assert ok.status.value == "pass_unapproved_criterion" and "governing" in ok.detail
    assert "NOT CHECKED (outside the method's validity)" in ok.detail  # the short stub beside a door

    def higher(data: dict[str, Any]) -> None:
        data["parameters"]["design_pressure_kpa"]["value"] = 8

    high = structure(variant(tmp_path, higher), "casing")
    assert high.failed and "utilisation above 1" in high.detail

    standalone = tomllib.loads((EXAMPLES / "casing_wall_synthetic.toml").read_text(encoding="utf-8"))
    ekm, plan = plan_for(content.compose(standalone), content)
    alone = stiffener_checks(ekm, plan, content.bases)[0]
    assert alone.status.value == "pass_unapproved_criterion" and alone.detail.startswith("NOT CHECKED")
