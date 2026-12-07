"""End-to-end: hopper EKM record -> iaiep-build -> FreeCAD worker container -> checked outputs. Needs Docker and the
worker image:

docker build --build-arg UID=$(id -u) -t iaiep-freecad-worker:dev workers/freecad
uv run pytest -m integration
"""

import json
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

from iaiep.cad.cli import main
from iaiep.cad.worker import WorkerSettings

EXAMPLE = Path(__file__).parents[2] / "domains" / "esp" / "examples" / "hopper_synthetic.toml"


def _worker_image_available() -> bool:
    if shutil.which("docker") is None:
        return False
    image = WorkerSettings.from_env().image
    return subprocess.run(["docker", "image", "inspect", image], capture_output=True, check=False).returncode == 0


@pytest.mark.integration
@pytest.mark.skipif(not _worker_image_available(), reason="Docker or the FreeCAD worker image is not available")
def test_synthetic_hopper_end_to_end(tmp_path: Path) -> None:
    out = tmp_path / "hopper"
    assert main([str(EXAMPLE), "--out", str(out), "--drawings"]) == 0
    report = json.loads((out / "report.json").read_text())
    assert not [c for c in report["checks"] if c["status"] == "fail"]
    ids = {c["id"] for c in report["checks"]}
    assert {"key.valley_angle_deg", "rule.min-valley-angle@0.1.0.measured"} <= ids  # hopper verification ran
    assert report["based_on"] == "esp.hopper-trough@0.5.0" and report["domain"]["key_values"]
    assert {"P0000-HOP-0001.pdf", "hopper.step", "hopper.FCStd", "flat_P1.dxf"} <= set(report["files_sha256"])
    register = json.loads((out / "register.json").read_text())
    lower = register["drawings"][1]  # one drawing per scope; the bottom panels are nested in the lower part
    assert (lower["number"], lower["scope"]["ids"]) == ("P0000-HOP-0001-A1", ["LowerPart"])
    assert [n["assembly_of"] for n in register["sub_drawing_list"]] == ["P0000-HOP-0001-A1"] * 2
    assert all((out / d["file"]).is_file() for d in register["drawings"])


@pytest.mark.integration
@pytest.mark.skipif(not _worker_image_available(), reason="Docker or the FreeCAD worker image is not available")
def test_end_wall_bending_inside_a_tier_end_to_end(tmp_path: Path) -> None:
    # The mitred plates at the bend must not overlap; dimensions must still be exact. Without the accessories: they
    # are placed on named panels, and EndOutlet-T2 becomes two plates when the end wall bends inside tier 2. Built
    # without drawings (the default): no PDF, and the drawing checks are reported as not run, not as passed.
    with EXAMPLE.open("rb") as fh:
        data = tomllib.load(fh)
    data["parameters"]["end_wall_vertical_height_mm"]["value"] = 1800
    data["components"] = []
    record = tmp_path / "ekm_record.json"
    record.write_text(json.dumps(data), encoding="utf-8")
    out = tmp_path / "hopper"
    assert main([str(record), "--out", str(out)]) == 0
    assert "EndOutlet-T2-upper" in json.loads((out / "result.json").read_text())["measurements"]["panels"]
    checks = {c["id"]: c["status"] for c in json.loads((out / "report.json").read_text())["checks"]}
    assert checks["drawings"] == "not_run" and checks["native.identities"] == "pass"
    assert not list(out.glob("*.pdf")) and (out / "hopper.step").is_file()
    ekm = json.loads((out / "ekm.json").read_text())
    assert ekm["parameters"]["end_wall_vertical_height_mm"]["value"] == 1800


SCREEN = EXAMPLE.parent / "inlet_screen_synthetic.toml"


@pytest.mark.integration
@pytest.mark.skipif(not _worker_image_available(), reason="Docker or the FreeCAD worker image is not available")
def test_synthetic_screen_field_end_to_end(tmp_path: Path) -> None:
    """Bent plates with holes and slots, flat plates from an outline and notched members, repeated with "each"
    (ADR-0017): the solids' volumes (holes and notches included) match the plan, the hooks pass through the
    suspension plate's slots, the guide bar's notches clear the plates and the flap hooks clear the bar, each flat
    pattern has its holes, slots and bend lines, and identical sub-assemblies share one drawing."""
    out = tmp_path / "screen"
    assert main([str(SCREEN), "--out", str(out), "--drawings"]) == 0
    checks = {c["id"]: c for c in json.loads((out / "report.json").read_text())["checks"]}
    roles = ("screen_plate", "hook", "suspension_plate", "baffle_support", "flap_hook", "flap_bar", "guide_bar")
    assert all(checks[f"model.{r}"]["status"] == "pass" for r in roles)
    assert checks["model.no_interference"]["status"] == "pass"
    assert "70 holes, 2 bend lines" in checks["dxf.P3"]["detail"]
    assert "8 openings or slots" in checks["dxf.P5"]["detail"]
    assert checks["design.assumed_values"]["status"] == "pass_unapproved_criterion"  # the K-factor
    register = json.loads((out / "register.json").read_text())
    assert [(d["description"], d["quantity"]) for d in register["delivery_list"]] == [
        ("Baffle", 8),
        ("Flap", 4),
        ("Screen plate", 4),
        ("Suspension plate", 1),
        ("Guide cross bar", 1),
    ]
