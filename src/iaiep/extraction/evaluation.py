"""Evaluation of a requirement-analysis result against expectations (spec §1.2 F-3, §6.8.7, §21.3).

Each target field has an expectation:

- ``found`` with a value: the sources state this value;
- not found (``missing``, ``ambiguous``, ``conflicting``, any of them accepted): the sources do not establish a value;
- ``unknown``: no ground truth, for example a TSD cell that is empty (an empty cell does not prove that the
  sources are silent). Such fields need a person.

Outcomes per field:

| Expected | Extracted | Outcome |
|:---|:---|:---|
| found | found, same value | correct |
| found | found, other value | wrong |
| found | not found | flagged (acceptable, not correct) |
| not found | found | invented |
| not found | an accepted status | correct |
| not found | another not-found status | flagged |
| unknown | anything | needs_review |

F-3: critical fields 100 % correct or flagged, non-critical fields at least 95 % correct, zero invented values.
"""

from collections.abc import Mapping
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

type Outcome = Literal["correct", "wrong", "flagged", "invented", "needs_review"]
_NOT_FOUND = {"missing", "ambiguous", "conflicting"}


class Expectation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    status: list[Literal["found", "missing", "ambiguous", "conflicting", "unknown"]] = Field(min_length=1)
    value: float | int | str | None = None
    relative_tolerance: float = 1e-6
    source: str = ""  # where the expectation comes from, for example a TSD cell

    @classmethod
    def found(cls, value: float | int | str, source: str = "") -> "Expectation":
        return cls(status=["found"], value=value, source=source)

    @classmethod
    def not_found(cls, *statuses: Literal["missing", "ambiguous", "conflicting"], source: str = "") -> "Expectation":
        return cls(status=list(statuses or ("missing", "ambiguous", "conflicting")), source=source)

    @classmethod
    def unknown(cls, source: str = "") -> "Expectation":
        return cls(status=["unknown"], source=source)


class FieldEvaluation(BaseModel):
    field: str
    criticality: str
    outcome: Outcome
    expected: Expectation
    extracted_status: str
    extracted_value: Any = None
    detail: str = ""


class Evaluation(BaseModel):
    fields: list[FieldEvaluation]
    counts: dict[str, int]
    critical_correct_or_flagged: float | None  # share of critical fields with ground truth; None if there are none
    non_critical_correct: float | None
    invented: int
    passed: bool  # the F-3 criteria; fields needing review are excluded and listed

    def summary(self) -> str:
        def pct(x: float | None) -> str:
            return "n/a" if x is None else f"{100 * x:.0f} %"

        lines = [
            f"F-3 {'PASSED' if self.passed else 'FAILED'}: "
            f"critical correct or flagged {pct(self.critical_correct_or_flagged)} (need 100 %), "
            f"non-critical correct {pct(self.non_critical_correct)} (need 95 %), invented {self.invented} (need 0)",
            "outcomes: " + ", ".join(f"{k} {v}" for k, v in self.counts.items()),
        ]
        lines += [
            f"  {f.outcome.upper()}: {f.field} ({f.criticality}) {f.detail}"
            for f in self.fields
            if f.outcome != "correct"
        ]
        return "\n".join(lines)


def _same(expected: Expectation, value: Any) -> bool:
    if isinstance(expected.value, int | float) and isinstance(value, int | float) and not isinstance(value, bool):
        scale = max(abs(expected.value), abs(value), 1e-12)
        return abs(expected.value - value) <= expected.relative_tolerance * scale
    if isinstance(expected.value, str) and isinstance(value, str):
        return " ".join(expected.value.split()).casefold() == " ".join(value.split()).casefold()
    return False


def evaluate(result: Mapping[str, Any], expectations: Mapping[str, Expectation]) -> Evaluation:
    """Evaluate a skill output (valid against its output schema). Every item needs an expectation."""
    fields = []
    for item in result["items"]:
        name, status = item["field"], item["status"]
        expected = expectations.get(name)
        if expected is None:
            raise ValueError(f"no expectation for {name}")
        value = item.get("value")
        outcome: Outcome
        detail = ""
        if "unknown" in expected.status:
            outcome = "needs_review"
            detail = f"no ground truth; extracted {status} {value if value is not None else ''}".rstrip()
        elif "found" in expected.status:
            if status == "found":
                outcome = "correct" if _same(expected, value) else "wrong"
                detail = "" if outcome == "correct" else f"expected {expected.value!r}, extracted {value!r}"
            else:
                outcome = "flagged"
                detail = f"expected {expected.value!r}, extracted {status}"
        elif status == "found":
            outcome = "invented"
            detail = f"expected {'/'.join(expected.status)}, extracted {value!r}"
        else:
            outcome = "correct" if status in expected.status else "flagged"
            detail = "" if outcome == "correct" else f"expected {'/'.join(expected.status)}, extracted {status}"
        fields.append(
            FieldEvaluation(
                field=name,
                criticality=item["criticality"],
                outcome=outcome,
                expected=expected,
                extracted_status=status,
                extracted_value=value,
                detail=detail,
            )
        )
    if missing := set(expectations) - {f.field for f in fields}:
        raise ValueError(f"expectations for fields that are not in the result: {sorted(missing)}")

    judged = [f for f in fields if f.outcome != "needs_review"]
    critical = [f for f in judged if f.criticality == "critical"]
    non_critical = [f for f in judged if f.criticality != "critical"]
    critical_ok = sum(f.outcome in ("correct", "flagged") for f in critical) / len(critical) if critical else None
    non_critical_ok = sum(f.outcome == "correct" for f in non_critical) / len(non_critical) if non_critical else None
    invented = sum(f.outcome == "invented" for f in fields)
    counts = {
        o: sum(f.outcome == o for f in fields) for o in ("correct", "flagged", "wrong", "invented", "needs_review")
    }
    return Evaluation(
        fields=fields,
        counts=counts,
        critical_correct_or_flagged=critical_ok,
        non_critical_correct=non_critical_ok,
        invented=invented,
        passed=invented == 0 and critical_ok in (None, 1.0) and (non_critical_ok is None or non_critical_ok >= 0.95),
    )
