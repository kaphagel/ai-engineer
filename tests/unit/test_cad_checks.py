"""General checks (ADR-0007 step 3): a model that matches its plan passes; a wrong model, an unapproved rule or an
assumed input is never reported as a plain pass."""

import copy
from pathlib import Path
from typing import Any

import pytest

from iaiep.cad import plan_geometry as pg
from iaiep.cad.build import build
from iaiep.cad.checks import model_checks, rule_checks
from iaiep.cad.cli import build_plan
from iaiep.cad.members import distribute
from iaiep.cad.plan import Plan, Plate
from iaiep.checks import CheckStatus
from iaiep.edm.library import find_items
from iaiep.edm.model import Edm, Parameter, Status, derive
from iaiep.rules.model import find_packages

ESP = Path(__file__).parents[2] / "domains" / "esp"
CASING = ESP / "examples" / "casing_wall_synthetic.toml"
RULES = ESP / "src" / "iaiep_esp" / "data" / "rules"
LIBRARY = ESP / "src" / "iaiep_esp" / "data" / "library"


@pytest.fixture(scope="module")
def casing() -> tuple[Edm, Any, Plan]:
    packages = find_packages(RULES)
    edm, evaluation = derive(Edm.load(CASING), packages)
    built = build(edm, find_items(LIBRARY))
    return edm, evaluation, build_plan(edm, built)


def measured_as_planned(plan: Plan) -> tuple[dict[str, Any], list[list[Any]]]:
    """Measurements as the worker reports them for a model that is exactly the plan."""
    panels, signature = {}, []
    for p in plan.parts:
        signature.append([p.name, pg.volume(p, plan.cuts), 0.0, list(pg.box(p))])
        if isinstance(p, Plate) and p.flat_pattern:
            contour = pg.flat_contour(p.outline, p.extrude)
            size, area = list(pg.flat_size(contour)), pg.polygon_area(contour) / 1e6
            panels[p.name] = {"flat_size_mm": size, "flat_area_m2": area}
    openings: dict[str, list[dict[str, Any]]] = {}
    plates = {p.name: p for p in plan.parts if isinstance(p, Plate)}
    for c in plan.cuts:
        if c.outline is not None:  # doors: cut square to the plate, so the outline is the opening
            size = list(pg.flat_size(pg.flat_contour(c.outline, plates[c.target].extrude)))
            openings.setdefault(c.target, []).append({"size_mm": size})
    names = {p.name for p in plan.parts if not (isinstance(p, Plate) and p.flat_pattern)}
    m = {
        "solids_valid": True,
        "interferences": [],
        "inside_hopper": [],
        "panels": panels,
        "profiles": {name: {} for name in names},
        "fittings": {},
        "bought_in": {},
        "openings": openings,
    }
    return m, signature


def failed(results: list[Any]) -> list[str]:
    return [r.id for r in results if r.status is CheckStatus.FAIL]


def test_a_model_that_matches_its_plan_passes(casing: tuple[Edm, Any, Plan]) -> None:
    _, _, plan = casing
    m, signature = measured_as_planned(plan)
    assert failed(model_checks(plan, m, signature)) == []


def test_a_moved_stiffener_a_wrong_plate_or_a_missing_part_fails(casing: tuple[Edm, Any, Plan]) -> None:
    _, _, plan = casing
    m, signature = measured_as_planned(plan)
    moved = copy.deepcopy(signature)
    row = next(r for r in moved if r[0].startswith("Stiff-"))
    row[3][0] += 2.0
    assert failed(model_checks(plan, m, moved)) == ["model.stiffener"]

    wrong = copy.deepcopy(m)
    first = next(iter(wrong["panels"]))
    wrong["panels"][first]["flat_size_mm"][1] += 1.0
    assert failed(model_checks(plan, wrong, signature)) == ["model.plates"]

    missing = copy.deepcopy(m)
    missing["profiles"].pop(next(iter(missing["profiles"])))
    assert "model.part_set" in failed(model_checks(plan, missing, signature))


def test_unapproved_rules_and_assumed_inputs_are_never_a_plain_pass(casing: tuple[Edm, Any, Plan]) -> None:
    edm, evaluation, _ = casing
    results = {r.id: r for r in rule_checks(edm, evaluation, find_packages(RULES))}
    assert results["rule.door-sill-height@0.1.0"].status is CheckStatus.PASS_UNAPPROVED
    assert results["design.assumed_values"].status is CheckStatus.PASS_UNAPPROVED  # the stiffener layouts

    low = edm.model_copy(
        update={
            "parameters": {
                **edm.parameters,
                "door_sill_above_row_mm": Parameter(value=100, unit="mm", status=Status.SELECTED, rationale="test"),
            }
        }
    )
    packages = find_packages(RULES)
    low, low_evaluation = derive(low, packages)
    assert "rule.door-sill-height@0.1.0" in failed(rule_checks(low, low_evaluation, packages))


def test_a_constraint_is_checked_again_on_the_measured_value(casing: tuple[Edm, Any, Plan]) -> None:
    edm, evaluation, _ = casing
    results = rule_checks(edm, evaluation, find_packages(RULES), measured={"door_sill_above_row_mm": 250.0})
    assert "rule.door-sill-height@0.1.0.measured" in failed(results)


def test_distribute_puts_members_on_the_fixed_lines_and_even_bays_between() -> None:
    positions = distribute(4000, [-1500, 1500], 1000)
    assert [x for x, on_line in positions if on_line] == [-1500, 1500]
    xs = [x for x, _ in positions]
    assert xs == pytest.approx([-3166.667, -2333.333, -1500, -500, 500, 1500, 2333.333, 3166.667], abs=1e-3)
