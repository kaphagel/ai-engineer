"""Acceptance of a design against versioned rule sets (ADR-0028).

A rule set is IAIEP's machine-readable form of the acceptance rules of a standard, a company rule or a test set:
one TOML file per ``id@version``. Each rule checks one input against a limit, either a ``value`` with its unit or a
``factor`` times another input (``of``). Every input declares the sources it may come from (a geometry fact, a
record parameter or a simulation result); the record binds each input to one source and never holds the value.

Evaluation order per rule, stopping at the first step that decides:

1. ``applies_when``: a condition that is false gives ``not_applicable``; an unknown one gives ``inconclusive``.
2. Inputs: missing, from a source the rule set does not allow, or established for another design state (out of date):
   ``inconclusive``.
3. ``preconditions``: unknown or not met: ``inconclusive``.
4. The check: ``pass`` or ``fail``. ``>=`` and ``<=`` include the limit. Numbers are compared within the tolerance of
   their quantity, a numerical allowance (for example for a CAD value of 17.9999999 mm against 18 mm) that the
   platform caps, so it cannot loosen a limit; loosening a limit is a waiver.

A waiver is kept next to the verdict it concerns and never changes it. The overall result is never a pass without
an applicable rule. Licensed rule sets are not stored in the repository nor given to the AI assistant: only their
verdicts and clause references are (ADR-0028).
"""

import hashlib
import math
import tomllib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from iaiep.cad.facts import geometry_facts
from iaiep.cad.plan import Plan
from iaiep.checks import CheckResult, CheckStatus
from iaiep.ekm.model import EkmRecord, SourceKind, Waiver
from iaiep.units import convert

SCHEMA_VERSION = 1
PLATFORM_SETS = Path(__file__).parent / "data" / "acceptance"
CHECK_PREFIX = "acceptance"

type QuantityType = Literal["length", "dimensionless", "boolean", "enum"]
type Scalar = float | str | bool
NUMERIC: tuple[QuantityType, ...] = ("length", "dimensionless")
# The largest tolerance a rule set may give per quantity type, in the unit shown: numerical noise, not engineering.
MAX_TOLERANCE: dict[str, tuple[float, str]] = {"length": (1e-3, "mm"), "dimensionless": (1e-6, "")}


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)


class Quantity(_Model):
    unit: str
    tolerance: float = Field(gt=0)


class InputDef(_Model):
    type: QuantityType
    sources: list[SourceKind] = Field(alias="from", min_length=1)
    values: list[str] | None = None  # the allowed values of an enum


class Check(_Model):
    input: str
    op: Literal[">=", "<=", "==", "!=", "in"]
    value: Scalar | list[Scalar] | None = None
    unit: str | None = None
    factor: float | None = None
    of: str | None = None

    @model_validator(mode="after")
    def _limit(self) -> Self:
        if (self.value is None) == (self.factor is None):
            raise ValueError(f"check of {self.input}: give either value or factor with of")
        if (self.factor is None) != (self.of is None):
            raise ValueError(f"check of {self.input}: factor and of go together")
        if (self.op == "in") != isinstance(self.value, list):
            raise ValueError(f"check of {self.input}: 'in' needs a list of values, other operators one value")
        return self


class Rule(_Model):
    id: str = Field(pattern=r"^[A-Za-z0-9_.-]+$")
    title: str = Field(min_length=1)
    clause: str = Field(min_length=1)  # where the rule is in its source, without its text
    severity: Literal["error", "warning"]
    applies_when: dict[str, Scalar] = {}
    preconditions: dict[str, Scalar] = {}
    check: Check


class RuleSet(_Model):
    schema_version: int
    id: str = Field(pattern=r"^[A-Za-z0-9_.-]+$")
    version: str = Field(pattern=r"^[A-Za-z0-9_.-]+$")
    title: str = Field(min_length=1)
    status: Literal["current", "superseded", "draft"]
    synthetic: bool  # invented test data: never for design decisions or compliance claims
    approved: bool  # the rule set is approved as an acceptance criterion
    notice: str | None = None
    quantities: dict[str, Quantity] = {}
    inputs: dict[str, InputDef]
    rules: list[Rule] = Field(min_length=1)

    @property
    def ref(self) -> str:
        return f"{self.id}@{self.version}"

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        errors = [] if self.schema_version == SCHEMA_VERSION else [f"unsupported schema_version {self.schema_version}"]
        for kind in {i.type for i in self.inputs.values()} & set(NUMERIC):
            q = self.quantities.get(kind)
            if q is None:
                errors.append(f"quantity {kind}: give its unit and tolerance")
                continue
            cap, cap_unit = MAX_TOLERANCE[kind]
            tol = convert(q.tolerance, q.unit, cap_unit)
            if tol is None:
                errors.append(f"quantity {kind}: unit {q.unit!r} is not a {kind} unit")
            elif tol > cap:
                errors.append(f"quantity {kind}: tolerance {q.tolerance:g} {q.unit} is above {cap:g} {cap_unit}")
        ids = [r.id for r in self.rules]
        errors += [f"rule {i} is given twice" for i in sorted({i for i in ids if ids.count(i) > 1})]
        for r in self.rules:
            errors += [f"rule {r.id}: {e}" for e in self._rule_errors(r)]
        if errors:
            raise ValueError(f"rule set {self.ref}: " + "; ".join(errors))
        return self

    def _rule_errors(self, r: Rule) -> list[str]:
        c = r.check
        names = [*r.applies_when, *r.preconditions, c.input, *([c.of] if c.of else [])]
        unknown = [n for n in names if n not in self.inputs]
        if unknown:
            return [f"input {n} is not declared" for n in unknown]
        kind = self.inputs[c.input].type
        if kind not in NUMERIC:
            if c.op not in ("==", "!=", "in") or c.factor is not None or c.unit is not None:
                return [f"{c.input} is {kind}: only ==, != or in with plain values"]
            return []
        errors = []
        if c.of is not None and self.inputs[c.of].type != kind:
            errors.append(f"{c.of} must be a {kind} like {c.input}")
        limits = c.value if isinstance(c.value, list) else [] if c.value is None else [c.value]
        if any(isinstance(v, (bool, str)) for v in limits):
            errors.append(f"{c.input} is {kind}: its limit must be a number")
        if limits and kind == "length" and convert(1.0, c.unit, self.quantities[kind].unit) is None:
            errors.append(f"limit of {c.input} needs a length unit, not {c.unit!r}")
        return errors


class Case(_Model):
    """A test case of rule sets: inputs (in each input's quantity unit) and the expected verdict per rule ID."""

    id: str
    description: str
    use: list[str] = Field(min_length=1)
    inputs: dict[str, Scalar]
    expected: dict[str, CheckStatus]


@dataclass(frozen=True)
class Evidence:
    """The value of one rule input and where it came from; ``fingerprint`` is the design state it belongs to."""

    value: Scalar
    unit: str
    source: SourceKind
    fingerprint: str
    origin: str


@dataclass
class Inputs:
    evidence: dict[str, Evidence] = field(default_factory=dict)
    missing: dict[str, str] = field(default_factory=dict)  # input -> why there is no value


@dataclass(frozen=True)
class RuleResult:
    rule_set: RuleSet
    rule: Rule
    status: CheckStatus
    detail: str
    waivers: tuple[Waiver, ...] = ()

    @property
    def ref(self) -> str:
        return f"{self.rule_set.ref}/{self.rule.id}"


def find_rule_sets(directory: Path) -> dict[str, RuleSet]:
    """Every rule set in ``directory`` (``*.toml`` files with rules), by ``id@version``."""
    found: dict[str, RuleSet] = {}
    for path in sorted(directory.glob("*.toml")):
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        if "rules" in data:
            rs = RuleSet.model_validate(data)
            if rs.ref in found:
                raise ValueError(f"{path}: rule set {rs.ref} is given twice")
            found[rs.ref] = rs
    return found


def load_rule_sets(directories: Iterable[Path] = ()) -> dict[str, RuleSet]:
    """The platform's rule sets, then those of ``directories``; a later ``id@version`` replaces an earlier one."""
    found: dict[str, RuleSet] = {}
    for d in [PLATFORM_SETS, *directories]:
        found |= find_rule_sets(d)
    return found


def find_cases(path: Path) -> list[Case]:
    return [Case.model_validate(c) for c in tomllib.loads(path.read_text(encoding="utf-8"))["cases"]]


def resolve(refs: Sequence[str], available: Mapping[str, RuleSet]) -> list[RuleSet]:
    """The pinned rule sets: ``id@version`` exactly (a superseded version only this way), ``id`` its current one."""
    chosen = []
    for ref in refs:
        if "@" in ref:
            if ref not in available:
                raise ValueError(f"rule set {ref} not found")
            chosen.append(available[ref])
            continue
        current = [rs for rs in available.values() if rs.id == ref and rs.status == "current"]
        if len(current) != 1:
            raise ValueError(f"rule set {ref}: {len(current)} current versions, pin one as {ref}@VERSION")
        chosen.append(current[0])
    return chosen


def design_fingerprint(plan: Plan) -> str:
    """The design state that evidence must belong to: until revisions exist (ADR-0028), the plan's SHA-256."""
    return hashlib.sha256(plan.model_dump_json().encode("utf-8")).hexdigest()


def gather(ekm: EkmRecord, plan: Plan, fingerprint: str, simulation: Mapping[str, Evidence] | None = None) -> Inputs:
    """The value of every bound input from its source; geometry facts come from ``plan``."""
    out = Inputs()
    if ekm.acceptance is None:
        return out
    facts = geometry_facts(plan)
    for name, b in ekm.acceptance.inputs.items():
        if b.geometry is not None:
            fact = facts.get(b.geometry)
            if fact is None:
                out.missing[name] = f"geometry fact {b.geometry} not established"
            else:
                out.evidence[name] = Evidence(fact.value, fact.unit, "geometry", fingerprint, fact.origin)
        elif b.parameter is not None:
            p = ekm.parameters.get(b.parameter)
            if p is None or p.value is None or isinstance(p.value, list):
                out.missing[name] = f"record parameter {b.parameter} has no single value"
            else:
                origin = f"record parameter {b.parameter} ({p.status.value})"
                out.evidence[name] = Evidence(p.value, p.unit, "record", fingerprint, origin)
        elif b.simulation is not None:
            ev = (simulation or {}).get(b.simulation)
            if ev is None:
                out.missing[name] = f"no simulation result {b.simulation}"
            else:
                out.evidence[name] = ev
    return out


def evaluate(
    rule_sets: Sequence[RuleSet],
    inputs: Inputs,
    fingerprint: str,
    waivers: Sequence[Waiver] = (),
    today: date | None = None,
) -> list[RuleResult]:
    results = []
    for rs in rule_sets:
        for rule in rs.rules:
            status, detail = _rule(rs, rule, inputs, fingerprint)
            active = tuple(
                w
                for w in waivers
                if w.rule == f"{rs.ref}/{rule.id}"
                and w.design_revision == fingerprint
                and w.expires >= (today or date.today())
            )
            results.append(RuleResult(rs, rule, status, detail, active if status is CheckStatus.FAIL else ()))
    return results


def check_results(results: Sequence[RuleResult]) -> list[CheckResult]:
    """One check per rule, then the overall result ``acceptance``."""
    checks = [
        CheckResult(
            id=f"{CHECK_PREFIX}.{r.ref}",
            status=r.status,
            detail=f"{r.rule.title}: {r.detail}" + "".join(_waiver_text(w) for w in r.waivers),
            source=f"{r.rule_set.ref} clause {r.rule.clause}" + (" (FICTIONAL)" if r.rule_set.synthetic else ""),
            criterion_approved=r.rule_set.approved,
            severity=r.rule.severity,
        )
        for r in results
    ]
    return [*checks, summary(results)]


def summary(results: Sequence[RuleResult]) -> CheckResult:
    """Fail if an error rule fails; inconclusive if one is not established or no rule applies; else pass."""
    sets = list({r.rule_set.ref: r.rule_set for r in results}.values())
    applicable = [r for r in results if r.status is not CheckStatus.NOT_APPLICABLE]
    errors = [r for r in applicable if r.rule.severity == "error"]
    failed = [r.ref for r in errors if r.status is CheckStatus.FAIL]
    open_ = [r.ref for r in errors if r.status in (CheckStatus.INCONCLUSIVE, CheckStatus.NOT_RUN)]
    warnings = [r.ref for r in applicable if r.rule.severity == "warning" and r.status is CheckStatus.FAIL]
    if not applicable:
        status, detail = CheckStatus.INCONCLUSIVE, "no applicable rules"
    elif failed:
        status, detail = CheckStatus.FAIL, f"failed: {', '.join(failed)}"
    elif open_:
        status, detail = CheckStatus.INCONCLUSIVE, f"not established: {', '.join(open_)}"
    else:
        status, detail = CheckStatus.PASS, f"{len(applicable)} applicable rules hold"
    if failed and open_:
        detail += f"; not established: {', '.join(open_)}"
    if warnings:
        detail += f"; WARNINGS failed: {', '.join(warnings)}"
    superseded = [rs.ref for rs in sets if rs.status != "current"]
    if superseded:
        detail += f"; pinned versions not current: {', '.join(superseded)}"
    if any(rs.synthetic for rs in sets):
        detail += "; FICTIONAL rule sets: never for design decisions or compliance claims"
    return CheckResult(
        id=CHECK_PREFIX,
        status=status,
        detail=f"{', '.join(rs.ref for rs in sets) or 'no rule sets'}: {detail}",
        source="acceptance rule sets (ADR-0028)",
        criterion_approved=bool(sets) and all(rs.approved for rs in sets),
    )


def acceptance_checks(
    ekm: EkmRecord,
    plan: Plan,
    available: Mapping[str, RuleSet],
    simulation: Mapping[str, Evidence] | None = None,
) -> list[CheckResult]:
    """The record's pinned rule sets evaluated on its built design; none if the record pins none."""
    if ekm.acceptance is None:
        return []
    fingerprint = design_fingerprint(plan)
    inputs = gather(ekm, plan, fingerprint, simulation)
    rule_sets = resolve(ekm.acceptance.rule_sets, available)
    return check_results(evaluate(rule_sets, inputs, fingerprint, ekm.acceptance.waivers))


def run_case(case: Case, available: Mapping[str, RuleSet]) -> dict[str, CheckStatus]:
    """The verdict per rule ID of a test case; each input comes from its first allowed source, up to date."""
    rule_sets = resolve(case.use, available)
    inputs = Inputs()
    for name, value in case.inputs.items():
        declared = next(rs.inputs[name] for rs in rule_sets if name in rs.inputs)
        unit = next((rs.quantities[declared.type].unit for rs in rule_sets if declared.type in rs.quantities), "")
        inputs.evidence[name] = Evidence(value, unit, declared.sources[0], "case", f"test case {case.id}")
    return {r.rule.id: r.status for r in evaluate(rule_sets, inputs, "case")}


def _rule(rs: RuleSet, rule: Rule, inputs: Inputs, fingerprint: str) -> tuple[CheckStatus, str]:
    def value(name: str) -> tuple[Scalar | None, str]:
        return _value(rs, name, inputs, fingerprint)

    unknown = []
    for name, expected in rule.applies_when.items():
        v, why = value(name)
        if v is None:
            unknown.append(f"{name}: {why}")
        elif v != expected:
            return CheckStatus.NOT_APPLICABLE, f"applies when {name} = {expected}, it is {v}"
    if unknown:
        return CheckStatus.INCONCLUSIVE, "applicability unknown: " + "; ".join(unknown)

    c = rule.check
    values: dict[str, Scalar] = {}
    missing = []
    for name in [c.input, *([c.of] if c.of else [])]:
        v, why = value(name)
        if v is None:
            missing.append(f"{name}: {why}")
        else:
            values[name] = v
    if missing:
        return CheckStatus.INCONCLUSIVE, "input not established: " + "; ".join(missing)

    for name, expected in rule.preconditions.items():
        v, why = value(name)
        if v is None:
            return CheckStatus.INCONCLUSIVE, f"precondition {name} unknown: {why}"
        if v != expected:
            return CheckStatus.INCONCLUSIVE, f"precondition not met: {name} is {v}, needs {expected}"

    return _compare(rs, c, values)


def _value(rs: RuleSet, name: str, inputs: Inputs, fingerprint: str) -> tuple[Scalar | None, str]:
    """The input in its quantity's unit, or None and why it cannot be used."""
    declared = rs.inputs[name]
    ev = inputs.evidence.get(name)
    if ev is None:
        return None, inputs.missing.get(name, "not bound to a source in the record")
    if ev.source not in declared.sources:
        allowed = " or ".join(declared.sources)
        return None, f"comes from {ev.source} ({ev.origin}), but {rs.ref} requires {allowed}"
    if ev.fingerprint != fingerprint:
        return None, f"out of date: {ev.origin} belongs to another design state"
    if declared.type == "boolean":
        return (ev.value, "") if isinstance(ev.value, bool) else (None, f"{ev.value!r} is not true or false")
    if declared.type == "enum":
        if not isinstance(ev.value, str) or (declared.values is not None and ev.value not in declared.values):
            return None, f"{ev.value!r} is not one of {declared.values}"
        return ev.value, ""
    if isinstance(ev.value, (bool, str)) or not math.isfinite(ev.value):
        return None, f"{ev.value!r} is not a number"
    converted = convert(float(ev.value), ev.unit, rs.quantities[declared.type].unit)
    if converted is None:
        return None, f"unit {ev.unit!r} cannot be converted to {rs.quantities[declared.type].unit!r}"
    return converted, ""


def _compare(rs: RuleSet, c: Check, values: Mapping[str, Scalar]) -> tuple[CheckStatus, str]:
    x = values[c.input]
    kind = rs.inputs[c.input].type
    if kind not in NUMERIC:
        options = c.value if isinstance(c.value, list) else [c.value]
        ok = x in options if c.op == "in" else (x == c.value) == (c.op == "==")
        return _verdict(ok), f"{c.input} = {x} {c.op} {c.value}"
    q = rs.quantities[kind]
    unit = f" {q.unit}" if q.unit else ""
    if c.factor is not None and c.of is not None:
        limits = [c.factor * float(values[c.of])]
        shown = f"{c.factor:g} x {c.of} ({limits[0]:g}{unit})"
    else:
        raw = c.value if isinstance(c.value, list) else [c.value]
        limits = [_in_unit(float(v), c.unit, q.unit) for v in raw if isinstance(v, (int, float))]
        shown = f"[{', '.join(f'{v:g}' for v in limits)}]{unit}" if c.op == "in" else f"{limits[0]:g}{unit}"
    xf, tol = float(x), q.tolerance
    if c.op == ">=":
        ok = xf >= limits[0] - tol
    elif c.op == "<=":
        ok = xf <= limits[0] + tol
    elif c.op == "==":
        ok = abs(xf - limits[0]) <= tol
    elif c.op == "!=":
        ok = abs(xf - limits[0]) > tol
    else:
        ok = any(abs(xf - v) <= tol for v in limits)
    return _verdict(ok), f"{c.input} = {xf:g}{unit} {c.op} {shown}"


def _in_unit(value: float, unit: str | None, to: str) -> float:
    converted = convert(value, unit or "", to)
    if converted is None:  # the rule set's validation rules this out
        raise ValueError(f"unit {unit!r} cannot be converted to {to!r}")
    return converted


def _verdict(ok: bool) -> CheckStatus:
    return CheckStatus.PASS if ok else CheckStatus.FAIL


def _waiver_text(w: Waiver) -> str:
    return f"; WAIVER by {w.approved_by} until {w.expires} ({w.reason}): the verdict stands"
