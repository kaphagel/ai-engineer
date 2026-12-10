"""Acceptance rule sets (ADR-0028): verdicts, bound inputs, tolerances, versions, waivers and the overall result."""

from collections.abc import Callable
from datetime import date
from typing import Any

import pytest

from iaiep.acceptance import (
    PLATFORM_SETS,
    Case,
    Evidence,
    Inputs,
    RuleSet,
    evaluate,
    find_cases,
    load_rule_sets,
    resolve,
    run_case,
    summary,
)
from iaiep.checks import CheckStatus
from iaiep.ekm.model import Waiver

SETS = load_rule_sets()
CASES = find_cases(PLATFORM_SETS / "cases.toml")
FP = "design-1"


def geo() -> RuleSet:
    return SETS["TEST-GEO@2.0"]


def inputs(**values: float | str) -> Inputs:
    """Inputs from the sources TEST-GEO allows, belonging to design state FP."""
    out = Inputs()
    for name, value in values.items():
        source = geo().inputs[name].sources[0]
        out.evidence[name] = Evidence(value, "" if source == "record" else "mm", source, FP, "test")
    return out


GOOD: dict[str, float | str] = {
    "component_type": "bracket",
    "plate_thickness": 8,
    "hole_diameter": 10,
    "hole_center_to_edge_min": 25,
    "hole_center_spacing_min": 40,
    "inner_corner_radius": 8,
}


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.id)
def test_every_case_gives_its_expected_verdicts(case: Case) -> None:
    assert run_case(case, SETS) == case.expected


def test_an_input_from_a_source_the_rule_set_does_not_allow_is_inconclusive() -> None:
    """A safety-relevant value typed into the record cannot stand in for a geometry fact."""
    typed = inputs(**GOOD)
    typed.evidence["hole_center_to_edge_min"] = Evidence(25, "mm", "record", FP, "record parameter edge_mm")
    result = {r.rule.id: r for r in evaluate([geo()], typed, FP)}["GEO-02"]
    assert result.status is CheckStatus.INCONCLUSIVE
    assert "comes from record" in result.detail and "requires geometry" in result.detail


def test_out_of_date_and_unbound_inputs_are_inconclusive() -> None:
    stale = inputs(**GOOD)
    stale.evidence["plate_thickness"] = Evidence(8, "mm", "geometry", "design-0", "yesterday's model")
    unbound = inputs(**{k: v for k, v in GOOD.items() if k != "hole_center_spacing_min"})
    assert {r.rule.id: r.status for r in evaluate([geo()], stale, FP)}["GEO-01"] is CheckStatus.INCONCLUSIVE
    spacing = {r.rule.id: r for r in evaluate([geo()], unbound, FP)}["GEO-03"]
    assert spacing.status is CheckStatus.INCONCLUSIVE and "not bound" in spacing.detail


def test_values_in_other_units_are_converted() -> None:
    metres = inputs(**GOOD)
    metres.evidence["plate_thickness"] = Evidence(0.0035, "m", "geometry", FP, "test")
    assert {r.rule.id: r.status for r in evaluate([geo()], metres, FP)}["GEO-01"] is CheckStatus.FAIL


def _unitless_limit(data: dict[str, Any]) -> None:
    data["rules"][0]["check"] = {"input": "plate_thickness", "op": ">=", "value": 3.7}


def _loose_tolerance(data: dict[str, Any]) -> None:
    data["quantities"]["length"]["tolerance"] = 0.01


def _unknown_input(data: dict[str, Any]) -> None:
    data["rules"][0]["check"] = {"input": "plate_width", "op": ">=", "value": 3, "unit": "mm"}


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (_unitless_limit, "needs a length unit"),
        (_loose_tolerance, "tolerance 0.01 mm is above 0.001 mm"),
        (_unknown_input, "plate_width is not declared"),
    ],
)
def test_a_rule_set_with_a_unitless_limit_a_loose_tolerance_or_an_unknown_input_is_refused(
    change: Callable[[dict[str, Any]], None], message: str
) -> None:
    data = geo().model_dump(by_alias=True)
    change(data)
    with pytest.raises(ValueError, match=message):
        RuleSet.model_validate(data)


def test_an_unpinned_id_takes_the_current_version_and_a_pinned_superseded_one_is_reported() -> None:
    assert [rs.ref for rs in resolve(["TEST-GEO"], SETS)] == ["TEST-GEO@2.0"]
    old = resolve(["TEST-GEO@1.0"], SETS)
    good = inputs(**{k: v for k, v in GOOD.items() if k in old[0].inputs})
    overall = summary(evaluate(old, good, FP))
    assert overall.status is CheckStatus.PASS and "not current: TEST-GEO@1.0" in overall.detail
    with pytest.raises(ValueError, match="not found"):
        resolve(["TEST-GEO@3.0"], SETS)


def test_the_overall_result_is_never_a_pass_without_an_applicable_rule() -> None:
    shaft = summary(evaluate([geo()], inputs(**GOOD | {"component_type": "shaft"}), FP))
    assert shaft.status is CheckStatus.INCONCLUSIVE and "no applicable rules" in shaft.detail


def test_a_failed_warning_does_not_fail_the_design_but_is_listed() -> None:
    results = evaluate([geo()], inputs(**GOOD | {"plate_thickness": 7}), FP)
    overall = summary(results)
    assert overall.status is CheckStatus.PASS and "WARNINGS failed: TEST-GEO@2.0/GEO-05" in overall.detail
    assert overall.criterion_approved is False  # the fictional rule sets are not approved


def test_a_waiver_is_recorded_next_to_a_failed_verdict_and_never_changes_it() -> None:
    ref = "TEST-GEO@2.0/GEO-02"
    waiver = Waiver(rule=ref, design_revision=FP, approved_by="J. Engineer", reason="test", expires=date(2027, 1, 1))
    expired = waiver.model_copy(update={"expires": date(2026, 1, 1)})
    other = waiver.model_copy(update={"design_revision": "design-0"})
    near = inputs(**GOOD | {"hole_center_to_edge_min": 15})
    results = evaluate([geo()], near, FP, [waiver, expired, other], today=date(2026, 12, 10))
    edge = next(r for r in results if r.ref == ref)
    assert edge.status is CheckStatus.FAIL and edge.waivers == (waiver,)
    assert summary(results).status is CheckStatus.FAIL
