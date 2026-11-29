"""General checks (ADR-0007 step 3, ADR-0008): a model that matches its plan passes; a wrong model, an unapproved rule,
an assumed input or a draft designation policy is never reported as a plain pass; parts carry persistent identities."""

import copy
import uuid
from pathlib import Path
from typing import Any

import pytest

from iaiep.cad import plan_geometry as pg
from iaiep.cad.build import build
from iaiep.cad.checks import assembly_checks, bom_checks, designation_check, model_checks, rule_checks
from iaiep.cad.cli import build_plan
from iaiep.cad.members import distribute
from iaiep.cad.plan import Plan, Plate
from iaiep.checks import CheckStatus
from iaiep.designation import find_policies
from iaiep.ekm.library import find_items
from iaiep.ekm.model import EkmRecord, Parameter, Status, derive, part_uuid
from iaiep.rules.model import find_packages

ESP = Path(__file__).parents[2] / "domains" / "esp"
CASING = ESP / "examples" / "casing_wall_synthetic.toml"
RULES = ESP / "src" / "iaiep_esp" / "data" / "rules"
LIBRARY = ESP / "src" / "iaiep_esp" / "data" / "library"
POLICIES = ESP / "src" / "iaiep_esp" / "data" / "designation-policies"


@pytest.fixture(scope="module")
def casing() -> tuple[EkmRecord, Any, Plan]:
    packages = find_packages(RULES)
    ekm, evaluation = derive(EkmRecord.load(CASING), packages)
    built = build(ekm, find_items(LIBRARY))
    return ekm, evaluation, build_plan(ekm, built)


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


def test_a_model_that_matches_its_plan_passes(casing: tuple[EkmRecord, Any, Plan]) -> None:
    _, _, plan = casing
    m, signature = measured_as_planned(plan)
    assert failed(model_checks(plan, m, signature)) == []


def test_a_moved_stiffener_a_wrong_plate_or_a_missing_part_fails(casing: tuple[EkmRecord, Any, Plan]) -> None:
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


def test_unapproved_rules_and_assumed_inputs_are_never_a_plain_pass(casing: tuple[EkmRecord, Any, Plan]) -> None:
    ekm, evaluation, _ = casing
    results = {r.id: r for r in rule_checks(ekm, evaluation, find_packages(RULES))}
    assert results["rule.door-sill-height@0.1.0"].status is CheckStatus.PASS_UNAPPROVED
    assert results["design.assumed_values"].status is CheckStatus.PASS_UNAPPROVED  # the stiffener layouts

    low = ekm.model_copy(
        update={
            "parameters": {
                **ekm.parameters,
                "door_sill_above_row_mm": Parameter(value=100, unit="mm", status=Status.SELECTED, rationale="test"),
            }
        }
    )
    packages = find_packages(RULES)
    low, low_evaluation = derive(low, packages)
    assert "rule.door-sill-height@0.1.0" in failed(rule_checks(low, low_evaluation, packages))


def test_a_constraint_is_checked_again_on_the_measured_value(casing: tuple[EkmRecord, Any, Plan]) -> None:
    ekm, evaluation, _ = casing
    results = rule_checks(ekm, evaluation, find_packages(RULES), measured={"door_sill_above_row_mm": 250.0})
    assert "rule.door-sill-height@0.1.0.measured" in failed(results)


def test_distribute_puts_members_on_the_fixed_lines_and_even_bays_between() -> None:
    positions = distribute(4000, [-1500, 1500], 1000)
    assert [x for x, on_line in positions if on_line] == [-1500, 1500]
    xs = [x for x, _ in positions]
    assert xs == pytest.approx([-3166.667, -2333.333, -1500, -500, 500, 1500, 2333.333, 3166.667], abs=1e-3)


def test_parts_carry_the_identity_and_designation_of_their_owner(casing: tuple[EkmRecord, Any, Plan]) -> None:
    ekm, _, plan = casing
    door = next(c for c in ekm.components if c.id == "door_side")
    owner = uuid.uuid5(ekm.uuid, "component:door_side")
    parts = {p.name: p for p in plan.parts}
    assert parts["door_side"].uuid == part_uuid(owner, "")
    assert parts["door_side"].reference_designation == "-CS1-DR1"
    assert parts["CasingSideRight-R1"].reference_designation == "-CS1-WL1"
    assert build_plan(ekm, build(ekm, find_items(LIBRARY))).parts == plan.parts  # repeatable (F-6)

    renamed = door.model_copy(update={"id": "door_inlet", "uuid": owner})
    others = [c for c in ekm.components if c.id != "door_side"]
    again = build(ekm.model_copy(update={"components": [renamed, *others]}), find_items(LIBRARY))
    assert {p.uuid for p in again.parts if p.name == "door_inlet"} == {parts["door_side"].uuid}


def test_every_part_uuid_must_be_listed_in_the_bom(casing: tuple[EkmRecord, Any, Plan]) -> None:
    _, _, plan = casing
    uuids = [str(p.uuid) for p in plan.parts]
    bom: list[dict[str, Any]] = [{"kind": "x", "quantity": 0, "total_mass_kg": 0, "part_uuids": uuids}]
    assert "bom.identities" not in failed(bom_checks(plan, bom))
    bom[0]["part_uuids"] = uuids[1:]
    assert "bom.identities" in failed(bom_checks(plan, bom))


def test_designations_are_checked_against_the_draft_policy(casing: tuple[EkmRecord, Any, Plan]) -> None:
    ekm, _, _ = casing
    policies = find_policies(POLICIES)
    assert designation_check(ekm, policies).status is CheckStatus.PASS_UNAPPROVED
    unknown = ekm.model_copy(update={"designations": {"product": "-ZZ1"}})
    assert designation_check(unknown, policies).status is CheckStatus.FAIL
    assert designation_check(ekm, {}).status is CheckStatus.FAIL
    with pytest.raises(ValueError, match="letter code and number"):
        EkmRecord.model_validate({**ekm.model_dump(), "designations": {"product": "-CS"}})


def test_the_overview_parts_list_must_group_exactly_the_planned_sub_assemblies(
    casing: tuple[EkmRecord, Any, Plan],
) -> None:
    _, _, plan = casing
    bom = [
        {"mark": p.name, "parts": [p.name], "unit_mass_kg": 2.0, "total_mass_kg": 2.0, "quantity": 1}
        for p in plan.parts
    ]
    walls = [p.name for p in plan.parts if p.assembly == "Casing-walls"]
    loose = [p.name for p in plan.parts if p.assembly is None]
    assert [a.id for a in plan.assemblies] == ["Casing-walls"] and loose == ["door_side", "door_end"]
    listed: dict[str, Any] = {
        "items": [
            {
                "mark": "A1",
                "assemblies": ["Casing-walls"],
                "quantity": 1,
                "parts": [{"mark": n, "quantity": 1} for n in walls],
                "unit_mass_kg": 2.0 * len(walls),
                "total_mass_kg": 2.0 * len(walls),
            }
        ],
        "loose": [{"mark": n, "quantity": 1, "total_mass_kg": 2.0} for n in loose],
    }
    assert failed(assembly_checks(plan, bom, listed)) == []
    wrong = copy.deepcopy(listed)
    wrong["items"][0]["parts"].pop()  # a wall part neither in the sub-assembly nor loose
    wrong["items"][0]["unit_mass_kg"] -= 2.0
    assert failed(assembly_checks(plan, bom, wrong)) == ["bom.assemblies", "bom.assemblies_mass"]


def test_a_bought_in_item_is_never_welded_into_a_sub_assembly(casing: tuple[EkmRecord, Any, Plan]) -> None:
    _, _, plan = casing
    parts = [p.model_copy(update={"assembly": "Casing-walls"}) if p.name == "door_side" else p for p in plan.parts]
    with pytest.raises(ValueError, match="door_side is delivered loose"):
        Plan.model_validate({**plan.model_dump(), "parts": [p.model_dump() for p in parts]})
