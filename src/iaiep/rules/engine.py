"""Generic rule engine (ADR-0007; v4 §8.3, §9.4): evaluates rule packages on a set of values.

Rules run in dependency order (a rule runs after the rules that derive its inputs); a cycle is an error. A rule
whose inputs are neither given nor derived is not run and is listed as unavailable.
Values given by the caller (specified, selected or assumed in the EKM record) always win: a rule whose
output is already given is not run and is reported as overridden. ``solve`` rules use bisection inside
their bracket and report the number of iterations. Constraints are evaluated after all values exist.
"""

import ast
import graphlib
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from iaiep.rules.expressions import Expression, ExpressionError, Value, evaluate, parse
from iaiep.rules.model import Rule, RulePackage

MAX_ITERATIONS = 200
SOLVE_UNKNOWN = "x"


class RuleError(ValueError):
    """The rules cannot be evaluated (cycle, unknown parameter, no solution, failing formula)."""


@dataclass(frozen=True)
class Derived:
    name: str
    value: Value
    unit: str
    rule: str  # id@version
    package: str  # id@version
    inputs: tuple[str, ...]
    iterations: int | None = None  # solve rules


@dataclass(frozen=True)
class ConstraintResult:
    rule: str
    package: str
    description: str
    passed: bool
    approved: bool
    source: str
    detail: str


@dataclass
class Evaluation:
    values: dict[str, Value]
    derived: dict[str, Derived] = field(default_factory=dict)
    overridden: list[tuple[str, str]] = field(default_factory=list)  # (output, rule) not run: value given
    unavailable: list[tuple[str, list[str]]] = field(default_factory=list)  # (rule, missing inputs) not run
    skipped: list[str] = field(default_factory=list)  # rules whose applies_if is false
    constraints: list[ConstraintResult] = field(default_factory=list)

    @property
    def failed_constraints(self) -> list[ConstraintResult]:
        return [c for c in self.constraints if not c.passed]


Functions = Mapping[str, Callable[..., Any]] | None


def evaluate_rules(
    packages: Iterable[RulePackage], given: Mapping[str, Value], functions: Functions = None
) -> Evaluation:
    """``functions``: the host functions the caller provides (``HOST_FUNCTIONS``, for example a record's sections)."""
    owned: dict[str, tuple[Rule, RulePackage]] = {}
    constraints: list[tuple[Rule, RulePackage]] = []
    for package in packages:
        for rule in package.rules:
            if rule.output is None:
                constraints.append((rule, package))
            elif rule.output in owned:
                raise RuleError(f"{rule.output} is derived by {owned[rule.output][0].ref} and {rule.ref}")
            else:
                owned[rule.output] = (rule, package)

    result = Evaluation(values=dict(given))
    to_run = {}
    for output, (rule, package) in owned.items():
        if output in given:
            result.overridden.append((output, rule.ref))
        else:
            to_run[output] = (rule, package)

    graph = {output: {n for n in inputs(rule) if n in to_run} for output, (rule, _) in to_run.items()}
    try:
        order = list(graphlib.TopologicalSorter(graph).static_order())
    except graphlib.CycleError as exc:
        raise RuleError(f"rules depend on each other in a cycle: {' -> '.join(exc.args[1])}") from exc

    for output in order:
        rule, package = to_run[output]
        missing = sorted(n for n in inputs(rule) if n not in result.values)
        if missing:
            # Not an error here: the design may not need this value. Whatever uses it later fails clearly.
            result.unavailable.append((rule.ref, missing))
            continue
        if rule.applies_if is not None and not _run(rule, rule.applies_if, result.values, functions):
            result.skipped.append(rule.ref)
            continue
        try:
            value, iterations = _derive(rule, result.values, functions)
        except RuleError as exc:
            broken = _broken_by_given(constraints, given, functions)
            if broken:
                raise RuleError(f"{exc}; the given values break: {'; '.join(broken)}") from exc
            raise
        result.values[output] = value
        result.derived[output] = Derived(
            output, value, rule.unit or "", rule.ref, package.ref, tuple(sorted(inputs(rule))), iterations
        )

    for rule, package in constraints:
        missing = sorted(n for n in inputs(rule) if n not in result.values)
        if missing:
            result.unavailable.append((rule.ref, missing))
            continue
        if rule.applies_if is not None and not _run(rule, rule.applies_if, result.values, functions):
            result.skipped.append(rule.ref)
            continue
        assert rule.expression is not None
        passed = bool(_run(rule, rule.expression, result.values, functions))
        expr = parse(rule.expression)
        shown = ", ".join(f"{n} = {_show(result.values[n])}" for n in sorted(expr.names) if n in result.values)
        result.constraints.append(
            ConstraintResult(
                rule.ref,
                package.ref,
                rule.description,
                passed,
                rule.approved,
                rule.source,
                f"{rule.expression} ({shown})",
            )
        )
    return result


def inputs(rule: Rule) -> set[str]:
    texts = [rule.expression, rule.equation, rule.applies_if, *(rule.bracket or [])]
    names: set[str] = set()
    for text in texts:
        if text is not None:
            names |= parse(text).names
    if rule.type == "solve":
        names.discard(SOLVE_UNKNOWN)
    return names


def _broken_by_given(
    constraints: Iterable[tuple[Rule, RulePackage]], given: Mapping[str, Value], functions: Functions = None
) -> list[str]:
    """Constraints that the given values alone already break: the likely reason a derivation failed."""
    broken = []
    for rule, _ in constraints:
        if rule.expression is None or not inputs(rule) <= set(given):
            continue
        try:
            if rule.applies_if is not None and not evaluate(rule.applies_if, given, functions):
                continue
            if not evaluate(rule.expression, given, functions):
                broken.append(f"{rule.ref} ({rule.description})")
        except ExpressionError:
            continue
    return broken


def run_tests(package: RulePackage) -> list[str]:
    """Run every rule's test cases on the rule alone. Returns the failures (empty when all pass)."""
    failures = []
    for rule in package.rules:
        for k, test in enumerate(rule.tests, start=1):
            try:
                if rule.type == "constraint":
                    assert rule.expression is not None
                    got: Value = bool(_run(rule, rule.expression, test.given))
                else:
                    got = _derive(rule, test.given)[0]
            except RuleError as exc:
                failures.append(f"{rule.ref} test {k}: {exc}")
                continue
            if not _close(got, test.expect, test.tolerance):
                failures.append(f"{rule.ref} test {k}: expected {test.expect}, got {_show(got)}")
    return failures


def _derive(rule: Rule, values: Mapping[str, Value], functions: Functions = None) -> tuple[Value, int | None]:
    if rule.type == "equation":
        assert rule.expression is not None
        return _run(rule, rule.expression, values, functions), None
    assert rule.equation is not None and rule.bracket is not None
    lhs, rhs = _sides(rule)
    lo, hi = (float(_number(rule, _run(rule, b, values, functions))) for b in rule.bracket)

    def residual(x: float) -> float:
        env = {**values, SOLVE_UNKNOWN: x}
        a, b = (_run(rule, side, env, functions) for side in (lhs, rhs))
        return float(_number(rule, a)) - float(_number(rule, b))

    f_lo, f_hi = residual(lo), residual(hi)
    if f_lo == 0:
        return lo, 0
    if f_hi == 0:
        return hi, 0
    if (f_lo > 0) == (f_hi > 0):
        raise RuleError(f"{rule.ref}: no solution between {lo:g} and {hi:g}")
    for iteration in range(1, MAX_ITERATIONS + 1):
        mid = (lo + hi) / 2
        f_mid = residual(mid)
        if f_mid == 0 or (hi - lo) / 2 <= rule.tolerance * max(1.0, abs(mid)):
            return mid, iteration
        if (f_mid > 0) == (f_lo > 0):
            lo, f_lo = mid, f_mid
        else:
            hi = mid
    raise RuleError(f"{rule.ref}: did not converge in {MAX_ITERATIONS} iterations")


def _sides(rule: Rule) -> tuple[Expression, Expression]:
    assert rule.equation is not None
    tree = ast.parse(rule.equation.strip(), mode="eval").body
    if not (isinstance(tree, ast.Compare) and len(tree.ops) == 1 and isinstance(tree.ops[0], ast.Eq)):
        raise RuleError(f"{rule.ref}: the equation must have the form 'lhs == rhs'")
    return parse(ast.unparse(tree.left)), parse(ast.unparse(tree.comparators[0]))


def _run(rule: Rule, expression: Expression | str, values: Mapping[str, Value], functions: Functions = None) -> Value:
    try:
        return evaluate(expression, values, functions)
    except ExpressionError as exc:
        raise RuleError(f"{rule.ref}: {exc}") from exc


def _number(rule: Rule, value: Value) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise RuleError(f"{rule.ref}: expected a number, got {value!r}")
    return float(value)


def _close(got: Value, expected: float | bool | list[float], tolerance: float) -> bool:
    if isinstance(expected, bool) or isinstance(got, bool):
        return got == expected
    if isinstance(expected, list):
        return (
            isinstance(got, list)
            and len(got) == len(expected)
            and all(_close(g, e, tolerance) for g, e in zip(got, expected, strict=True))
        )
    return isinstance(got, int | float) and abs(got - expected) <= tolerance


def _show(value: Value) -> str:
    if isinstance(value, float):
        return f"{value:.10g}"
    if isinstance(value, list):
        return "[" + ", ".join(_show(v) for v in value) + "]"
    return str(value)
