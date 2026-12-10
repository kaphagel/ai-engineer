"""Suggested follow-on changes for a change set that breaks connected parts (ADR-0031).

Given the engineer's change, the search proposes values for the parts that must change, one fix per round, until
every interface and part check holds or nothing more can be fixed. Candidates come from three general sources:

- **catalogue rows:** a part whose values are a row of a design-basis table (``selections``) may move to another
  row, which sets all its values together (a larger screw and its length; a nut and its height);
- **equal values:** a constraint ``a == b`` is restored by copying the other side (holes that must line up);
- **nearest value:** a single number is moved in steps (0.5 mm for lengths, 0.5 deg for angles, 1 for counts, else
  1 % of the value) to the nearest value at which the item holds. A broken interface is cheap to test, so the steps
  are tried one by one (up to 2000 each way), which also finds narrow windows such as "equal within a tolerance";
  beyond that, and for a part's own checks (each test rebuilds the system), the step count doubles (1, 2, 4, ...)
  until the item holds and bisection finds the nearest step. Doubling assumes the item holds beyond a threshold, as
  limits do; it can step over a narrow window, which is then left to the engineer.

Candidates are first screened cheaply: an interface on its own values, a part's rule or catalogue check by resolving
the system without building geometry; only an acceptance rule on geometry needs the whole assessment. Candidates that
fix the item are compared on the whole system: fewest failing error checks first, then the smallest
relative change. A value once decided, by the engineer or by an earlier round, is never changed again (so the search
cannot undo its own steps); a catalogue part may still move to another row that keeps its decided values (a longer
screw of the chosen diameter). What cannot be fixed (for example a list of hole
positions, or a value only a simulation gives) is left open and named. Nothing is applied: the suggestion is a
change request the engineer reviews.
"""

import re
import uuid
from collections.abc import Callable, Iterator, Mapping
from itertools import islice
from typing import Any

from iaiep import revisions as rv
from iaiep.acceptance import RuleSet
from iaiep.cad.checks import selection_checks
from iaiep.cad.system import interface_env, resolve_system_data
from iaiep.ekm import design_basis
from iaiep.ekm.content import Content
from iaiep.ekm.model import Status
from iaiep.impact import BrokenConstraint, Impact, PartCheck, SuggestedChange, Suggestion
from iaiep.rules.expressions import ExpressionError, Value, evaluate

MAX_ROUNDS = 16
SCREENED = 3  # candidates per value compared on the whole system
SEARCH_RANGE = 10.0  # the nearest-value search goes up to this many times the value (or 1000 steps) each way
DENSE_STEPS = 2000  # steps tried one by one each way when the test is cheap (an interface)
STEPS = {"mm": 0.5, "deg": 0.5}
EQUALITY = re.compile(r"^\s*([A-Za-z_][\w.]*)\s*==\s*([A-Za-z_][\w.]*)\s*$")

type Values = dict[str, Any]
type Item = BrokenConstraint | PartCheck


def suggest(
    data: Mapping[str, Any],
    before: rv.Assessment,
    request: rv.ChangeRequest,
    content: Content,
    rule_sets: Mapping[str, RuleSet],
) -> Suggestion:
    """Follow-on changes for ``data`` (the system with the engineer's change applied)."""
    fixed = {op.target for op in request.operations}
    current: Mapping[str, Any] = data
    chosen: dict[str, SuggestedChange] = {}
    decided: Values = {}
    for _ in range(MAX_ROUNDS):
        state = rv.assess(current, content, rule_sets)
        impact = rv.connected_impact(before, state, content, rule_sets)
        if impact is None:
            return Suggestion(operations=[], closed=False, open=["not a system: nothing connected to suggest"])
        if impact.closed:
            return Suggestion(operations=list(chosen.values()), closed=True, open=[])
        decided |= {t: state.parameters[t].value for t in fixed if t in state.parameters}
        unfixed = []
        for item in _items(impact):
            names = [n for n in _names(item) if _changeable(n, state) and n not in decided]
            best = _fix(item, names, decided, current, state, content, rule_sets)
            if best is None:
                unfixed.append(_label(item))
                continue
            values, why = best
            current = _with(current, state, values)
            for target, value in values.items():
                if _change(state.parameters[target].value, value) == 0:
                    continue  # a catalogue row's unchanged value stays free for a later round
                decided[target] = value
                unit = state.parameters[target].unit or None
                chosen[target] = SuggestedChange(target=target, value=value, unit=unit, reason=why)
            break
        else:
            open_ = [*unfixed, *(f"already broken before the change: {c}" for c in impact.already_broken)]
            return Suggestion(operations=list(chosen.values()), closed=False, open=open_)
    return Suggestion(operations=list(chosen.values()), closed=False, open=[f"not complete after {MAX_ROUNDS} rounds"])


def _items(impact: Impact) -> list[Item]:
    return [*impact.broken, *impact.part_checks]


def _names(item: Item) -> list[str]:
    return list(item.values) if isinstance(item, BrokenConstraint) else list(item.inputs)


def _label(item: Item) -> str:
    names = ", ".join(_names(item)) or "no traced value"
    if isinstance(item, BrokenConstraint):
        return f"{item.interface}: `{item.constraint}` (no suggestion for: {names})"
    return f"{item.check}: {item.detail} (no suggestion for: {names}){'; ' + item.note if item.note else ''}"


def _changeable(name: str, state: rv.Assessment) -> bool:
    p = state.parameters.get(name)
    return "." in name and p is not None and p.status is not Status.DERIVED and p.value is not None


def _fix(
    item: Item,
    names: list[str],
    decided: Values,
    current: Mapping[str, Any],
    state: rv.Assessment,
    content: Content,
    rule_sets: Mapping[str, RuleSet],
) -> tuple[Values, str] | None:
    """The best candidate that fixes the item, compared on the whole system, with its reason."""
    holds = _screen(item, current, state, content, rule_sets)

    def allowed(values: Values) -> bool:
        return all(t not in decided or _change(decided[t], v) == 0 for t, v in values.items())

    screened: list[tuple[Values, float]] = []
    for name in names:
        discrete = (c for c in _discrete(name, item, state, content) if allowed(c[0]) and holds(c[0]))
        found = list(islice(discrete, SCREENED))
        if not found and not _in_selection(name, state):
            found = _nearest(name, state, holds, DENSE_STEPS if isinstance(item, BrokenConstraint) else 0)
        screened += found
    best: tuple[int, float, Values] | None = None
    for values, cost in screened:
        try:
            after = rv.assess(_with(current, state, values), content, rule_sets)
        except (rv.ChangeError, ValueError):
            continue
        if not _fixed(item, after):
            continue
        score = (sum(c.failed for c in after.checks), cost, values)
        if best is None or score[:2] < best[:2]:
            best = score
    if best is None:
        return None
    what = f"{item.interface}: {item.constraint}" if isinstance(item, BrokenConstraint) else item.check
    return best[2], f"restores {what}"


def _screen(
    item: Item, current: Mapping[str, Any], state: rv.Assessment, content: Content, rule_sets: Mapping[str, RuleSet]
) -> Callable[[Values], bool]:
    """A quick test whether candidate values fix the item."""
    if isinstance(item, BrokenConstraint):
        assert state.system is not None
        interface = next(i for i in state.system.system.interfaces if i.id == item.interface)
        env = interface_env(interface, state.system.system.values(), state.system.subsystems)
        return lambda values: all(_true(c, env | values) for c in interface.constraints)
    sid, _, local = item.check.partition(".")

    def quick(values: Values) -> bool:
        try:
            data = _with(current, state, values)
            if local.startswith("rule."):
                result = resolve_system_data(data["system"], data["records"], lambda _domain: content)
                return not any(c.failed for c in result.checks if c.id == item.check)
            if local.startswith("design.selection."):
                result = resolve_system_data(data["system"], data["records"], lambda _domain: content)
                own = selection_checks(result.subsystems[sid].ekm, content.bases)
                return not any(c.failed for c in own if f"{sid}.{c.id}" == item.check)
            return _fixed(item, rv.assess(data, content, rule_sets))
        except (rv.ChangeError, ValueError):
            return False

    return quick


def _in_selection(name: str, state: rv.Assessment) -> bool:
    assert state.system is not None
    sid, _, local = name.partition(".")
    return any(local in s.columns for s in state.system.subsystems[sid].ekm.selections)


def _discrete(name: str, item: Item, state: rv.Assessment, content: Content) -> Iterator[tuple[Values, float]]:
    """Catalogue rows (nearest first) and, for ``a == b``, the other side's value."""
    assert state.system is not None
    sid, _, local = name.partition(".")
    sub = state.system.subsystems[sid]
    old = state.parameters[name].value
    for s in sub.ekm.selections:
        if local not in s.columns:
            continue
        columns, rows, _ = design_basis.table(content.bases, sub.ekm, s.table)
        options = []
        for row in rows:
            values = {f"{sid}.{p}": row[columns.index(c)] for p, c in s.columns.items()}
            cost = sum(_change(state.parameters[t].value, v) for t, v in values.items())
            if cost > 0:
                options.append((values, cost))
        yield from sorted(options, key=lambda o: o[1])
        return  # a catalogue value only moves to another row
    if isinstance(item, BrokenConstraint):
        m = EQUALITY.match(item.constraint)
        if m and name in m.groups():
            other = m[2] if m[1] == name else m[1]
            value = _value_of(other, state)
            if value is not None:
                yield {name: value}, _change(old, value)


def _nearest(
    name: str, state: rv.Assessment, holds: Callable[[Values], bool], dense: int
) -> list[tuple[Values, float]]:
    """For a single number: in each direction the nearest step at which the item holds (``dense`` steps one by one,
    then expand and bisect)."""
    old = state.parameters[name].value
    if not isinstance(old, (int, float)) or isinstance(old, bool):
        return []
    unit = state.parameters[name].unit
    count = isinstance(old, int) and not unit
    step = 1 if count else STEPS.get(unit.casefold(), max(abs(old) * 0.01, 1e-6))
    limit = max(int(abs(old) * SEARCH_RANGE / step), 1000)
    found = []
    for sign in (1, -1):

        def value(k: int, sign: int = sign) -> float:
            v = old + sign * k * step
            return round(v) if count else round(v, 9)

        def ok(k: int) -> bool:
            return not (old > 0 and value(k) <= 0) and holds({name: value(k)})

        k = next((i for i in range(1, dense + 1) if not (old > 0 and value(i) <= 0) and ok(i)), None)
        if k is not None:
            found.append(({name: value(k)}, _change(old, value(k))))
            continue
        low, k = dense, max(dense * 2, 1)
        while k <= limit and not (old > 0 and value(k) <= 0):
            if ok(k):
                while k - low > 1:
                    mid = (low + k) // 2
                    low, k = (low, mid) if ok(mid) else (mid, k)
                found.append(({name: value(k)}, _change(old, value(k))))
                break
            low, k = k, k * 2
    return sorted(found, key=lambda f: f[1])


def _fixed(item: Item, after: rv.Assessment) -> bool:
    if isinstance(item, PartCheck):
        return not any(c.failed for c in after.checks if c.id == item.check)
    assert after.system is not None
    interface = next(i for i in after.system.system.interfaces if i.id == item.interface)
    return _true(item.constraint, interface_env(interface, after.system.system.values(), after.system.subsystems))


def _with(current: Mapping[str, Any], state: rv.Assessment, values: Values) -> dict[str, Any]:
    ops = [
        rv.Operation(op="set_parameter", target=t, value=v, unit=state.parameters[t].unit or None)
        for t, v in values.items()
    ]
    request = rv.ChangeRequest(
        schema_version=rv.SCHEMA_VERSION,
        id=uuid.uuid4(),
        record=state.ekm.uuid,
        expected_revision=1,
        description="suggestion",
        rationale="suggested follow-on change (ADR-0031)",
        proposed_by="suggestion",
        operations=ops,
    )
    return rv.apply(current, state, request)


def _value_of(name: str, state: rv.Assessment) -> Value | None:
    p = state.parameters.get(name)
    return None if p is None else p.value


def _change(old: Any, new: Any) -> float:
    """The relative size of a change (summed over list entries; 1 for other values that differ)."""
    if isinstance(old, list) and isinstance(new, list) and len(old) == len(new):
        return sum(_change(a, b) for a, b in zip(old, new, strict=True))
    if isinstance(old, (int, float)) and isinstance(new, (int, float)) and not isinstance(old, bool):
        return abs(float(new) - float(old)) / max(abs(float(old)), 1e-9)
    return 0.0 if old == new else 1.0


def _true(expression: str, env: Mapping[str, Value]) -> bool:
    try:
        return bool(evaluate(expression, env))
    except ExpressionError:
        return False
