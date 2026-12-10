"""Connectivity of the built model (ADR-0033): hull distances are lower bounds of the real gaps, so a gap from the
plan is certain; a join needs the CAD model."""

import math
import uuid

import pytest

from iaiep.cad import sheet
from iaiep.cad.connectivity import JointGap, PlanGeometry, connectivity_checks, hull_distance, hull_points
from iaiep.cad.plan import BentPlate, DrawingDefinition, Plan, Plate, Section, Tube
from iaiep.checks import CheckStatus

JOINT = JointGap(1.0, "joint_gap_max_mm = 1 mm (test)", approved=False)


def cube(x: float, y: float = 0.0, z: float = 0.0, size: float = 10.0) -> list[tuple[float, float, float]]:
    return [(x + i * size, y + j * size, z + k * size) for i in (0, 1) for j in (0, 1) for k in (0, 1)]


def test_the_hull_distance_is_the_distance_between_convex_hulls() -> None:
    assert hull_distance(cube(0), cube(15)) == pytest.approx(5)
    assert hull_distance(cube(0), cube(13, 14)) == pytest.approx(5)  # corner to corner: 3, 4
    assert hull_distance(cube(0), cube(5, 5, 5)) == 0  # overlapping
    assert hull_distance(cube(0), [(5.0, 5.0, 5.0)]) == 0  # a point inside
    assert hull_distance(cube(0), cube(10)) == 0  # touching faces


def test_a_tube_lies_inside_its_hull() -> None:
    tube = Tube(
        name="T",
        role="tube",
        zone="z",
        section=Section(name="CHS", designation="CHS 114", material="S235", mass_per_m_kg=10),
        mark_prefix="R",
        description="Tube",
        origin=(10, 20, 30),
        direction=(0.6, 0.8, 0),
        length_mm=500,
        outer_diameter_mm=114.3,
        wall_thickness_mm=6,
    )
    hull = hull_points(tube)
    d, r = (0.6, 0.8, 0.0), tube.outer_diameter_mm / 2
    u, v = (0.0, 0.0, 1.0), (0.8, -0.6, 0.0)
    for end in (0.0, 500.0):
        for k in range(97):
            a = 2 * math.pi * k / 97
            p = tuple(tube.origin[i] + d[i] * end + r * (u[i] * math.cos(a) + v[i] * math.sin(a)) for i in range(3))
            assert hull_distance(hull, [p]) <= 1e-6  # type: ignore[list-item]


def test_a_bent_plate_lies_inside_its_hull() -> None:
    plate = BentPlate(
        name="B",
        role="bracket",
        zone="z",
        origin=(0, 0, 0),
        x_axis=(1, 0, 0),
        y_axis=(0, 1, 0),
        direction=(0, 0, 1),
        length_mm=200,
        legs_mm=[100, 60, 80],
        bends_deg=[90, -135],
        thickness_mm=8,
        inner_radius_mm=12,
        k_factor=0.33,
        material="S235",
        density_kg_m3=7850,
        description="Bent bracket",
    )
    hull = hull_points(plate)
    for x, y in sheet.outline(plate.legs_mm, plate.bends_deg, plate.inner_radius_mm, plate.thickness_mm):
        for z in (0.0, 200.0):
            assert hull_distance(hull, [(x, y, z)]) <= 1e-6


def plates(*xs: float) -> Plan:
    parts = [
        Plate(
            name=f"P{i}",
            role="plate",
            zone="z",
            outline=[(x, 0, 0), (x + 100, 0, 0), (x + 100, 100, 0), (x, 100, 0)],
            extrude=(0, 0, 10),
            thickness_mm=10,
            material="S235",
            density_kg_m3=7850,
            flat_pattern=True,
            description="Plate",
            uuid=uuid.uuid4(),
        )
        for i, x in enumerate(xs)
    ]
    drawing = DrawingDefinition(title_block={}, status="DRAFT", views=[], dimensions=[], notes=[])
    return Plan(generator={"id": "t", "version": "0"}, name="t", parts=parts, drawing=drawing)


def test_a_part_certainly_apart_is_a_separate_body_with_its_gap() -> None:
    plan = plates(0, 100, 230)  # P0 and P1 touch, P2 is 30 mm from P1
    checks, bodies = connectivity_checks(plan, JOINT, None, CheckStatus.FAIL, "the system")
    assert bodies.bodies == [["P0", "P1"], ["P2"]] and bodies.gaps_mm[1] == pytest.approx(30)
    (check,) = checks
    assert check.id == "model.connected.P2" and check.status is CheckStatus.FAIL
    assert "at least 30.0 mm" in check.detail and check.criterion_approved is False
    alone, _ = connectivity_checks(plan, JOINT, None, CheckStatus.INCONCLUSIVE, "this design")
    assert [c.status for c in alone] == [CheckStatus.INCONCLUSIVE]  # may be joined through another subsystem


def test_one_body_passes_only_with_the_cad_model() -> None:
    plan = plates(0, 100.5)  # 0.5 mm apart: within the joint tolerance
    (from_plan,), _ = connectivity_checks(plan, JOINT, None, CheckStatus.FAIL, "the system")
    assert from_plan.id == "model.connected" and from_plan.status is CheckStatus.NOT_RUN
    (exact,), _ = connectivity_checks(plan, JOINT, {"touching": [["P0", "P1", 0.5]]}, CheckStatus.FAIL, "the system")
    assert exact.status is CheckStatus.PASS and exact.unapproved  # the tolerance is assumed
    (apart,), bodies = connectivity_checks(plan, JOINT, {"touching": []}, CheckStatus.FAIL, "the system")
    assert apart.status is CheckStatus.FAIL and bodies.exact  # the worker found them apart


def test_the_worker_measures_only_the_pairs_the_plan_cannot_rule_out() -> None:
    assert PlanGeometry.of(plates(0, 100, 230, 330), 1.0).candidates == [("P0", "P1"), ("P2", "P3")]
