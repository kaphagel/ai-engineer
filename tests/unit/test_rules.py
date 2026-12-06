"""Rules as data (ADR-0007): restricted expressions and the generic rule engine."""

import pytest

from iaiep.rules.engine import RuleError, evaluate_rules, run_tests
from iaiep.rules.expressions import ExpressionError, evaluate, parse
from iaiep.rules.model import RulePackage


def package(*rules: dict[str, object]) -> RulePackage:
    return RulePackage.model_validate(
        {
            "schema_version": 1,
            "id": "test.pkg",
            "version": "0.1.0",
            "sub_assembly": "test",
            "description": "test",
            "source": "test",
            "approved": False,
            "rules": list(rules),
        }
    )


@pytest.mark.parametrize(
    "text",
    [
        '__import__("os")',
        "open('x')",
        "(lambda: 1)()",
        "[x for x in a for y in b]",
        "[x for x.y in a]",
        "a if b else c.__class__()",
        "f(*a)",
    ],
)
def test_expressions_refuse_anything_but_formulas(text: str) -> None:
    with pytest.raises(ExpressionError, match="not allowed"):
        parse(text)


def test_list_comprehensions_bind_local_names_only() -> None:
    expr = parse("[[-d, w / 2] for d, w in zip(depths, widths) if d > 0]")
    assert expr.names == {"depths", "widths"}
    assert evaluate(expr, {"depths": [0, 100], "widths": [4, 6]}) == [[-100, 3.0]]
    assert evaluate("interp(150, [0, 100, 200], [0, 10, 30])", {}) == 20
    with pytest.raises(ExpressionError, match="cannot unpack"):
        evaluate("[a for a, b in x]", {"x": [1]})


def test_expressions_compute_with_lists_and_dotted_names() -> None:
    assert evaluate("cumsum(h)[:-1]", {"h": [1200, 1500, 1500]}) == [1200, 2700]
    assert evaluate("door.w_mm / 2 + max(1, 2)", {"door.w_mm": 700}) == 352
    assert evaluate("'Frame-' + str(n) + '/' + str(x)", {"n": 2.0, "x": 2.5}) == "Frame-2/2.5"
    with pytest.raises(ExpressionError, match="unknown parameter 'b'"):
        evaluate("a + b", {"a": 1})


def test_rules_run_in_dependency_order_and_given_values_win() -> None:
    pkg = package(
        {"id": "c", "type": "equation", "description": "c", "output": "c", "unit": "mm", "expression": "b * 2"},
        {"id": "b", "type": "equation", "description": "b", "output": "b", "unit": "mm", "expression": "a + 1"},
        {"id": "ok", "type": "constraint", "description": "limit", "expression": "c <= 10"},
    )
    result = evaluate_rules([pkg], {"a": 1})
    assert result.values["c"] == 4
    assert result.derived["c"].inputs == ("b",) and result.derived["c"].rule == "c@0.1.0"
    assert [(c.rule, c.passed, c.approved) for c in result.constraints] == [("ok@0.1.0", True, False)]

    given = evaluate_rules([pkg], {"a": 1, "b": 100})
    assert given.values["b"] == 100 and given.overridden == [("b", "b@0.1.0")]
    assert given.failed_constraints[0].rule == "ok@0.1.0"


def test_a_cycle_is_an_error() -> None:
    pkg = package(
        {"id": "a", "type": "equation", "description": "a", "output": "a", "unit": "", "expression": "b"},
        {"id": "b", "type": "equation", "description": "b", "output": "b", "unit": "", "expression": "a"},
    )
    with pytest.raises(RuleError, match="cycle"):
        evaluate_rules([pkg], {})


def test_solve_finds_the_root_in_its_bracket_or_says_there_is_none() -> None:
    pkg = package(
        {
            "id": "root",
            "type": "solve",
            "description": "x^2 = k",
            "output": "r",
            "unit": "",
            "equation": "x * x == k",
            "bracket": ["0", "k"],
            "tests": [{"given": {"k": 2}, "expect": 2**0.5, "tolerance": 1e-12}],
        }
    )
    assert run_tests(pkg) == []
    assert evaluate_rules([pkg], {"k": 9}).values["r"] == pytest.approx(3, abs=1e-12)
    with pytest.raises(RuleError, match="no solution"):
        evaluate_rules([pkg], {"k": -1})


def test_a_rule_test_that_does_not_hold_is_reported() -> None:
    pkg = package(
        {
            "id": "double",
            "type": "equation",
            "description": "d",
            "output": "d",
            "unit": "",
            "expression": "a * 2",
            "tests": [{"given": {"a": 2}, "expect": 5}],
        }
    )
    assert run_tests(pkg) == ["double@0.1.0 test 1: expected 5.0, got 4"]
