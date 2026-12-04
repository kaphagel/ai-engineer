"""Experimental MCP server: read-only and what-if tools on the platform's records (ADR-0018; v4 §9.3).

    iaiep-mcp [--records DIR ...]

Runs over stdio, started by an MCP client on the same machine. The tools wrap the generic build without FreeCAD:
they compose a record with its pattern, derive its values with the rule packages and build the operation plan, so
their answers are the ones ``iaiep-build`` would give before the CAD worker runs. Nothing is written.

Only public data: a record is named by its file name in one of the record directories (default
``domains/esp/examples``), must be classified ``public``, and is built with the content its domain package registered
(no extra directories such as the confidential reference data). Library items that are not public are left out.

Version 0.x: tool inputs and outputs may change (noted in ADR-0018).
"""

import argparse
import difflib
import logging
import math
import re
import sys
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from iaiep.cad import plan_geometry as pg
from iaiep.cad.build import build
from iaiep.cad.cli import build_plan
from iaiep.cad.plan import Plan
from iaiep.ekm import design_basis
from iaiep.ekm.content import Content
from iaiep.ekm.model import EkmRecord, Status, derive, read_record
from iaiep.rules.engine import Evaluation, RuleError

SERVER_VERSION = "0.1.0"
DEFAULT_RECORDS = Path("domains/esp/examples")
RECORD_SUFFIXES = (".toml", ".json")
CHANGED_TOL_MM = 0.01
LISTED_MAX = 20
log = logging.getLogger("iaiep.mcp")


class Refused(ValueError):
    """The request is not allowed or names something that does not exist; nothing was built."""


@dataclass(frozen=True)
class Records:
    """The directories records may be read from."""

    directories: tuple[Path, ...]

    def names(self) -> list[str]:
        return sorted(p.name for d in self.directories for p in d.glob("*") if p.suffix in RECORD_SUFFIXES)

    def path(self, name: str) -> Path:
        """The record file ``name`` (a file name, not a path) in one of the directories."""
        if not name or Path(name).name != name or name.startswith("."):
            raise Refused(f"name a record by its file name, not a path: {name!r}")
        for d in self.directories:
            candidate = d / name
            if candidate.suffix in RECORD_SUFFIXES and candidate.is_file():
                return candidate
        close = difflib.get_close_matches(name, self.names(), n=3)
        raise Refused(f"no record {name!r}" + (f"; did you mean {', '.join(close)}?" if close else ""))


# --- loading ---------------------------------------------------------------------------------------------------


def _load(records: Records, name: str, changes: Mapping[str, Any] | None = None) -> tuple[dict[str, Any], Content]:
    """The record's data with ``changes`` applied to its given parameters or design-basis values, and its domain's
    public content."""
    data = read_record(records.path(name))
    if not _is_record(data):
        raise Refused(f"{name} is not an EKM record (it has neither elements nor a pattern)")
    classification = data.get("data_classification")
    if classification != "public":
        raise Refused(f"{name} is classified {classification!r}: this server serves public records only (ADR-0018)")
    content = Content.for_domain(str(data.get("domain", "")))
    content = replace(content, library={k: v for k, v in content.library.items() if v.data_classification == "public"})
    parameters = data.get("parameters", {})
    basis = design_basis.resolve(design_basis.in_effect(content.bases, data.get("project_basis", [])))
    for parameter, value in (changes or {}).items():
        if parameter in parameters:
            parameters[parameter]["value"] = value
        elif parameter in basis:  # a design-basis value (ADR-0019), overridden for this what-if only
            unit = basis[parameter][0].unit
            parameters[parameter] = {"value": value, "unit": unit, "status": "selected", "rationale": "what-if"}
        else:
            known = [*parameters, *basis]
            close = difflib.get_close_matches(parameter, known, n=3)
            hint = f"; did you mean {', '.join(close)}?" if close else ""
            raise Refused(f"{name} has no parameter or design-basis value {parameter!r}{hint}")
    return data, content


def _is_record(data: Mapping[str, Any]) -> bool:
    return bool(data.get("elements") or data.get("pattern"))


def _derive(data: dict[str, Any], content: Content) -> tuple[EkmRecord, Evaluation]:
    return derive(content.compose(data), content.packages)


def _plan(ekm: EkmRecord, content: Content) -> Plan:
    return build_plan(ekm, build(ekm, content.library))


def _failed_rules(evaluation: Evaluation) -> list[dict[str, str]]:
    return [{"rule": c.rule, "package": c.package, "description": c.description} for c in evaluation.failed_constraints]


def _invalid(exc: Exception) -> str:
    return " ".join(str(exc).split())


# --- tools -----------------------------------------------------------------------------------------------------


def list_content(records: Records) -> dict[str, Any]:
    """The public records, and the patterns, rule packages, library items and designation policies of their
    domains."""
    listed, domains = [], set()
    for name in records.names():
        data = read_record(records.path(name))
        if not _is_record(data) or data.get("data_classification") != "public":
            continue
        domain = str(data.get("domain", ""))
        domains.add(domain)
        listed.append({"name": name, "id": data.get("id"), "domain": domain, "pattern": data.get("pattern")})
    out: dict[str, Any] = {"server_version": SERVER_VERSION, "records": listed, "domains": {}}
    for domain in sorted(domains):
        c = Content.for_domain(domain)
        out["domains"][domain] = {
            "patterns": [{"id": p.id, "version": p.version, "description": p.description} for p in c.patterns.values()],
            "rule_packages": [
                {
                    "id": p.id,
                    "version": p.version,
                    "sub_assembly": p.sub_assembly,
                    "rules": len(p.rules),
                    "unapproved_rules": sum(not r.approved for r in p.rules),
                }
                for p in c.packages.values()
            ],
            "library": [
                {"id": i.id, "revision": i.revision, "mounting": i.mounting, "approved": i.approved}
                for i in c.library.values()
                if i.data_classification == "public"
            ],
            "designation_policies": [{"id": p.id, "status": p.status} for p in c.policies.values()],
        }
    return out


def validate_record(records: Records, name: str, changes: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Compose, derive and build the plan. ``ok`` is false when the design is invalid (``error``) or a rule
    constraint fails; values only assumed and rules not approved are listed, as the build report would."""
    data, content = _load(records, name, changes)
    try:
        ekm, evaluation = _derive(data, content)
        plan = _plan(ekm, content)
    except (ValueError, ValidationError, RuleError) as exc:
        return {"record": name, "ok": False, "error": _invalid(exc)}
    used = {r.ref for p in ekm.rule_packages for r in content.packages[p].rules if not r.approved}
    failed = _failed_rules(evaluation)
    return {
        "record": name,
        "ok": not failed,
        "error": None,
        "failed_rules": failed,
        "assumed_values": {n: p.source for n, p in ekm.parameters.items() if p.status is Status.ASSUMED},
        "unapproved_rules": sorted(used),
        "structural_sizing": {
            "status": "not_sized",
            "detail": "Plate thicknesses, rolled profiles, stiffeners and support/bracing selections are inputs; "
            "there is no approved strength-sizing rule.",
        },
        "parts": len(plan.parts),
        "sub_assemblies": len(plan.assemblies),
    }


def explain_value(records: Records, name: str, parameter: str) -> dict[str, Any]:
    """Where a value comes from (given with a source, or derived by a rule from inputs) and what uses it."""
    data, content = _load(records, name)
    try:
        ekm, _ = _derive(data, content)
    except (ValueError, ValidationError, RuleError) as exc:
        return {"record": name, "parameter": parameter, "error": _invalid(exc)}
    p = ekm.parameters.get(parameter)
    if p is None:
        close = difflib.get_close_matches(parameter, list(ekm.parameters), n=3)
        raise Refused(f"{name} has no value {parameter!r}" + (f"; did you mean {', '.join(close)}?" if close else ""))
    out: dict[str, Any] = {
        "record": name,
        "parameter": parameter,
        "value": p.value,
        "unit": p.unit,
        "status": str(p.status),
        "source": p.source,
        "rationale": p.rationale,
    }
    if p.rule:
        rule = next(r for pk in content.packages.values() for r in pk.rules if r.ref == p.rule)
        out["derived_by"] = {
            "rule": p.rule,
            "package": p.package,
            "description": rule.description,
            "expression": rule.expression or rule.equation,
            "approved": rule.approved,
            "source": rule.source,
            "inputs": {i: ekm.parameters[i].value for i in p.inputs if i in ekm.parameters},
        }
    pattern = re.compile(rf"(?<![\w.]){re.escape(parameter)}(?![\w])")
    out["used_by"] = {
        "values": sorted(n for n, q in ekm.parameters.items() if parameter in q.inputs),
        "elements": sorted(e.id for e in ekm.elements if _mentions(e.args, pattern) or _mentions(e.each, pattern)),
        "components": sorted(c.id for c in ekm.components if _mentions(c.placement.model_dump(), pattern)),
        "drawing": bool(ekm.drawing_layout and _mentions(ekm.drawing_layout.model_dump(), pattern)),
    }
    return out


def plan_summary(records: Records, name: str, changes: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """The plan in figures: parts and masses by role, sub-assemblies and overall size; with ``changes`` applied to
    given parameters or design-basis values, a what-if."""
    data, content = _load(records, name, changes)
    try:
        ekm, evaluation = _derive(data, content)
        plan = _plan(ekm, content)
    except (ValueError, ValidationError, RuleError) as exc:
        return {"record": name, "changes": dict(changes or {}), "ok": False, "error": _invalid(exc)}
    return {"record": name, "changes": dict(changes or {}), "ok": True, **_figures(plan, evaluation)}


def compare_variant(records: Records, name: str, changes: Mapping[str, Any]) -> dict[str, Any]:
    """The record as it is against the record with ``changes``: parts added, removed and changed, masses, and the
    rules that fail. A variant the builder refuses is reported with the reason."""
    if not changes:
        raise Refused("give at least one changed parameter")
    base_data, content = _load(records, name)
    base_ekm, base_eval = _derive(base_data, content)
    base = _plan(base_ekm, content)
    data, _ = _load(records, name, changes)
    out: dict[str, Any] = {"record": name, "changes": dict(changes), "base": _figures(base, base_eval)}
    try:
        ekm, evaluation = _derive(data, content)
        variant = _plan(ekm, content)
    except (ValueError, ValidationError, RuleError) as exc:
        return {**out, "ok": False, "error": _invalid(exc)}
    a = {p.name: p for p in base.parts}
    b = {p.name: p for p in variant.parts}
    changed = sorted(
        n
        for n in a.keys() & b.keys()
        if max(abs(x - y) for x, y in zip(pg.box(a[n]), pg.box(b[n]), strict=True)) > CHANGED_TOL_MM
        or not math.isclose(pg.volume(a[n], base.cuts), pg.volume(b[n], variant.cuts), rel_tol=1e-9)
    )
    figures = _figures(variant, evaluation)
    return {
        **out,
        "ok": not figures["failed_rules"],
        "variant": figures,
        "parts_added": _listed(sorted(b.keys() - a.keys())),
        "parts_removed": _listed(sorted(a.keys() - b.keys())),
        "parts_changed": _listed(changed),
        "mass_difference_kg": round(figures["mass_kg"] - out["base"]["mass_kg"], 1),
    }


def _figures(plan: Plan, evaluation: Evaluation) -> dict[str, Any]:
    roles = Counter(p.role for p in plan.parts)
    mass: dict[str, float] = {}
    for p in plan.parts:
        mass[p.role] = mass.get(p.role, 0.0) + pg.mass_kg(p, plan.cuts)
    boxes = [pg.box(p) for p in plan.parts]
    size = [round(max(b[i + 3] for b in boxes) - min(b[i] for b in boxes), 1) for i in range(3)] if boxes else []
    return {
        "parts": len(plan.parts),
        "parts_by_role": dict(sorted(roles.items())),
        "mass_kg": round(sum(mass.values()), 1),
        "mass_by_role_kg": {r: round(m, 1) for r, m in sorted(mass.items())},
        "structural_sizing": {
            "status": "not_sized",
            "detail": "Plate thicknesses, rolled profiles, stiffeners and support/bracing selections are inputs; "
            "there is no approved strength-sizing rule.",
        },
        "sub_assemblies": [
            {
                "id": a.id,
                "description": a.description,
                "parent": a.parent,
                "parts": sum(p.assembly == a.id for p in plan.parts),
            }
            for a in plan.assemblies
        ],
        "overall_size_mm": size,
        "failed_rules": _failed_rules(evaluation),
    }


def _listed(names: Sequence[str]) -> dict[str, Any]:
    return {"count": len(names), "names": list(names[:LISTED_MAX])}


def _mentions(value: Any, pattern: re.Pattern[str]) -> bool:
    if isinstance(value, str):
        return bool(pattern.search(value))
    if isinstance(value, Mapping):
        return any(_mentions(v, pattern) for v in value.values())
    if isinstance(value, list | tuple):
        return any(_mentions(v, pattern) for v in value)
    return False


# --- MCP layer -----------------------------------------------------------------------------------------------------


def create_server(records: Records) -> Any:
    """The MCP server with the read-only tools of ADR-0018."""
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
    from mcp.types import ToolAnnotations

    def answer(tool: Callable[..., dict[str, Any]], *args: Any) -> dict[str, Any]:
        """A refusal reaches the client with its reason (any other exception is a crash, reported generically)."""
        try:
            return tool(*args)
        except Refused as exc:
            raise ToolError(str(exc)) from exc

    server = MCPServer(
        name="iaiep",
        version=SERVER_VERSION,
        instructions=(
            "IAIEP engineering platform, experimental read-only server (ADR-0018). Records are named by file name "
            "(list_content). Answers come from the platform's rules and plan builder, not from estimates; report them "
            "as given, including failed rules, assumed values and unapproved rules. Changes are what-ifs only: "
            "nothing is saved."
        ),
    )
    read_only = ToolAnnotations(
        read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
    )

    @server.tool(annotations=read_only)
    def iaiep_list_content() -> dict[str, Any]:
        """The public records (by file name), and the patterns, rule packages, library items and designation
        policies of their domains, with versions and approval state."""
        return answer(list_content, records)

    @server.tool(annotations=read_only)
    def iaiep_validate_record(record: str, changes: dict[str, Any] | None = None) -> dict[str, Any]:
        """Build a record's plan (without CAD) and report whether it is valid: the builder's error, failed rule
        constraints, values that are only assumed and rules not approved. ``changes`` sets given parameters or
        design-basis values (what-if; nothing is saved)."""
        return answer(validate_record, records, record, changes)

    @server.tool(annotations=read_only)
    def iaiep_explain_value(record: str, parameter: str) -> dict[str, Any]:
        """Where a value of a record comes from (given with a source, or derived by a rule from inputs, with the
        rule's expression and approval) and which values, elements, components and drawing items use it."""
        return answer(explain_value, records, record, parameter)

    @server.tool(annotations=read_only)
    def iaiep_plan_summary(record: str, changes: dict[str, Any] | None = None) -> dict[str, Any]:
        """A record's plan in figures: parts and masses by role, sub-assemblies, overall size and failed rules.
        ``changes`` sets given parameters or design-basis values (what-if; nothing is saved)."""
        return answer(plan_summary, records, record, changes)

    @server.tool(annotations=read_only)
    def iaiep_compare_variant(record: str, changes: dict[str, Any]) -> dict[str, Any]:
        """Compare a record with a variant of it (``changes`` sets given parameters or design-basis values): parts
        added, removed and changed, mass difference, failed rules, or why the builder refuses the variant. Nothing is
        saved."""
        return answer(compare_variant, records, record, changes)

    return server


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="iaiep-mcp", description="Experimental read-only MCP server (ADR-0018).")
    parser.add_argument("--records", type=Path, action="append", default=[], help="directory of public records")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(levelname)s %(name)s: %(message)s")
    directories = tuple(args.records or [DEFAULT_RECORDS])
    missing = [d for d in directories if not d.is_dir()]
    if missing:
        print(f"iaiep-mcp: record directory not found: {', '.join(map(str, missing))}", file=sys.stderr)
        return 2
    log.info("serving public records from %s", ", ".join(map(str, directories)))
    create_server(Records(directories)).run("stdio")
    return 0
