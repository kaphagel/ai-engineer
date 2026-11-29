"""Deterministic parts of the requirement-analysis runner and the F-3 evaluation, with stubbed model responses."""

import json
from pathlib import Path
from typing import Any

import pytest

from iaiep.config import LLMSettings
from iaiep.extraction.conversation import render
from iaiep.extraction.evaluation import Expectation, evaluate
from iaiep.extraction.requirement_analysis import (
    Check,
    ModelResponse,
    ReplayClient,
    SkillRefusedError,
    SkillRunError,
    SourceArtifact,
    Target,
    TargetField,
    run_requirement_analysis,
)
from iaiep.skills.package import SkillPackage, load_skill

SKILL_DIR = Path(__file__).parents[2] / "skills" / "engineering" / "requirement-analysis"
TARGET = Target(
    schema_id="test.input-set",
    schema_version=1,
    fields=[
        TargetField(field="height_mm", quantity="length", unit="mm", criticality="critical"),
        TargetField(field="density_t_m3", quantity="density", unit="t/m3", criticality="non_critical"),
        TargetField(field="heating", quantity="boolean", unit="", criticality="non_critical"),
    ],
)
DOC = "Hopper height: 3,5 m.\nBulk density 800 kg/m³.\fHeating is required."
SETTINGS = LLMSettings("http://stub/v1", "stub", "x")


class Stub:
    def __init__(self, output: dict[str, Any] | None = None, prompt_tokens: int | None = None) -> None:
        self.output = output
        self.prompt_tokens = prompt_tokens
        self.calls = 0

    def submit(self, messages: list[dict[str, str]], tool: dict[str, Any]) -> ModelResponse:
        self.calls += 1
        return ModelResponse(json.dumps(self.output), "", self.prompt_tokens, None, 0.0)


@pytest.fixture
def skill() -> SkillPackage:
    return load_skill(SKILL_DIR)


@pytest.fixture
def source(tmp_path: Path) -> SourceArtifact:
    (tmp_path / "spec.md").write_text(DOC)
    return SourceArtifact(
        artifact_id="SPEC",
        revision="A",
        classification="public",
        kind="customer_specification",
        path=tmp_path / "spec.md",
    )


def item(field: str, value: Any, unit: str | None, quote: str, page: int = 1) -> dict[str, Any]:
    return {
        "field": field,
        "status": "found",
        "value_as_stated": value,
        "unit_as_stated": unit,
        "sources": [{"artifact_id": "SPEC", "page": page, "location": "line", "quote": quote}],
    }


GOOD = [
    item("height_mm", "3,5", "m", "Hopper height: 3,5 m."),
    item("density_t_m3", 800, "kg/m³", "Bulk density 800 kg/m³."),
    item("heating", True, None, "Heating is required.", page=2),
]


def run(
    skill: SkillPackage, source: SourceArtifact, items: list[dict[str, Any]]
) -> tuple[dict[str, Any], dict[str, Check]]:
    result = run_requirement_analysis(skill, "P1", [source], TARGET, Stub({"items": items}), SETTINGS, development=True)
    return {i["field"]: i for i in result.result["items"]}, {c.name: c for c in result.checks}


def test_values_are_converted_from_the_stated_unit_and_the_original_is_kept(
    skill: SkillPackage, source: SourceArtifact
) -> None:
    items, checks = run(skill, source, GOOD)
    assert (items["height_mm"]["value"], items["height_mm"]["original"]) == (3500, {"value": 3.5, "unit": "m"})
    assert (items["density_t_m3"]["value"], items["density_t_m3"]["unit"]) == (0.8, "t/m3")
    assert items["heating"]["value"] == "yes"
    assert all(c.passed for c in checks.values())


def test_unverifiable_values_are_not_passed_on_as_found(skill: SkillPackage, source: SourceArtifact) -> None:
    items, checks = run(
        skill,
        source,
        [
            item("height_mm", 3500, "mm", "The hopper is 3500 mm high."),  # quote not in the document
            item("density_t_m3", 0.8, "t/m3", "Bulk density 800 kg/m³."),  # converted by the model
            item("heating", True, None, "Heating is required.", page=1),  # genuine, but on page 2
        ],
    )
    assert items["height_mm"]["status"] == "missing"
    assert "not accepted" in items["height_mm"]["note"]
    assert items["density_t_m3"]["status"] == "ambiguous"
    assert (items["heating"]["status"], items["heating"]["sources"][0]["page"]) == ("found", 2)
    assert checks["cited_page_correct"].details == ["heating: quote is on page 2 of SPEC, not page 1; corrected"]
    assert not checks["every_found_value_has_verbatim_source"].passed
    assert not checks["found_value_occurs_in_its_quote"].passed


class Lapse:
    """A model that submits only the first field, and the rest when asked again."""

    def __init__(self) -> None:
        self.requests: list[list[dict[str, str]]] = []

    def submit(self, messages: list[dict[str, str]], tool: dict[str, Any]) -> ModelResponse:
        self.requests.append(messages)
        items = GOOD[:1] if len(self.requests) == 1 else GOOD[1:]
        return ModelResponse(json.dumps({"items": items}), "", None, None, 0.0, f"thinking {len(self.requests)}")


def test_fields_left_out_are_asked_for_again_and_the_lapse_stays_visible(
    skill: SkillPackage, source: SourceArtifact
) -> None:
    model = Lapse()
    run = run_requirement_analysis(skill, "P1", [source], TARGET, model, SETTINGS, development=True)
    items = {i["field"]: i for i in run.result["items"]}
    assert [items[f]["status"] for f in ("height_mm", "density_t_m3", "heating")] == ["found"] * 3
    assert "density_t_m3, heating" in model.requests[1][-1]["content"]  # the follow-up names what is missing
    checks = {c.name: c for c in run.checks}
    assert checks["every_target_field_reported_once"].passed
    assert checks["all_fields_in_first_submission"].details == [
        "not in the first submission, asked again: density_t_m3, heating"
    ]
    replayed = run_requirement_analysis(
        skill, "P1", [source], TARGET, ReplayClient(run.record), SETTINGS, development=True
    )
    assert replayed.result == run.result  # the record holds both answers


def test_the_conversation_shows_both_exchanges_and_the_runner_verdict(
    skill: SkillPackage, source: SourceArtifact
) -> None:
    run = run_requirement_analysis(skill, "P1", [source], TARGET, Lapse(), SETTINGS, development=True)
    text = render(run.record, run.result)
    assert "| heating | **found** True “Heating is required.” (SPEC p2) | **found** yes |" in text  # follow-up answer
    assert text.count("### Reasoning") == 2 and "thinking 2" in text
    assert "## Runner follow-up question" in text and "Hopper height: 3,5 m." in text  # the document as sent
    assert "- **FAIL** all_fields_in_first_submission" in text


def test_a_yes_from_a_hedged_statement_is_ambiguous(skill: SkillPackage, source: SourceArtifact) -> None:
    source.path.write_text(DOC.replace("Heating is required.", "Heating may be required."))
    items, checks = run(skill, source, [*GOOD[:2], item("heating", True, None, "Heating may be required.", page=2)])
    assert items["heating"]["status"] == "ambiguous"
    assert "not definite (may)" in items["heating"]["note"]
    assert checks["found_yes_no_not_hedged"].details == ["heating: 'yes' from a quote with may"]


def test_unknown_duplicate_and_unreported_fields(skill: SkillPackage, source: SourceArtifact) -> None:
    items, checks = run(skill, source, [GOOD[0], GOOD[0], item("colour", "red", None, "Hopper height")])
    assert set(items) == {"height_mm", "density_t_m3", "heating"}
    assert items["heating"] == {
        "field": "heating",
        "criticality": "non_critical",
        "status": "missing",
        "sources": [],
        "note": "Not reported by the model.",
    }
    assert checks["every_target_field_reported_once"].details == [
        "height_mm reported more than once; the first is used",
        "unknown field 'colour'",
        "density_t_m3 not reported",
        "heating not reported",
    ]


def test_assumed_or_unconvertible_units_make_the_value_ambiguous(skill: SkillPackage, source: SourceArtifact) -> None:
    assumed = GOOD[0] | {"unit_as_stated": "ft"}  # not written in the source
    unconvertible = item("height_mm", 800, "kg/m³", "Bulk density 800 kg/m³.")
    no_unit = GOOD[1] | {"unit_as_stated": None}
    items, checks = run(skill, source, [assumed, no_unit, GOOD[2]])
    assert (items["height_mm"]["status"], items["density_t_m3"]["status"]) == ("ambiguous", "ambiguous")
    assert not checks["found_unit_occurs_in_its_quote"].passed
    items, checks = run(skill, source, [unconvertible, *GOOD[1:]])
    assert items["height_mm"]["status"] == "ambiguous"
    assert not checks["units_convertible"].passed


def test_critical_fields_not_found_become_open_issues(skill: SkillPackage, source: SourceArtifact) -> None:
    out = run_requirement_analysis(
        skill,
        "P1",
        [source],
        TARGET,
        Stub({"items": [{"field": "height_mm", "status": "missing", "note": "Not stated."}, *GOOD[1:]]}),
        SETTINGS,
        development=True,
    )
    assert out.result["open_issues"] == [
        {
            "fields": ["height_mm"],
            "description": "Critical field height_mm is missing: Not stated.",
            "for_role": "engineering_owner",
        }
    ]
    assert out.result["summary"]["critical_not_found"] == 1


def test_refused_before_the_model_is_called(skill: SkillPackage, source: SourceArtifact) -> None:
    stub = Stub({"items": GOOD})
    confidential = source.model_copy(update={"classification": "confidential"})
    with pytest.raises(SkillRefusedError, match="source_not_permitted_for_model_route: SPEC"):
        run_requirement_analysis(skill, "P1", [confidential], TARGET, stub, SETTINGS, development=True)
    with pytest.raises(SkillRefusedError, match="draft: development runs only"):
        run_requirement_analysis(skill, "P1", [source], TARGET, stub, SETTINGS)
    small = LLMSettings("http://stub/v1", "stub", "x", context_tokens=4096)
    with pytest.raises(SkillRefusedError, match="may not fit the model context"):
        run_requirement_analysis(skill, "P1", [source], TARGET, stub, small, development=True)
    missing = source.model_copy(update={"path": source.path.with_name("absent.pdf")})
    with pytest.raises(SkillRefusedError, match="inaccessible_source"):
        run_requirement_analysis(skill, "P1", [missing], TARGET, stub, SETTINGS, development=True)
    assert stub.calls == 0


def test_a_truncated_prompt_is_an_error(skill: SkillPackage, source: SourceArtifact) -> None:
    with pytest.raises(SkillRunError, match="truncated") as e:
        run_requirement_analysis(
            skill, "P1", [source], TARGET, Stub({"items": GOOD}, prompt_tokens=100), SETTINGS, development=True
        )
    assert e.value.record["response"]["prompt_tokens"] == 100


def test_evaluation_outcomes_and_f3_criteria() -> None:
    result = {
        "items": [
            {"field": "a", "criticality": "critical", "status": "found", "value": 1.0},
            {"field": "b", "criticality": "critical", "status": "missing"},
            {"field": "c", "criticality": "non_critical", "status": "found", "value": 5},
            {"field": "d", "criticality": "non_critical", "status": "found", "value": "x"},
            {"field": "e", "criticality": "non_critical", "status": "conflicting"},
        ]
    }
    expectations = {
        "a": Expectation.found(1.0000000001),
        "b": Expectation.found(2),
        "c": Expectation.not_found("missing"),
        "d": Expectation.unknown("TSD!F1"),
        "e": Expectation.found(4),
    }
    evaluation = evaluate(result, expectations)
    assert [f.outcome for f in evaluation.fields] == ["correct", "flagged", "invented", "needs_review", "flagged"]
    assert (evaluation.critical_correct_or_flagged, evaluation.non_critical_correct) == (1.0, 0.0)
    assert (evaluation.invented, evaluation.passed) == (1, False)
