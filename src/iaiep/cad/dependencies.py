"""What a part's failing check depends on (ADR-0031): the record values that could fix it.

A check's inputs are named in different ways: an acceptance rule binds its inputs to geometry facts, record values or
simulation results (ADR-0028); a rule constraint names record values; a catalogue selection names the values that
must form a row. Record values are found directly. Geometry facts are traced by **local sensitivity**: each given
numeric value of the record is nudged by a small amount, the plan is built again and its facts compared; a fact that
moves depends on that value. This needs no knowledge of the capabilities, so it holds for any part they can build.
It is local: a value that does not move a fact near the current design (for example the larger of two distances of
which only the smaller counts) is not reported, which is right for the question "what would fix this here".
"""

import copy
from collections.abc import Collection, Mapping
from typing import Any

from iaiep.acceptance import RuleSet
from iaiep.cad.build import build
from iaiep.cad.cli import build_plan
from iaiep.cad.connectivity import CHECK as CONNECTED
from iaiep.cad.connectivity import JointGap, PlanGeometry
from iaiep.cad.facts import geometry_facts
from iaiep.ekm.content import Content
from iaiep.ekm.model import EkmRecord, Status, derive
from iaiep.rules.engine import inputs
from iaiep.rules.expressions import ExpressionError

RELATIVE_STEP = 1e-4
TOLERANCE = 1e-9


def fact_values(data: Mapping[str, Any], content: Content) -> dict[str, float]:
    ekm, _ = derive(content.compose(data), content.packages)
    joint = JointGap.of(content.bases, ekm.project_basis).mm
    return {k: f.value for k, f in geometry_facts(build_plan(ekm, build(ekm, content.library)), joint).items()}


def fact_dependencies(data: Mapping[str, Any], content: Content, facts: Collection[str]) -> dict[str, list[str]]:
    """For each fact, the record's given values it depends on (by local sensitivity)."""
    ekm, _ = derive(content.compose(data), content.packages)
    base = fact_values(data, content)
    found: dict[str, list[str]] = {f: [] for f in facts}
    for name, p in sorted(ekm.parameters.items()):
        if p.status is Status.DERIVED:
            continue
        nudged = _nudge(p.value, p.unit)
        if nudged is None:
            continue
        changed = copy.deepcopy(dict(data))
        params = changed.setdefault("parameters", {})
        params[name] = {"value": nudged, "unit": p.unit, "status": "specified", "source": "sensitivity"}
        try:
            after = fact_values(changed, content)
        except (ValueError, ExpressionError, ArithmeticError):
            continue  # the nudged design cannot be built (for example a table lookup out of range)
        for f in facts:
            a, b = base.get(f), after.get(f)
            if a is None:
                continue
            if b is None or abs(b - a) > TOLERANCE * (1 + abs(a)):
                found[f].append(name)
    return found


def check_inputs(
    check_id: str, ekm: EkmRecord, data: Mapping[str, Any], content: Content, rule_sets: Mapping[str, RuleSet]
) -> tuple[list[str], str]:
    """The record values that could make a failing check of the record pass, and a note on what could not be traced.
    ``check_id`` is the check's ID within the record (without a subsystem prefix)."""
    if check_id.startswith("design.selection."):
        table = check_id.removeprefix("design.selection.")
        return [p for s in ekm.selections if s.table == table for p in s.columns], ""
    if check_id.startswith("rule."):
        ref = check_id.removeprefix("rule.").removesuffix(".measured")
        for package in content.packages.values():
            for rule in package.rules:
                if rule.ref == ref:
                    return given_inputs(ekm, [n for n in inputs(rule) if n in ekm.parameters]), ""
        return [], f"rule {ref} not found"
    if check_id.startswith("acceptance.") and ekm.acceptance is not None:
        set_ref, _, rule_id = check_id.removeprefix("acceptance.").partition("/")
        rs = rule_sets.get(set_ref)
        accepted = next((r for r in rs.rules if r.id == rule_id), None) if rs else None
        if accepted is None:
            return [], f"rule {check_id} not found"
        names = [accepted.check.input, *([accepted.check.of] if accepted.check.of else [])]
        options: list[str] = []
        notes: list[str] = []
        facts = {}
        for n in names:
            binding = ekm.acceptance.inputs.get(n)
            if binding is None:
                notes.append(f"{n} is not bound")
            elif binding.parameter is not None:
                options.append(binding.parameter)
            elif binding.geometry is not None:
                facts[binding.geometry] = n
            else:
                notes.append(f"{n} comes from the simulation result {binding.simulation}")
        if facts:
            for fact, deps in fact_dependencies(data, content, facts).items():
                options += deps
                if not deps:
                    notes.append(f"{facts[fact]} ({fact}): no record value moves it near this design")
        return given_inputs(ekm, list(dict.fromkeys(options))), "; ".join(notes)
    if check_id.startswith(f"{CONNECTED}."):
        return _connection_inputs(check_id.removeprefix(f"{CONNECTED}."), ekm, data, content)
    return [], "not traced"


def _connection_inputs(part: str, ekm: EkmRecord, data: Mapping[str, Any], content: Content) -> tuple[list[str], str]:
    """A body not joined to the rest (ADR-0033): the values that move its gap to the nearest other part."""
    plan = build_plan(ekm, build(ekm, content.library))
    geometry = PlanGeometry.of(plan, JointGap.of(content.bases, ekm.project_basis).mm)
    body = next((b for b in geometry.bodies(geometry.candidates, exact=False).separate if part in b), None)
    if body is None:
        return [], f"{part} is not apart from the rest of this record: its gap is to another subsystem, not traced"
    fact = f"{part}.structure_gap_mm"
    deps = fact_dependencies(data, content, [fact])[fact]
    note = "" if deps else f"{fact}: no record value moves it near this design (a joint may be missing, not a value)"
    return given_inputs(ekm, deps), note


def given_inputs(ekm: EkmRecord, names: list[str]) -> list[str]:
    """The values a person sets behind ``names``: a derived value is replaced by its inputs, transitively. A value the
    system drives into the record keeps its system input as ``<system id>.<name>``."""
    out: list[str] = []
    todo, seen = list(names), set(names)
    while todo:
        name = todo.pop(0)
        p = ekm.parameters.get(name)
        if p is None or not p.inputs:
            out.append(name)
            continue
        for i in p.inputs:
            if i not in seen:
                seen.add(i)
                todo.append(i)
    return list(dict.fromkeys(out))


def _nudge(value: Any, unit: str) -> Any:
    if isinstance(value, bool):
        return None
    if isinstance(value, int) and not unit:
        return value + 1  # a count
    if isinstance(value, (int, float)):
        return value + max(abs(value) * RELATIVE_STEP, RELATIVE_STEP)
    if (
        isinstance(value, list)
        and value
        and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value)
    ):
        return [v + max(abs(v) * RELATIVE_STEP, RELATIVE_STEP) for v in value]
    return None
