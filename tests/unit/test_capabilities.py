"""General geometric capabilities (ADR-0007): shell from sections and component placement."""

import math
from typing import Any

import pytest

from iaiep.cad import folded, sheet
from iaiep.cad.members import _interrupt
from iaiep.cad.placement import face_frame, place_nozzle, place_wall_opening
from iaiep.cad.plan import BentPlate, Hole, Plate, Profile, Section
from iaiep.cad.plan_geometry import box, volume
from iaiep.cad.shell import Wall, rectangles, shell_from_sections
from iaiep.ekm.library import NozzleItem, WallOpeningItem

WALLS = [Wall(0, "S", "side"), Wall(1, "E", "end"), Wall(2, "N", "side"), Wall(3, "W", "end")]


def test_an_offset_outlet_needs_only_different_sections() -> None:
    """A pyramid whose outlet is off-centre: no new code, only other section data."""
    outlines = rectangles([400, 3000], [400, 2000], centres_x=[600, 0], centres_y=[-300, 0])
    shell = shell_from_sections([0, 2000], outlines, [1000], WALLS, thickness=6, joint_gap=20)
    assert [p.name for p in shell.panels] == ["S-T1", "E-T1", "N-T1", "W-T1", "S-T2", "E-T2", "N-T2", "W-T2"]
    for p in shell.panels:
        centroid = [sum(c[i] for c in p.points) / len(p.points) for i in range(3)]
        assert p.normal[0] * centroid[0] + p.normal[1] * centroid[1] > 0  # outwards
        assert all(abs(_dot(p.normal, _sub(q, p.points[0]))) < 1e-6 for q in p.points)  # planar
    # The upper tier starts joint_gap above the joint, measured along each wall.
    for p in shell.panels[4:]:
        rise = math.sqrt(1 - p.normal[2] ** 2)
        assert min(q[2] for q in p.points) == pytest.approx(1000 + 20 * rise)


def test_a_wall_that_bends_inside_a_tier_gives_two_mitred_plates() -> None:
    outlines = rectangles([2000, 2000, 4000], [1000, 1600, 2500])  # side walls one plane
    shell = shell_from_sections([0, 800, 2000], outlines, [1200], WALLS, thickness=5)
    names = [p.name for p in shell.panels]
    assert names[:4] == ["S-T1", "E-T1-lower", "N-T1", "W-T1-lower"]
    assert "E-T1-upper" in names and "S-T1-lower" not in names  # the side walls are one plane
    assert set(shell.mitres) == {"E-T1-lower", "E-T1-upper", "W-T1-lower", "W-T1-upper"}


def test_a_ruled_face_that_is_not_planar_is_refused() -> None:
    twisted = [
        [(-1000, -500), (1000, -500), (1000, 500), (-1000, 500)],
        [(-900, -600), (1100, -400), (900, 600), (-1100, 400)],
    ]
    with pytest.raises(ValueError, match="not planar"):
        shell_from_sections([0, 1000], twisted, [], WALLS, thickness=5)


DOOR = WallOpeningItem.model_validate(
    {
        "schema_version": 2,
        "uuid": "00000000-0000-4000-8000-000000000001",
        "id": "test.door",
        "revision": "A",
        "kind": "standard_product",
        "description": "Door",
        "designation": "D-1",
        "mass_kg": 100,
        "data_classification": "public",
        "source": "test",
        "approved": False,
        "mounting": "wall_opening",
        "opening": {"width_mm": 600, "height_mm": 800},
        "envelope": {"width_mm": 800, "height_mm": 1000, "depth_mm": 100},
        "clearance": {"width_mm": 800, "height_mm": 1000, "depth_mm": 500},
    }
)
WALL = Plate(
    name="Wall",
    role="panel",
    zone="Wall",
    outline=[(0, 0, 0), (3000, 0, 0), (3000, 0, 2000), (0, 0, 2000)],
    extrude=(0, -5, 0),
    thickness_mm=5,
    material="S235JR",
    density_kg_m3=7850,
    flat_pattern=True,
    description="Wall",
)


def test_a_door_is_an_opening_an_envelope_outside_and_a_clearance_zone() -> None:
    frame = face_frame(WALL)
    assert frame.point(0, 0) == pytest.approx((0, 0, 0)) and frame.point(3000, 2000) == pytest.approx((3000, 0, 2000))
    placed = place_wall_opening("door", DOOR, WALL, u=1000, v=900)
    (cut,) = placed.cuts
    (door,) = placed.bought_in
    assert cut.target == "Wall" and cut.outline is not None and cut.extrude is not None
    xs = sorted({p[0] for p in cut.outline})
    zs = sorted({p[2] for p in cut.outline})
    assert (xs, zs) == ([700, 1300], [500, 1300])
    assert cut.extrude == pytest.approx((0, -7, 0))  # through the plate with a margin on both sides
    assert {p[1] for p in door.outline} == {-5}  # envelope starts on the outer face
    assert door.mass_kg == 100 and door.designation == "D-1"
    (region,) = placed.regions
    assert [s[0][1] for s in region.sections] == [-105, -605]


def test_a_roof_door_hangs_through_its_opening_into_the_vessel() -> None:
    hanging = DOOR.model_copy(update={"envelope": DOOR.envelope.model_copy(update={"inner_depth_mm": 120})})
    placed = place_wall_opening("door", hanging, WALL, u=1000, v=900)
    assert {p[1] for p in placed.bought_in[0].outline} == {-5}  # the envelope stays outside
    inside = {r.id: r for r in placed.regions}["door-inside"]  # the hanging part: a keep-out zone through the opening
    assert [sorted({p[1] for p in s}) for s in inside.sections] == [[120], [0]]
    assert sorted({p[0] for p in inside.sections[0]}) == [700, 1300]


def test_a_door_that_does_not_fit_on_its_plate_is_refused() -> None:
    with pytest.raises(ValueError, match="outside the plate"):
        place_wall_opening("door", DOOR, WALL, u=200, v=900)


def _sub(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def _dot(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


NOZZLE = NozzleItem.model_validate(
    {
        "schema_version": 2,
        "uuid": "00000000-0000-4000-8000-000000000002",
        "id": "test.level-stud",
        "revision": "A",
        "description": "Level indicator",
        "designation": "LS-1",
        "data_classification": "public",
        "source": "test",
        "approved": False,
        "mounting": "nozzle",
        "density_kg_m3": 7850,
        "hole_clearance_mm": 2,
        "pipe": {
            "designation": "CHS 88.9x3.2",
            "material": "S235",
            "outer_diameter_mm": 88.9,
            "wall_thickness_mm": 3.2,
            "length_mm": 300,
            "mass_per_m_kg": 6.76,
        },
        "flange": {"diameter_mm": 200, "thickness_mm": 20, "material": "S235"},
        "instrument": {
            "description": "Level probe",
            "designation": "P-1",
            "mass_kg": 5,
            "diameter_mm": 120,
            "length_mm": 250,
            "withdrawal_mm": 600,
            "connection": "synthetic connection",
            "housing_diameter_mm": 120,
            "housing_length_mm": 250,
            "rod_length_mm": 300,
            "rod_diameter_mm": 20,
            "rod_material": "S235",
        },
        "shield": {
            "ridge_above_axis_mm": 150,
            "leg_width_mm": 150,
            "length_mm": 500,
            "thickness_mm": 4,
            "opening_angle_deg": 90,
            "material": "S235",
        },
    }
)


def test_a_nozzle_on_an_inclined_axis_has_its_hole_pipe_flange_instrument_and_shield() -> None:
    placed = place_nozzle("stud", NOZZLE, WALL, u=1500, v=1000, tilt_deg=20)
    (hole,) = placed.cuts
    pipe = next(p for p in placed.tubes if p.role == "nozzle pipe")
    (probe,) = placed.bought_in
    assert hole.outline is not None and hole.extrude is not None
    # The axis points into the vessel (+y, away from the outer face at y = -5) and 20° downwards.
    inward = (-pipe.direction[0], -pipe.direction[1], -pipe.direction[2])
    assert inward == pytest.approx((0, math.cos(math.radians(20)), -math.sin(math.radians(20))))
    assert pipe.origin[1] == pytest.approx(0)  # starts on the inner face
    flange, *shield = placed.plates
    assert flange.role == "flange" and len(shield) == 2
    assert all(max(p[1] for p in leg.outline) >= -1e-9 for leg in shield)  # inside the vessel (y >= 0)
    assert all(min(p[1] + leg.extrude[1] for p in leg.outline) >= -1e-6 for leg in shield)
    assert probe.mass_kg == 5 and [r.id for r in placed.regions] == ["stud-withdrawal"]
    rod = next(p for p in placed.tubes if p.role == "instrument rod")
    assert rod.outer_diameter_mm == 20
    assert list(rod.direction) == pytest.approx(inward)
    # The rod hangs from the instrument on the flange (ADR-0033) and reaches 300 mm into the vessel (y = 0: inner face).
    assert sum((rod.origin[i] - probe.outline[0][i]) * inward[i] for i in range(3)) == pytest.approx(0)
    assert rod.origin[1] + rod.length_mm * rod.direction[1] == pytest.approx(300 * inward[1])
    assert volume(rod) == pytest.approx(math.pi * 10**2 * rod.length_mm)
    assert volume(WALL, placed.cuts) < volume(WALL)


def test_members_are_interrupted_where_they_cross_a_component() -> None:
    zone = [[(-100.0, 400.0), (100.0, 400.0), (100.0, 900.0), (-100.0, 900.0)]]
    assert _interrupt((0, 1500), (-30, 20), zone, 25, 50) == [(0, 375), (925, 1500)]
    assert _interrupt((0, 1500), (200, 250), zone, 25, 50) == [(0, 1500)]  # beside it
    assert (
        _interrupt((0, 1500), (-30, 20), [[(-100.0, 10.0), (100.0, 10.0), (100.0, 1480.0), (-100.0, 1480.0)]], 25, 50)
        == []
    )


def _bent(legs: list[float], bends: list[float], holes: list[dict[str, Any]] | None = None) -> BentPlate:
    return BentPlate(
        name="channel",
        role="screen plate",
        zone="channel",
        origin=(0, 0, 0),
        x_axis=(1, 0, 0),
        y_axis=(0, 1, 0),
        direction=(0, 0, 1),
        length_mm=1000,
        legs_mm=legs,
        bends_deg=bends,
        thickness_mm=2,
        inner_radius_mm=2,
        k_factor=0.5,
        holes=[Hole.model_validate(h) for h in holes or []],
        material="S235",
        density_kg_m3=7850,
        description="Channel",
    )


def test_a_channel_bent_towards_its_thickness_has_its_developed_width_area_and_extents() -> None:
    legs, bends = [100.0, 360.0, 100.0], [90.0, 90.0]
    # Two 90° bends: each adds (pi/2) x (R + K T) to the width and (pi/2) x ((R+T)² - R²) / 2 to the section.
    assert sheet.developed_width(legs, bends, 2, 2, 0.5) == pytest.approx(560 + math.pi * 3)
    assert sheet.section_area(legs, bends, 2, 2) == pytest.approx(1120 + math.pi * 6)
    xs, ys = zip(*sheet.outline(legs, bends, 2, 2), strict=True)
    # Face A is the outer face of a bend towards the thickness: radius R + T.
    assert (min(xs), max(xs), min(ys), max(ys)) == pytest.approx((0, 104, 0, 368), abs=1e-6)
    channel = _bent(legs, bends, [{"diameter_mm": 85, "u_mm": 500, "v_mm": 100 + math.pi * 1.5 + 180}])
    assert box(channel) == pytest.approx((0, 0, 0, 104, 368, 1000), abs=1e-3)
    hole = math.pi * 42.5**2 * 2
    assert volume(channel) == pytest.approx((1120 + math.pi * 6) * 1000 - hole)


def test_a_hook_bent_back_by_180_degrees_and_a_bend_away_from_the_thickness() -> None:
    xs, ys = zip(*sheet.outline([50.0, 10.0], [180.0], 5.5, 5), strict=True)
    assert (max(xs), max(ys)) == pytest.approx((60.5, 21), abs=1e-3)  # outer radius 10.5 around (50, 10.5)
    xs, ys = zip(*sheet.outline([100.0, 100.0], [-90.0], 2, 2), strict=True)
    # Face A is the inner face of a bend away from the thickness: radius R.
    assert (min(xs), max(xs), min(ys), max(ys)) == pytest.approx((0, 104, -102, 2), abs=1e-3)


def test_a_hole_must_lie_inside_one_straight_leg() -> None:
    with pytest.raises(ValueError, match=r"hole at \(500, 100\) mm is not inside one straight leg"):
        _bent([100.0, 360.0, 100.0], [90.0, 90.0], [{"diameter_mm": 20, "u_mm": 500, "v_mm": 100}])
    with pytest.raises(ValueError, match="3 legs need 2 bends"):
        _bent([100.0, 360.0, 100.0], [90.0])


def test_a_slot_is_a_rounded_rectangle_that_must_lie_in_one_leg() -> None:
    bar = _bent([80.0], [], [{"size_mm": (55, 28), "corner_radius_mm": 1, "u_mm": 100, "v_mm": 40}])
    slot = 55 * 28 - (4 - math.pi) * 1
    assert volume(bar) == pytest.approx(80 * 2 * 1000 - slot * 2)
    with pytest.raises(ValueError, match="not inside one straight leg"):
        _bent([80.0], [], [{"size_mm": (55, 28), "u_mm": 100, "v_mm": 70}])  # reaches past the bar's edge
    with pytest.raises(ValueError, match="either diameter_mm or size_mm"):
        Hole.model_validate({"u_mm": 0, "v_mm": 0})


def _built(elements: list[dict[str, Any]], sections: dict[str, Any] | None = None) -> Any:
    from iaiep.cad.build import build
    from iaiep.ekm.model import EkmRecord

    record = {
        "schema_version": 2,
        "uuid": "00000000-0000-4000-8000-0000000000aa",
        "id": "parts",
        "domain": "test",
        "data_classification": "public",
        "parameters": {},
        "sections": sections or {},
        "elements": [{"assembly": "A", **e} for e in elements],
    }
    return build(EkmRecord.model_validate(record))


ANGLE = {
    "kind": "angle",
    "designation": "L60x60x6",
    "standard": "test",
    "material": "S235",
    "depth_mm": 60,
    "width_mm": 60,
    "web_thickness_mm": 6,
    "flange_thickness_mm": 6,
    "mass_per_m_kg": 5.42,
    "source": "test",
}
BAR = {"kind": "round_bar", "designation": "RD10", "standard": "test", "material": "S235", "depth_mm": 10,
       "width_mm": 10, "mass_per_m_kg": 0.617, "source": "test"}  # fmt: skip


def test_a_flat_plate_is_cut_from_its_outline_with_the_thickness_towards_x_cross_y() -> None:
    trapezoid = [[-60, 0], [60, 0], [150, 400], [-150, 400]]
    args = {"name": "Flap", "description": "Flap", "material": "S235", "density_kg_m3": 7850, "thickness_mm": 1.5,
            "origin": [0, 0, -60], "x_axis": [1, 0, 0], "y_axis": [0, 0, -1], "outline_mm": trapezoid}  # fmt: skip
    (flap,) = _built([{"id": "flap", "capability": "flat_plate", "args": args}]).plates
    assert flap.flat_pattern and flap.extrude == pytest.approx((0, 1.5, 0))
    assert box(flap) == pytest.approx((-150, 0, -460, 150, 1.5, -60))
    assert volume(flap) == pytest.approx((120 + 300) / 2 * 400 * 1.5)
    with pytest.raises(ValueError, match="enclosing an area"):
        _built([{"id": "flap", "capability": "flat_plate", "args": {**args, "outline_mm": [[0, 0], [1, 0], [2, 0]]}}])


def test_a_member_is_a_catalogue_section_and_its_notches_are_cut_and_counted_in_its_volume() -> None:
    notch = {"width_mm": 15, "outline_mm": [[-10, 6], [10, 6], [10, 70], [-10, 70]],
             "u_mm": {"start": 50, "pitch": 400, "count": 3}}  # fmt: skip
    guide = {"name": "Guide", "section": "L60", "mark_prefix": "G", "description": "Guide", "length_mm": 1000,
             "origin": [0, 40, 0], "x_axis": [0, 1, 0], "y_axis": [0, 0, 1], "notches": [notch]}  # fmt: skip
    bar = {"name": "Bar", "section": "RD10", "mark_prefix": "B", "description": "Bar", "length_mm": 250,
           "origin": [0, 0, 0], "x_axis": [0, 1, 0], "y_axis": [0, 0, 1]}  # fmt: skip
    built = _built(
        [{"id": "guide", "capability": "member", "args": guide}, {"id": "bar", "capability": "member", "args": bar}],
        {"L60": ANGLE, "RD10": BAR},
    )
    angle, rod = built.profiles
    assert angle.direction == pytest.approx((1, 0, 0)) and box(angle) == pytest.approx((0, 37, 0, 1000, 97, 60))
    assert [c.target for c in built.cuts] == ["Guide"] * 3
    # Each notch takes the upright leg above the lying one: 54 x 6 mm over 15 mm.
    assert volume(angle, built.cuts) == pytest.approx((60 * 6 + 54 * 6) * 1000 - 3 * 54 * 6 * 15)
    assert rod.solid and rod.outer_diameter_mm == 10 and volume(rod) == pytest.approx(math.pi * 25 * 250)
    beyond = {**notch, "u_mm": 995}
    with pytest.raises(ValueError, match="notch at 995 mm is not within the length"):
        _built([{"id": "guide", "capability": "member", "args": {**guide, "notches": [beyond]}}], {"L60": ANGLE})
    concave = {**notch, "outline_mm": [[0, 0], [10, 0], [5, 2], [10, 10], [0, 10]]}
    with pytest.raises(ValueError, match="convex polygon"):
        _built([{"id": "guide", "capability": "member", "args": {**guide, "notches": [concave]}}], {"L60": ANGLE})


def test_a_profile_may_not_take_a_mark_prefix_the_worker_uses_for_its_own_items() -> None:
    section = Section(name="FB80x8", designation="FL 80x8", material="S235", mass_per_m_kg=5.0)
    common: dict[str, Any] = {
        "name": "Frame",
        "role": "flange frame",
        "zone": "Box",
        "section": section,
        "description": "Frame",
        "outline": [(0, 0), (8, 0), (8, 80)],
        "origin": (0, 0, 0),
        "x_axis": (1, 0, 0),
        "y_axis": (0, 1, 0),
        "direction": (0, 0, 1),
        "length_mm": 100,
    }
    assert Profile(**common, mark_prefix="E").mark_prefix == "E"
    with pytest.raises(ValueError, match="reserved"):
        Profile(**common, mark_prefix="F")


def test_a_round_to_rectangle_transition_unfolds_into_its_flat_pattern_with_its_fold_lines() -> None:
    """ADR-0023: two halves split at the middle of the sides facing ±y; each unfolds exactly (its outline encloses the
    area of its facets); the volume is the thickened facets and one mitred wedge per fold."""
    halves = folded.round_to_rectangle((0, 0, 0), 1450, 2200, (0, 0, 750), 1300, 6, seams="y")
    assert [len(h) for h in halves] == [15, 15]  # two fans of 6, one whole side, two half sides
    plate = folded.folded(halves[0], (0, 0, 0), (0, 0, 1))
    area = sum(math.hypot(*_cross3(_sub(f[1], f[0]), _sub(f[2], f[0]))) / 2 for f in plate.facets)
    assert sheet_area(plate.outline) == pytest.approx(area)
    assert len(plate.fold_lines) == 14 and min(u for u, _ in plate.outline) == pytest.approx(0, abs=1e-9)
    wedges = folded.fold_wedges(plate.facets, plate.outward, 5)
    assert len(wedges) == 14 and all(0 < angle < math.pi / 2 for _, _, angle in wedges)
    assert folded.folded_volume(plate.facets, plate.outward, 5) > area * 5
    with pytest.raises(ValueError, match="fold away from its thickness"):
        folded.fold_wedges(plate.facets, [_neg3(n) for n in plate.outward], 5)


def sheet_area(points: list[tuple[float, float]]) -> float:
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, [*points[1:], points[0]], strict=True))) / 2


def _cross3(a: tuple[float, ...], b: tuple[float, ...]) -> tuple[float, float, float]:
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def _neg3(a: tuple[float, float, float]) -> tuple[float, float, float]:
    return -a[0], -a[1], -a[2]
