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
RAPPING_DRIVE = EXAMPLE.parent / "rapping_drive_synthetic.toml"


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
    assert not [c for c in report["checks"] if c["status"] == "fail" and c["severity"] == "error"]
    ids = {c["id"] for c in report["checks"]}
    assert {"key.valley_angle_deg", "rule.min-valley-angle@0.1.0.measured"} <= ids  # hopper verification ran
    status = {c["id"]: c["status"] for c in report["checks"]}
    # ADR-0033/0034: one body, every declared joint touching in the CAD model, only declared joints joining the parts.
    assert status["model.connected"] == status["model.joined"] == "pass"
    assert all(v == "pass" for k, v in status.items() if k.startswith("model.joint."))
    assert len([k for k in status if k.startswith("model.joint.")]) >= 20
    assert report["based_on"] == "esp.hopper-trough@0.8.0" and report["domain"]["key_values"]
    assert {"P0000-HOP-0001.pdf", "hopper.step", "hopper.FCStd", "flat_P1.dxf"} <= set(report["files_sha256"])
    register = json.loads((out / "register.json").read_text())
    lower = register["drawings"][1]  # one drawing per scope; the bottom panels are nested in the lower part
    assert (lower["number"], lower["scope"]["ids"]) == ("P0000-HOP-0001-A1", ["LowerPart"])
    assert [n["assembly_of"] for n in register["sub_drawing_list"]] == ["P0000-HOP-0001-A1"] * 2
    assert all((out / d["file"]).is_file() for d in register["drawings"])


@pytest.mark.integration
@pytest.mark.skipif(not _worker_image_available(), reason="Docker or the FreeCAD worker image is not available")
def test_synthetic_rapping_drive_drawings_include_bought_in_extents(tmp_path: Path) -> None:
    out = tmp_path / "rapping-drive"
    assert main([str(RAPPING_DRIVE), "--out", str(out), "--drawings"]) == 0
    checks = {c["id"]: c["status"] for c in json.loads((out / "report.json").read_text())["checks"]}
    assert checks["model.no_interference"] == "pass"
    assert checks["worker.view.ViewFront.inside_frame"] == "pass"
    assert checks["worker.view.ViewTop.inside_frame"] == "pass"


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
    assumed = checks["design.assumed_values"]  # the K-factor
    assert (assumed["status"], assumed["criterion_approved"]) == ("pass", False)
    register = json.loads((out / "register.json").read_text())
    assert [(d["description"], d["quantity"]) for d in register["delivery_list"]] == [
        ("Baffle", 8),
        ("Flap", 4),
        ("Screen plate", 4),
        ("Suspension plate", 1),
        ("Guide cross bar", 1),
    ]


@pytest.mark.integration
@pytest.mark.skipif(not _worker_image_available(), reason="Docker or the FreeCAD worker image is not available")
def test_synthetic_bracket_is_built_and_checked_against_its_rule_sets(tmp_path: Path) -> None:
    """ADR-0028: the FreeCAD solid matches the plan the geometry facts come from; strength stays inconclusive."""
    out = tmp_path / "bracket"
    assert main([str(EXAMPLE.parent / "bracket_synthetic.toml"), "--out", str(out)]) == 0
    report = json.loads((out / "report.json").read_text())
    checks = {c["id"]: c for c in report["checks"]}
    assert checks["model.bracket"]["status"] == "pass" and "100.0 x 184.7 mm" in checks["dxf.P1"]["detail"]
    assert all(checks[f"acceptance.TEST-GEO@2.0/GEO-0{i}"]["status"] == "pass" for i in range(1, 6))
    assert checks["acceptance"]["status"] == "inconclusive"
    assert report["acceptance"]["rule_sets"] == ["TEST-GEO@2.0", "TEST-STR@1.0"]


@pytest.mark.integration
@pytest.mark.skipif(not _worker_image_available(), reason="Docker or the FreeCAD worker image is not available")
def test_a_bracket_change_is_rebuilt_by_freecad_before_it_is_approved(tmp_path: Path) -> None:
    """ADR-0029: baseline and change are both built by the worker; the new revision records the new CAD files."""
    import uuid

    from iaiep import revisions as rv
    from iaiep.acceptance import load_rule_sets
    from iaiep.cad.change import cad_runner
    from iaiep.org import Organisation
    from iaiep_esp.content import esp_content

    org = Organisation.load(Path(__file__).parents[2] / "config" / "organisation.toml")
    data = tomllib.loads((EXAMPLE.parent / "bracket_synthetic.toml").read_text(encoding="utf-8"))
    store, content, sets, cad = rv.RevisionStore(tmp_path), esp_content(), load_rule_sets(), cad_runner([])
    first = rv.baseline(store, data, content, sets, "engineering_owner", org, cad)
    change = rv.ChangeRequest(
        schema_version=1,
        id=uuid.uuid4(),
        record=first.record,
        expected_revision=1,
        description="Plate 10 mm",
        rationale="test",
        proposed_by="intake_agent",
        operations=[rv.Operation(op="set_parameter", target="plate_thickness_mm", value=10, unit="mm")],
    )
    proposal = rv.propose(store, change, content, sets, org, cad)
    assert proposal.cad is not None and proposal.cad.ok and proposal.approvable
    dxf = json.loads((store.change_dir(first.record, change.id) / "build" / "report.json").read_text())
    assert "100.0 x 181.8 mm" in {c["id"]: c for c in dxf["checks"]}["dxf.P1"]["detail"]  # 164 + pi/2 x 11.3
    second = rv.approve(store, change.id, "engineering_owner", org)
    assert second.cad is not None and second.cad.files_sha256 != first.cad.files_sha256  # type: ignore[union-attr]


@pytest.mark.integration
@pytest.mark.skipif(not _worker_image_available(), reason="Docker or the FreeCAD worker image is not available")
def test_a_connected_change_builds_every_part_with_geometry_before_approval(tmp_path: Path) -> None:
    """ADR-0030: the complete M12 change set of the bracket assembly; FreeCAD builds the bracket and the plate."""
    import uuid

    from iaiep import revisions as rv
    from iaiep.acceptance import load_rule_sets
    from iaiep.cad.change import cad_runner, parse_set
    from iaiep.cad.system import system_records
    from iaiep.ekm.model import read_record
    from iaiep.org import Organisation
    from iaiep_esp.content import esp_content

    system = EXAMPLE.parent / "bracket_assembly_synthetic.toml"
    org = Organisation.load(Path(__file__).parents[2] / "config" / "organisation.toml")
    store, content, sets, cad = rv.RevisionStore(tmp_path), esp_content(), load_rule_sets(), cad_runner([])
    first = rv.baseline(
        store, rv.bundle(read_record(system), system_records(system)), content, sets, "engineering_owner", org, cad
    )
    assert (
        first.cad is not None
        and first.cad.ok
        and {k.split("/")[0] for k in first.cad.files_sha256} == {"bracket", "wall"}
    )
    sets_ = [
        "bracket.hole_diameter_mm=13mm",
        "screws.screw_diameter_mm=12mm",
        "nuts.thread_diameter_mm=12mm",
        "nuts.nut_height_mm=10mm",
        "washers.inner_diameter_mm=13mm",
        "washers.washer_thickness_mm=2.5mm",
        "wall.hole_diameter_mm=13mm",
        "screws.screw_length_mm=40mm",
        "bracket.hole_u_mm=[28,72]mm",
        "wall.hole_u_mm=[28,72]mm",
    ]
    change = rv.ChangeRequest(
        schema_version=1,
        id=uuid.uuid4(),
        record=first.record,
        expected_revision=1,
        description="M12 joint",
        rationale="test",
        proposed_by="intake_agent",
        operations=[parse_set(s) for s in sets_],
    )
    proposal = rv.propose(store, change, content, sets, org, cad)
    assert proposal.cad is not None and proposal.cad.ok and proposal.approvable
    assert rv.approve(store, change.id, "engineering_owner", org).number == 2
