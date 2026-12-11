"""A system record connects subsystem records (ADR-0020): the synthetic ESP drives the hopper and the casing, and the
interface between them is checked on their final values."""

import json
import tomllib
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from iaiep.cad import cli as build_cli
from iaiep.cad import joints
from iaiep.cad.arrangement import arrangement_plan
from iaiep.cad.build import build
from iaiep.cad.cli import plan_for
from iaiep.cad.connectivity import JointGap, PlanGeometry, connectivity_checks
from iaiep.cad.dependencies import check_inputs
from iaiep.cad.plan import BoughtIn, FoldedPlate, Plan, Plate, Profile, Tube
from iaiep.cad.plan_geometry import box, volume
from iaiep.cad.structure import stiffener_checks
from iaiep.cad.system import main, resolve_system
from iaiep.cad.transform import Rigid, move_part
from iaiep.checks import CheckResult, CheckStatus
from iaiep.ekm.model import derive, read_record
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
    interface = next(c for c in result.checks if c.id == "interface.hopper-casing.1")
    assert interface.unapproved  # a pass, but the interface criterion is not approved
    assert [(r.source, r.target) for r in result.system.derived_relationships() if r.kind == "interfaces_with"] == [
        ("hopper", "casing"),
        ("inlet", "casing"),
        ("casing", "roof"),
        ("casing", "structure"),
        ("structure", "collecting"),
        ("casing", "outlet"),
    ]


def test_resizing_the_esp_resizes_both_subsystems(tmp_path: Path) -> None:
    def longer(data: dict[str, Any]) -> None:
        data["parameters"]["field_lengths_mm"]["value"] = [4245, 4245]

    result = resolve_system(variant(tmp_path, longer))
    assert result.subsystems["hopper"].ekm.parameters["top_length_outside_mm"].value == 8500
    assert result.subsystems["casing"].ekm.parameters["casing_length_mm"].value == 8490
    assert not [c for c in result.checks if c.failed]


def test_the_interface_catches_a_subsystem_that_does_not_follow_the_esp(tmp_path: Path) -> None:
    def hopper_not_driven(data: dict[str, Any]) -> None:
        data["parameters"]["field_lengths_mm"]["value"] = [4245, 4245]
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
    # The short stub beside a door is outside the method's validity, so the wall is not fully checked (ADR-0028).
    assert ok.status.value == "inconclusive" and "governing" in ok.detail and ok.criterion_approved is False
    assert "NOT CHECKED (outside the method's validity)" in ok.detail

    def higher(data: dict[str, Any]) -> None:
        data["parameters"]["design_pressure_kpa"]["value"] = 8

    high = structure(variant(tmp_path, higher), "casing")
    assert high.failed and "utilisation above 1" in high.detail

    standalone = tomllib.loads((EXAMPLES / "casing_wall_synthetic.toml").read_text(encoding="utf-8"))
    ekm, plan = plan_for(content.compose(standalone), content)
    alone = stiffener_checks(ekm, plan, content.bases)[0]
    assert alone.status.value == "inconclusive" and alone.detail.startswith("NOT CHECKED")


def test_a_placement_moves_a_part_rigidly() -> None:
    """ADR-0022: rotation about the vertical axis, then the origin; a part keeps its shape and volume."""
    m = Rigid.about_z(90.0, (100.0, 0.0, 50.0))
    assert m.point((1.0, 0.0, 0.0)) == pytest.approx((100.0, 1.0, 50.0))
    assert m.vector((0.0, 1.0, 0.0)) == pytest.approx((-1.0, 0.0, 0.0))
    content = esp_content()
    _, plan = plan_for(content.compose(tomllib.loads((EXAMPLES / "casing_wall_synthetic.toml").read_text())), content)
    panel = next(p for p in plan.parts if p.role == "panel")
    moved = move_part(panel, m, lambda n: f"casing-{n}")
    assert moved.name == f"casing-{panel.name}" and volume(moved) == pytest.approx(volume(panel))
    x0, y0, z0, x1, y1, z1 = box(panel)
    assert box(moved) == pytest.approx((100 - y1, x0, z0 + 50, 100 - y0, x1, z1 + 50))


def test_the_esp_arrangement_places_the_casing_on_the_hopper_and_lists_the_subsystems() -> None:
    result = resolve_system(ESP)
    record, plan = arrangement_plan(result.system, {sid: (s.ekm, s.content) for sid, s in result.subsystems.items()})
    top = {a.id: a.drawing_number for a in plan.assemblies if a.parent is None}
    assert top == {
        "hopper": "P0000-HOP-0001",
        "casing": "P0000-CAS-0001",
        "inlet": "P0000-INZ-0001",
        "outlet": "P0000-ONZ-0001",
        "roof": "P0000-ROF-0001",
        "structure": "P0000-PST-0001",
        "collecting": "P0000-CLP-0001",
    }
    assert all(p.assembly for p in plan.parts if p.op != "bought_in")
    height = float(result.subsystems["hopper"].ekm.parameters["height_mm"].value)  # type: ignore[arg-type]
    casing = [box(p) for p in plan.parts if p.name.startswith("casing-") and p.role == "panel"]
    assert min(b[2] for b in casing) == pytest.approx(height)
    # The hopper sits at the ESP's origin: its parts are where its own plan has them.
    content = esp_content()
    _, alone = plan_for(content.compose(result.subsystems["hopper"].data), content)
    assert box(next(p for p in plan.parts if p.name == f"hopper-{alone.parts[0].name}")) == pytest.approx(
        box(alone.parts[0])
    )
    assert not plan.drawing.assembly_drawings
    assert [d.expected_mm for d in plan.drawing.dimensions] == pytest.approx(
        [8000, 1300, 2250, 3800, height, height + 6000]
    )
    assert "+4200 mm" in plan.drawing.notes[2] and record.parameters["hopper.height_mm"].value == height


def test_the_outlet_nozzle_is_built_along_the_gas_flow_from_its_local_frame() -> None:
    """ADR-0023: the pattern builds a truncated pyramid with z as its axis; build_frame turns it so the gas flows in
    +x. Stiffeners on the tapering walls end at the hips (clip_to_plate), the flange frame stands clear of them."""
    content = esp_content()
    data = tomllib.loads((EXAMPLES / "outlet_nozzle_synthetic.toml").read_text(encoding="utf-8"))
    _, plan = plan_for(content.compose(data), content)
    boxes = [box(p) for p in plan.parts]
    assert min(b[0] for b in boxes) == pytest.approx(0, abs=1e-6)  # starts on the casing's end plane
    assert max(b[3] for b in boxes) > 1300  # reaches the flange plane along +x
    assert max(b[4] for b in boxes) == pytest.approx(-min(b[1] for b in boxes))  # centred across
    panels = {p.name: box(p) for p in plan.parts if p.role == "panel"}
    assert panels["Top-P1"][5] > panels["Bottom-P1"][5]  # the top wall is up (+z), not along the flow
    stiffeners = [p for p in plan.parts if isinstance(p, Profile) and p.role == "stiffener"]
    assert stiffeners and all(s.section.name == "FB80x8" for s in stiffeners)
    assert {p.role for p in plan.parts} == {"panel", "stiffener", "flange frame", "hip member", "joint strip"}
    hips = [p for p in plan.parts if p.role == "hip member"]
    assert len(hips) == 8  # four hips, split at the panel joint


def test_inside_the_esp_the_casing_ends_are_open_for_the_nozzles(tmp_path: Path) -> None:
    result = resolve_system(ESP)
    casing = result.subsystems["casing"]
    content = esp_content()
    _, plan = plan_for(content.compose(casing.data), content)
    assert {p.zone.rsplit("-", 1)[0] for p in plan.parts if p.role == "panel"} == {"CasingSideLeft", "CasingSideRight"}
    assert [p.name for p in plan.parts if p.op == "bought_in"] == ["door_side"]  # the end door goes with its wall
    assert all(c.status.value != "fail" for c in result.checks if c.id.startswith("interface."))

    def closed(data: dict[str, Any]) -> None:
        data["subsystems"][1]["drives"]["casing_closed_ends"] = True

    failed = [c.id for c in resolve_system(variant(tmp_path, closed)).checks if c.failed]
    assert failed == ["interface.inlet-casing.3", "interface.casing-outlet.3"]


def test_the_inlet_nozzle_chamber_is_open_to_the_casing_and_stiffened_all_round() -> None:
    """ADR-0023 slice B: the chamber's sections follow the outer-wall profile; the straight sides start where the outer
    wall passes the flare start (a wall that vanishes below); plates meeting at the reflex corners are mitred; the
    stiffener rings run round every wall and are interrupted at the door."""
    content = esp_content()
    data = tomllib.loads((EXAMPLES / "inlet_nozzle_synthetic.toml").read_text(encoding="utf-8"))
    ekm, plan = plan_for(content.compose(data), content)
    panels = {p.name: box(p) for p in plan.parts if p.role == "panel"}
    assert max(b[3] for b in panels.values()) == pytest.approx(0, abs=1e-6)  # nothing beyond the casing's end plane
    assert [n for n in panels if n.startswith("Outer-")] == [f"Outer-{k}" for k in range(1, 6)]
    side_start = float(ekm.parameters["side_start_level_mm"].value)  # type: ignore[arg-type]
    assert side_start == pytest.approx(1200 + 1100 * 400 / 500)  # between two profile points
    assert panels["SideLeft"][2] == pytest.approx(side_start)
    assert max(panels["Roof"][5], panels["FlareLeftTop"][5]) == pytest.approx(6000, abs=10)  # up to the opening top
    mitred = {c.target for c in plan.cuts if c.point is not None}
    assert {"FlareLeft", "SideLeft", "Roof", "BoxInner"} <= mitred
    rings = [p for p in plan.parts if isinstance(p, Profile) and p.name.startswith("Ring-")]
    assert {p.zone.rstrip("-0123456789") for p in rings} == {
        "FlareLeft",
        "SideLeft",
        "Outer",
        "SideRight",
        "FlareRight",
    }
    left = {p.name.split("-")[2] for p in rings if p.zone == "FlareLeft"}
    right = {p.name.split("-")[2] for p in rings if p.zone == "FlareRight"}
    assert right - left == {"05", "06", "07"}  # the rings crossing the door leave pieces too short to keep
    posts = [p for p in plan.parts if p.role == "corner post"]
    assert sorted(p.zone for p in posts) == ["FlareLeft", "SideRight"]  # one per side/flare corner


def test_the_inlet_transition_is_two_developed_plates_on_the_box_with_a_bolted_ring_flange() -> None:
    """ADR-0023 slice C: the transition stands on the box seat (whose top plates are trimmed flush there), its two
    halves are folded plates with their flat patterns, the flange halves carry the bolt holes, none on a seam."""
    content = esp_content()
    data = tomllib.loads((EXAMPLES / "inlet_nozzle_synthetic.toml").read_text(encoding="utf-8"))
    ekm, plan = plan_for(content.compose(data), content)
    halves = [p for p in plan.parts if isinstance(p, FoldedPlate)]
    assert [p.name for p in halves] == ["Transition-1", "Transition-2"]
    top = float(ekm.parameters["box_level_mm"].value) + 500 + 700  # type: ignore[arg-type]
    assert max(b[5] for b in map(box, halves)) > top  # trimmed at the flange plane by a cut
    trims = {c.target for c in plan.cuts if c.point is not None and c.normal == (0.0, 0.0, 1.0)}
    assert {"Transition-1", "Transition-2", "BoxInner", "BoxOuter", "BoxLeft", "BoxRight"} <= trims
    holes = Counter(c.target for c in plan.cuts if c.outline is not None and c.target.startswith("Flange-"))
    assert holes == {"Flange-1": 12, "Flange-2": 12}
    assert len([p for p in plan.parts if p.name.startswith("Strut-")]) == 4


def test_the_hot_roof_is_a_grid_of_stiffened_panels_with_suspension_frames_and_doors() -> None:
    """ADR-0024: panels in strips and sections from the rules; a beam on every panel edge that has a section; cross
    channels at the pitch but none near a support frame or a door; each suspension on a welded support frame over a
    cut-out in its panel: channels between the edge beams, a cover plate on them, the support plate and four lugs, the
    opening through both plates."""
    content = esp_content()
    data = tomllib.loads((EXAMPLES / "casing_roof_synthetic.toml").read_text(encoding="utf-8"))
    _, plan = plan_for(content.compose(data), content)
    panels = {p.name: box(p) for p in plan.parts if p.role == "panel"}
    assert sorted(panels) == sorted(f"Roof{s}{k}" for s in ("Right", "Middle", "Left") for k in "AB")
    assert min(b[0] for b in panels.values()) == pytest.approx(-4000) and max(b[4] for b in panels.values()) == 1900
    beams = [p for p in plan.parts if p.role == "beam"]
    assert len(beams) == 10  # two edges on each side strip, one on the middle strip, in two sections
    # Along x: the support frames on the side strips (760 mm plates, 150 mm clear), the doors on the middle strip
    # (700 mm clear).
    keep_clear = {
        "RoofRight": [(-2000, 530), (2660, 530)],
        "RoofLeft": [(-2000, 530), (2660, 530)],
        "RoofMiddle": [(-1350, 700), (2660, 700)],
    }
    crosses = [p for p in plan.parts if p.name.startswith("Cross-")]
    assert crosses
    for c in crosses:
        x = box(c)[3]  # the channel's web runs from its origin towards -x
        assert all(abs(x - px) > d for px, d in keep_clear[c.zone.rstrip("AB")])
    holes = Counter(c.target for c in plan.cuts if c.outline is not None)
    assert holes["Support-1"] == holes["FrameCover-1"] == 1  # the suspension opening
    assert holes["RoofRightA"] == 1 and holes["RoofMiddleA"] == 1  # the frame's cut-out, the door
    frame = {p.name: box(p) for p in plan.parts if p.assembly == "SupportFrame-1"}
    assert sorted(n.split("-")[0] for n in frame) == sorted(
        ["FrameLong"] * 2 + ["FrameShort"] * 2 + ["FrameCover", "Support"] + ["Lug"] * 4
    )
    channels = [b for n, b in frame.items() if n.startswith("Frame") and "Cover" not in n]
    cover, support = frame["FrameCover-1"], frame["Support-1"]
    assert {b[2] for b in channels} == {5} and {b[5] for b in channels} == {cover[2]} == {105}  # UPN 100 on the panel
    assert support[2] == pytest.approx(cover[5]) and min(b[2] for n, b in frame.items() if n.startswith("Lug")) == (
        pytest.approx(support[5])
    )
    # The long channels run between the side strip's beam lines (60 mm clear of them), the plates centred on the point.
    assert min(b[1] for b in channels) == pytest.approx(-1900 + 60 + 60)
    assert max(b[4] for b in channels) == pytest.approx(-1900 + 1080 - 60 - 60)
    assert (cover[0] + cover[3]) / 2 == pytest.approx(-2000) and (cover[1] + cover[4]) / 2 == pytest.approx(-1360)


def test_the_rapping_drive_models_the_major_assembly_envelopes() -> None:
    content = esp_content()
    data = tomllib.loads((EXAMPLES / "rapping_drive_synthetic.toml").read_text(encoding="utf-8"))
    ekm, plan = plan_for(content.compose(data), content)
    members = [p for p in plan.parts if isinstance(p, Profile) and p.role == "support-frame member"]
    assert len(members) == 4
    assert {p.section.name for p in members} == {"L100x70x8"}
    assert {p.length_mm for p in members} == {900}
    assert {p.direction for p in members} == {(1.0, 0.0, 0.0), (0.0, 1.0, 0.0)}
    assert {p.origin[:2] for p in members} == {
        (-450, -450),
        (-450, 450),
        (450, -450),
    }
    support_sides = [p for p in plan.parts if isinstance(p, Plate) and p.role == "support bracket"]
    assert len(support_sides) == 4
    head_panels = [p for p in plan.parts if isinstance(p, Plate) and p.role == "head panel"]
    assert len(head_panels) == 8
    gussets = [p for p in plan.parts if isinstance(p, Plate) and p.role == "head support gusset"]
    assert len(gussets) == 2
    housings = [p for p in plan.parts if isinstance(p, Tube) and p.role == "housing shell"]
    assert {p.length_mm for p in housings} == {180, 710}
    shafts = [p for p in plan.parts if isinstance(p, Tube) and p.role == "drive shaft"]
    assert len(shafts) == 1 and shafts[0].length_mm == 878
    motors = [p for p in plan.parts if isinstance(p, BoughtIn)]
    assert len(motors) == 1
    assert motors[0].designation == "SYN-GEAR-MOTOR" and motors[0].mass_kg == 42
    assert ekm.parameters["rapping_frame_inner_width_mm"].value == 760
    assert ekm.parameters["rapping_motor_included"].value is True


def test_the_primary_structure_is_a_portal_inside_the_casing_at_every_column_line() -> None:
    """ADR-0025: the ESP's fields give the column lines; a portal at each, inside the casing: columns against the side
    walls' inner faces from the casing's bottom to the roof, the end portals inside the casing's ends, a roof girder
    under the roof, a stay at every inner bracing level and a V of diagonals in every bay, the V's legs apart."""
    result = resolve_system(ESP)
    structure = result.subsystems["structure"].ekm
    assert structure.parameters["column_lines_mm"].value == [-3995, 0, 3995]
    _, plan = plan_for(structure, result.subsystems["structure"].content)
    columns = [box(p) for p in plan.parts if p.role == "column"]
    assert len(columns) == 6
    assert min(b[1] for b in columns) == pytest.approx(-1895) and max(b[4] for b in columns) == pytest.approx(1895)
    assert {b[5] for b in columns} == {6000} and {b[2] for b in columns} == {20}  # on the foot plates, up to the roof
    xs = sorted({round((b[0] + b[3]) / 2) for b in columns})
    assert xs == [-3995 + 110, 0, 3995 - 110]  # the end portals by half a portal's width inside the ends
    girders = [box(p) for p in plan.parts if p.role == "girder flange"]
    assert max(b[5] for b in girders) == 6000 and min(b[0] for b in girders) == pytest.approx(-3995)
    assert len([p for p in plan.parts if p.role == "stay"]) == 3  # two bays: one inner level per portal
    diagonals = [box(p) for p in plan.parts if p.role == "diagonal"]
    assert len(diagonals) == 12 and min(max(abs(b[1]), abs(b[4])) for b in diagonals) > 120  # the V's legs apart


def test_collecting_hinges_span_the_beam_tube_and_suspension_pipe_centres() -> None:
    result = resolve_system(ESP)
    collecting = result.subsystems["collecting"]
    values = collecting.ekm.parameters
    _, plan = plan_for(collecting.ekm, collecting.content)
    specifications = values["collecting_hinges_mm"].value
    hanger_values = values["collecting_hangers_mm"].value
    row_values = values["collecting_rows_y_mm"].value
    hinges = [part for part in plan.parts if part.role == "hinge"]
    beam_tube_z = values["collecting_beam_tube_z_mm"].value
    hanger_z = values["collecting_hanger_z_mm"].value

    assert isinstance(specifications, list)
    assert isinstance(hanger_values, list)
    assert isinstance(row_values, list)
    assert isinstance(beam_tube_z, (int, float))
    assert isinstance(hanger_z, (int, float))
    hanger_lines = {field: (start, end) for start, end, field in hanger_values}

    assert len(hinges) == len(specifications) == (len(row_values[1:-1]) * len(hanger_lines) * 2)
    for specification, hinge in zip(specifications, hinges, strict=True):
        x, y, direction, field = specification
        x0, y0, z0, x1, y1, z1 = box(hinge)
        assert x0 <= x <= x1 and y0 <= y <= y1
        assert x in hanger_lines[field]
        assert direction in (-1, 1)
        assert z0 < beam_tube_z < z1 and z0 < hanger_z < z1


def test_the_structure_collecting_interface_rejects_a_different_hanger_level(tmp_path: Path) -> None:
    def raise_suspension_pipe(data: dict[str, Any]) -> None:
        structure = next(s for s in data["subsystems"] if s["id"] == "structure")
        structure["drives"]["structure_suspension_pipe_height_mm"] = 660

    result = resolve_system(variant(tmp_path, raise_suspension_pipe))
    failures = [c for c in result.checks if c.failed and c.id.startswith("interface.structure-collecting.")]

    assert len(failures) == 1
    assert "collecting_hanger_z_mm" in failures[0].detail
    assert "structure_suspension_z_mm" in failures[0].detail


def test_the_collecting_guide_tube_offset_follows_the_reference_dimensions(tmp_path: Path) -> None:
    def reference_guide(data: dict[str, Any]) -> None:
        collecting = next(s for s in data["subsystems"] if s["id"] == "collecting")
        collecting["drives"]["collecting_guide_overlap_mm"] = 0
        collecting["drives"]["collecting_guide_bar_top_above_tube_top_mm"] = 55

    result = resolve_system(variant(tmp_path, reference_guide))
    collecting = result.subsystems["collecting"]
    _, plan = plan_for(collecting.ekm, collecting.content)
    bar = next(part for part in plan.parts if part.name == "GuideBar-1")
    tube = next(part for part in plan.parts if part.name == "GuideTube-1")

    assert box(bar)[5] == pytest.approx(collecting.ekm.parameters["collecting_bottom_mm"].value)
    assert box(bar)[5] - box(tube)[5] == pytest.approx(55)


def test_no_design_value_is_hidden_in_the_examples_or_patterns() -> None:
    """ADR-0032: every design value of every example record (patterns composed in) has a name."""
    from iaiep.cad.checks import hidden_values

    content = esp_content()
    found = {}
    for path in sorted(EXAMPLES.glob("*.toml")):
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        if "elements" in data or "pattern" in data:
            found[path.name] = hidden_values(content.compose(data))
    assert len(found) >= 11 and not any(found.values()), {k: v for k, v in found.items() if v}


def test_the_whole_esp_is_one_body_its_joints_modelled() -> None:
    """ADR-0033: every part of the synthetic ESP is joined to the rest through modelled parts: truss end plates,
    gussets, joint strips and the outer rows' brackets. No gap is certain from the plan (the CAD model decides)."""
    result = resolve_system(ESP)
    _, plan = arrangement_plan(result.system, {sid: (s.ekm, s.content) for sid, s in result.subsystems.items()})
    (check,), bodies = connectivity_checks(plan, JointGap(1.0, "test", False), None, CheckStatus.FAIL, "the system")
    assert len(bodies.bodies) == 1 and check.status is CheckStatus.NOT_RUN
    roles = Counter(p.role for p in plan.parts)
    assert roles["gusset"] == 2 * roles["diagonal"] and roles["joint strip"] == 4 and roles["bracket"] >= 8


def test_a_joint_strip_too_narrow_for_the_gap_is_traced_to_its_lap() -> None:
    """A single record: the strip no longer reaches the plates, so the outlet's second panels are a separate body,
    inconclusive (it might be joined through another subsystem); the trace finds the value that moves the gap."""
    content = esp_content()
    data = tomllib.loads((EXAMPLES / "outlet_nozzle_synthetic.toml").read_text(encoding="utf-8"))
    data["parameters"]["outlet_joint_strip_lap_mm"] = {"value": -15, "unit": "mm", "status": "specified", "source": "t"}
    ekm, plan = plan_for(content.compose(data), content)
    checks, _ = connectivity_checks(plan, JointGap.of(content.bases), None, CheckStatus.INCONCLUSIVE, "this design")
    assert {c.status for c in checks} == {CheckStatus.INCONCLUSIVE}
    loose = next(c for c in checks if "Bottom-P2" in c.detail)
    names, note = check_inputs(loose.id, ekm, data, content, {})
    assert "outlet_joint_strip_lap_mm" in names and note == ""


def _hopper_joints(mutate: Any = None) -> dict[str, CheckResult]:
    content = esp_content()
    data = tomllib.loads((EXAMPLES / "hopper_synthetic.toml").read_text(encoding="utf-8"))
    ekm, _ = derive(content.compose(data), content.packages)
    built = build(ekm, content.library)
    plan = build_cli.build_plan(ekm, built)
    if mutate is not None:
        plan = mutate(plan)
    joint = JointGap.of(content.bases)
    geometry = PlanGeometry.of(plan, joint.mm)
    found = joints.resolve(ekm, built.element_parts, plan, geometry, built.joints)
    return {c.id: c for c in joints.joint_checks(ekm, found, geometry, joint, None, CheckStatus.INCONCLUSIVE)}


def test_the_hopper_declares_its_joints_and_none_is_certainly_missing() -> None:
    """ADR-0034: declared joints part by part; from the plan a joint can only be shown missing (CAD passes it)."""
    checks = _hopper_joints()
    assert {"model.joint.stiffeners", "model.joint.bracing-truss-end", "model.joint.level_1-pipe"} <= set(checks)
    assert not [c for c in checks.values() if c.failed]
    assert checks["model.joined"].status is CheckStatus.NOT_RUN  # the pattern's joints are complete


def test_a_stiffener_on_the_wrong_panel_fails_its_joint_though_it_touches_the_hopper() -> None:
    """Moved onto the panel above, the stiffener still touches the hopper (one body) but not its own panel."""

    def move(plan: Plan) -> Plan:
        parts = {p.name: p for p in plan.parts}
        lower, upper = parts["SideLeft-T1"], parts["SideLeft-T2"]
        assert isinstance(lower, Plate) and isinstance(upper, Plate)
        shift = [b - a for a, b in zip(lower.outline[0], upper.outline[0], strict=True)]
        stiff = parts["Stiff-SideLeft-T1-03"]
        assert isinstance(stiff, Profile)
        moved = stiff.model_copy(update={"origin": tuple(o + s for o, s in zip(stiff.origin, shift, strict=True))})
        return plan.model_copy(update={"parts": [moved if p.name == stiff.name else p for p in plan.parts]})

    check = _hopper_joints(move)["model.joint.stiffeners"]
    assert check.failed and "Stiff-SideLeft-T1-03" in check.detail


def test_a_missing_truss_end_plate_fails_the_joints_it_was_part_of() -> None:
    def drop(plan: Plan) -> Plan:
        return plan.model_copy(update={"parts": [p for p in plan.parts if p.name != "Truss-1-end-L"]})

    checks = _hopper_joints(drop)
    assert checks["model.joint.bracing-truss-end"].failed and checks["model.joint.bracing-truss-wall"].failed
    assert "Truss-1-end-L is not in the plan" in checks["model.joint.bracing-truss-end"].detail


def test_a_record_replaces_a_pattern_joint_by_its_id_and_cannot_name_an_unknown_element() -> None:
    content = esp_content()
    data = tomllib.loads((EXAMPLES / "hopper_synthetic.toml").read_text(encoding="utf-8"))
    own = {"id": "stiffeners", "between": ["stiffeners", "shell"], "kind": "bolt", "source": "test"}
    ekm = content.compose({**data, "joints": [own]})
    assert [j.kind for j in ekm.joints if j.id == "stiffeners"] == ["bolt"] and ekm.joints_complete
    with pytest.raises(ValueError, match="joint extra: no element or component 'nothing'"):
        content.compose({**data, "joints": [{**own, "id": "extra", "between": ["stiffeners", "nothing"]}]})


def test_an_argument_a_capability_does_not_take_is_refused_with_the_nearest_one() -> None:
    """ADR-0035: a key in the wrong place (here the pattern flag joints_complete under the bracing element's
    arguments, as TOML puts a key after a table) or misspelt in a truss is refused, not ignored."""
    content = esp_content()
    data = tomllib.loads((EXAMPLES / "hopper_synthetic.toml").read_text(encoding="utf-8"))
    ekm, _ = derive(content.compose(data), content.packages)

    def with_args(update: dict[str, Any]) -> Any:
        return ekm.model_copy(
            update={
                "elements": [
                    e.model_copy(update={"args": {**e.args, **update}}) if e.id == "bracing" else e
                    for e in ekm.elements
                ]
            }
        )

    with pytest.raises(ValueError, match="capability spans takes no argument 'joints_complete'"):
        build(with_args({"joints_complete": True}), content.library)
    trusses = ekm.values()["bracing_trusses"]
    assert isinstance(trusses, list)
    truss = {**trusses[0], "end_plate_thicknes_mm": 10}
    typo = r"trusses\[0\] takes no argument 'end_plate_thicknes_mm' \(did you mean 'end_plate_thickness_mm'"
    with pytest.raises(ValueError, match=typo):
        build(with_args({"trusses": [truss]}), content.library)
    without = {k: v for k, v in trusses[0].items() if k != "depth_mm"}
    with pytest.raises(ValueError, match="spans needs the argument 'depth_mm'"):
        build(with_args({"trusses": [without]}), content.library)


def test_a_corner_bracket_given_as_plate_outlines_hangs_on_its_column() -> None:
    """ADR-0036: bracket plates given as outlines in the column's frame (synthetic sizes): each has the area of its
    outline and the thickness of its row, both corners mirror, and the box is joined to the hopper."""
    content = esp_content()
    data = tomllib.loads((EXAMPLES / "hopper_synthetic.toml").read_text(encoding="utf-8"))
    rows = [
        {"role": "corner_face", "thickness_mm": 12, "size_mm": [400, 500], "dims_mm": [300, 50], "level_mm": 80},
        {"role": "corner_web", "thickness_mm": 12, "size_mm": [400, 420], "dims_mm": [10, 250], "level_mm": 80},
        {"role": "corner_lap", "thickness_mm": 8, "size_mm": [350, 400], "level_mm": 80},
        {"role": "corner_seat", "thickness_mm": 12, "size_mm": [350, 250], "dims_mm": [100], "level_mm": 80},
        {"role": "corner_bar", "thickness_mm": 12, "size_mm": [500, 100], "dims_mm": [350], "level_mm": 80},
    ]
    data["parameters"]["bracket_plates_corner"] = {"value": rows, "status": "specified", "source": "synthetic test"}
    _, plan = plan_for(content.compose(data), content)
    corner = {p.name: p for p in plan.parts if p.role == "bracket plate" and p.zone.startswith("End")}
    assert len(corner) == 4 * len(rows)  # four corner columns

    def area(points: list[tuple[float, float]]) -> float:
        return (
            abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1], strict=True))) / 2
        )

    areas = {  # the rows' outlines written out with their sizes (face: n back from the column, z up from the stub)
        "01": area([(0, 0), (0, 500), (400, 500), (300, 80), (50, 0)]),
        "02": area([(0, 0), (250, 0), (400, 420), (0, 420)]),
        "04": area([(0, 0), (350, 0), (350, 100), (0, 250)]),
        "05": area([(0, 0), (500, 0), (500, 100), (0, 100)]),
    }
    for name, part in corner.items():
        assert isinstance(part, Plate)
        k = name.rsplit("-", 1)[1]
        if k in areas:
            assert volume(part) == pytest.approx(areas[k] * part.thickness_mm, rel=1e-9), name
    _, bodies = connectivity_checks(plan, JointGap(1.0, "test", False), None, CheckStatus.FAIL, "the hopper")
    assert not [b for b in bodies.separate if any(n in corner for n in b)]  # no corner plate floats


def test_a_truss_end_plate_through_the_wall_is_a_rectangle_of_its_given_size() -> None:
    """ADR-0036: with end_plate_width_mm the truss plate passes through the wall from its outer face at the top
    (synthetic sizes); it belongs to the wall panel it is welded into and joins the truss to the hopper."""
    content = esp_content()
    data = tomllib.loads((EXAMPLES / "hopper_synthetic.toml").read_text(encoding="utf-8"))
    ekm = content.compose(data)
    trusses = ekm.values()["bracing_trusses"]
    assert isinstance(trusses, list)
    through = {**trusses[0], "end_plate_width_mm": 350, "end_plate_height_mm": 550, "end_plate_above_top_mm": 5}
    data["parameters"]["bracing_trusses"] = {"value": [through], "status": "specified", "source": "synthetic test"}
    _, plan = plan_for(content.compose(data), content)
    ends = [p for p in plan.parts if p.name.startswith("Truss-") and "-end-" in p.name]
    assert len(ends) == 4
    top = max(q[2] for p in plan.parts if isinstance(p, Plate) and p.role == "panel" for q in p.outline)
    for p in ends:
        assert isinstance(p, Plate) and p.bom_size_mm == (350, 550, p.thickness_mm)
        assert volume(p) == pytest.approx(350 * 550 * p.thickness_mm, rel=1e-9)
        assert max(q[2] for q in p.outline) == pytest.approx(ekm.values()["height_mm"] + 5)  # type: ignore[operator]
        assert max(q[2] for q in p.outline) > top and p.zone.endswith("-T3")
    _, bodies = connectivity_checks(plan, JointGap(1.0, "test", False), None, CheckStatus.FAIL, "the hopper")
    assert not [b for b in bodies.separate if any(p.name in b for p in ends)]
