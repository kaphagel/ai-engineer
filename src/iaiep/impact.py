"""Impact of a change on connected parts (ADR-0030; v4 §7.2).

Parts of a system are connected through the values their interfaces constrain, the values the system drives into
them and the rules that derive one value of a part from others. When values change, the analysis compares the system
before and after and reports:

- **must change:** every interface constraint the change breaks (it held before and fails now), with the values that
  could restore it: at least one of them has to change. The engineer chooses which. The parts' values are listed by
  part; a system rule (a value of the system record, such as a clearance) is listed apart, because changing the rule
  is also a way out, but a deliberate one.
- **failing in the parts themselves:** a part's own error checks (its rules, catalogue selections, acceptance rules)
  that the change makes fail, each with the part values that could fix it (traced by the caller,
  ``iaiep.cad.dependencies``); those values count as values that must change, so the chain continues from them.
- **may be affected:** part values a person sets that are connected further along the chain to those that must
  change, with the path that connects them. Interfaces connect both ways; a rule derivation or a system drive only
  from its inputs to its output (changing one input does not change the rule's other inputs). Derived values are
  passed through, not listed: the rules recompute them. The chain runs through part values only: a system rule ties
  many parts together, so going through it would mark every part. They are candidates for review, not declared
  invalid (v4 §7.2: impact analysis proposes affected work; the responsible engineer decides).

Applied again after the engineer's follow-on changes, the analysis walks the chain one step further, until every
interface holds. It knows no equipment: the links come from the system record.
"""

from collections import deque
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict

from iaiep.cad.system import SystemResult, interface_env
from iaiep.rules.expressions import ExpressionError, Value, evaluate, parse


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


@dataclass(frozen=True)
class Link:
    """Values tied together by one constraint (both ways) or derivation (from ``sources`` to ``targets``)."""

    via: str  # for example "interface bracket-screws" or "screws: rule r@1"
    expression: str | None  # the constraint, if it is one
    sources: frozenset[str]
    targets: frozenset[str]


class BrokenConstraint(_Model):
    interface: str
    constraint: str
    values: dict[str, str]  # name -> value after the change
    change_one_of: list[str]  # values that could restore it (not changed yet)


class PartCheck(_Model):
    check: str  # "<subsystem>.<check id>"
    detail: str
    change_one_of: list[str] = []  # "<subsystem>.<name>", not changed yet
    inputs: list[str] = []  # every traced value, changed or not
    note: str = ""  # what could not be traced


class Affected(_Model):
    name: str
    part: str
    path: list[str]  # from a value that must change, through the links, to this one


class SuggestedChange(_Model):
    target: str
    value: Any
    unit: str | None = None
    reason: str


class Suggestion(_Model):
    """Follow-on changes that would complete a change set (ADR-0031). Offered, never applied: the engineer reviews
    them like any other change."""

    operations: list[SuggestedChange]
    closed: bool  # with these, every interface and part check holds
    open: list[str]  # what the suggestion could not fix, for the engineer


class Impact(_Model):
    changed: dict[str, list[str]]  # name -> [before, after]
    broken: list[BrokenConstraint]
    already_broken: list[str]  # constraints that failed before the change too
    must_change: dict[str, list[str]]  # part -> its values among the broken constraints' options
    rule_options: list[str]  # system rules among those options
    may_be_affected: list[Affected]
    part_checks: list[PartCheck] = []

    @property
    def closed(self) -> bool:
        """Nothing broken: the change set is complete as far as the interfaces and the parts' checks can tell."""
        return not self.broken and not self.already_broken and not self.part_checks


def part_of(name: str, system: str) -> str:
    return name.split(".", 1)[0] if "." in name else f"{system} (system rule)"


def qualified_values(result: SystemResult) -> dict[str, Value]:
    """Every value of the system and of its parts, the parts' as ``<subsystem>.<name>``."""
    values: dict[str, Value] = dict(result.system.values())
    for sid, sub in result.subsystems.items():
        values |= {f"{sid}.{n}": v for n, v in sub.ekm.values().items()}
    return values


def links(result: SystemResult) -> list[Link]:
    out = []
    for interface in result.system.interfaces:
        for c in interface.constraints:
            names = frozenset(parse(c).names)
            out.append(Link(f"interface {interface.id}", c, names, names))
    for sid, sub in result.subsystems.items():
        for name, p in sub.ekm.parameters.items():
            if not p.inputs:
                continue
            # A driven value's inputs are the system's (``<system id>.<name>``), a derived value's its own record's.
            sources = [i.split(".", 1)[1] if i.startswith(f"{result.system.id}.") else f"{sid}.{i}" for i in p.inputs]
            out.append(Link(f"{sid}: {p.rule}", None, frozenset(sources), frozenset([f"{sid}.{name}"])))
    return out


def analyse(before: SystemResult, after: SystemResult, part_checks: Sequence[PartCheck] = ()) -> Impact:
    old, new = qualified_values(before), qualified_values(after)
    changed = {
        n: [_show(old.get(n)), _show(new.get(n))] for n in sorted(old.keys() | new.keys()) if old.get(n) != new.get(n)
    }
    broken: list[BrokenConstraint] = []
    already: list[str] = []
    for interface in after.system.interfaces:
        env_before = interface_env(interface, before.system.values(), before.subsystems)
        env_after = interface_env(interface, after.system.values(), after.subsystems)
        for c in interface.constraints:
            if _holds(c, env_after):
                continue
            if not _holds(c, env_before):
                already.append(f"{interface.id}: {c}")
                continue
            names = sorted(parse(c).names)
            broken.append(
                BrokenConstraint(
                    interface=interface.id,
                    constraint=c,
                    values={n: _show(env_after.get(n)) for n in names},
                    change_one_of=[n for n in names if n not in changed],
                )
            )
    system = after.system.id
    part_checks = [
        c.model_copy(update={"change_one_of": [n for n in c.change_one_of if n not in changed]}) for c in part_checks
    ]
    options = list(
        dict.fromkeys(
            [*(n for b in broken for n in b.change_one_of), *(n for c in part_checks for n in c.change_one_of)]
        )
    )
    starts = [n for n in options if "." in n]
    must: dict[str, list[str]] = {}
    for n in starts:
        must.setdefault(part_of(n, system), []).append(n)
    return Impact(
        changed=changed,
        broken=broken,
        already_broken=already,
        must_change=must,
        rule_options=[n for n in options if "." not in n],
        part_checks=list(part_checks),
        may_be_affected=_downstream(starts, links(after), set(changed) | set(starts), system, _derived(after)),
    )


def markdown(impact: Impact) -> list[str]:
    lines = ["## Connected parts (impact analysis, ADR-0030)", ""]
    if impact.closed:
        return [*lines, "Every interface holds: no connected part needs to change.", ""]
    for b in impact.broken:
        shown = ", ".join(f"{n} = {v}" for n, v in b.values.items())
        lines.append(f"- **Broken:** {b.interface}: `{b.constraint}` ({shown})")
        lines.append(f"  - change at least one of: {', '.join(b.change_one_of) or 'nothing left: revise the change'}")
    lines += [f"- Already broken before this change: {c}" for c in impact.already_broken]
    if impact.part_checks:
        lines += ["", "**Failing in the parts themselves** (a fix may change further parts):", ""]
        for c in impact.part_checks:
            lines.append(f"- {c.check}: {c.detail}")
            if c.change_one_of:
                lines.append(f"  - change at least one of: {', '.join(c.change_one_of)}")
            if c.note:
                lines.append(f"  - not traced: {c.note}")
    if impact.must_change:
        lines += [
            "",
            "**Parts that must change** (at least one value of each broken interface; the engineer chooses):",
            "",
        ]
        lines += [f"- {part}: {', '.join(names)}" for part, names in impact.must_change.items()]
    if impact.rule_options:
        lines += ["", f"Or, deliberately, the system rule: {', '.join(impact.rule_options)}"]
    if impact.may_be_affected:
        lines += ["", "**May be affected further along the chain** (review; not declared invalid):", ""]
        lines += [f"- {a.part}: {a.name} (via {' -> '.join(a.path)})" for a in impact.may_be_affected]
    return [*lines, ""]


def suggestion_markdown(s: Suggestion) -> list[str]:
    state = "completes the change set" if s.closed else "does NOT complete the change set"
    lines = [
        "## Suggested follow-on changes (ADR-0031; review, never applied automatically)",
        "",
        f"This suggestion {state}.",
        "",
    ]
    lines += [f"- `{o.target}` = {_show(o.value)}{' ' + o.unit if o.unit else ''}: {o.reason}" for o in s.operations]
    if s.open:
        lines += ["", "Left to the engineer:", ""]
        lines += [f"- {o}" for o in s.open]
    return [*lines, ""]


def _derived(result: SystemResult) -> set[str]:
    return {f"{sid}.{n}" for sid, s in result.subsystems.items() for n, p in s.ekm.parameters.items() if p.inputs}


def _downstream(
    starts: Sequence[str], all_links: Sequence[Link], seen: set[str], system: str, derived: set[str]
) -> list[Affected]:
    """Breadth first from the values that must change, along their links, to the values a person sets."""
    queue = deque((s, [s]) for s in dict.fromkeys(starts))
    found: list[Affected] = []
    while queue:
        name, path = queue.popleft()
        for link in all_links:
            if name not in link.sources:
                continue
            for other in sorted(n for n in link.targets - seen if "." in n):
                seen.add(other)
                step = [*path, f"[{link.via}]", other]
                if other not in derived:
                    found.append(Affected(name=other, part=part_of(other, system), path=step))
                queue.append((other, step))
    return found


def _holds(constraint: str, env: Mapping[str, Value]) -> bool:
    try:
        return bool(evaluate(constraint, env))
    except ExpressionError:
        return False


def _show(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:g}"
    return "-" if value is None else str(value)
