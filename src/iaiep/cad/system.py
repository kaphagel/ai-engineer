"""Systems of records (ADR-0020): a system record connects subsystem records through the values it drives into them
and the interfaces it checks between them. No equipment knowledge.

    iaiep-system SYSTEM.toml --out DIR [--build [--drawings]] [--library DIR] [--rules DIR] [--policies DIR]
                 [--patterns DIR] [--design-basis DIR]

The system record is an EKM record with ``subsystems`` and ``interfaces``; its own values come from its parameters,
the design basis and its rule packages. For each subsystem the driven values replace the subsystem record's own
values of the same name (reported, never silent), and the subsystem is composed and derived as ``iaiep-build`` would.
Each interface constraint is then evaluated on the system's values and the subsystems' final values (after their own
rules), so an interface also catches a subsystem that does not follow the system.

Writes ``records/<subsystem>.json`` (the subsystem record with the driven values, buildable by ``iaiep-build``),
``system.json`` and ``system.md``; with ``--build`` it builds every subsystem into ``<subsystem>/``. When the
subsystems have placements, it also writes the system's general arrangement plan (``arrangement/plan.json``,
ADR-0022), and with ``--build`` builds it: one model of the whole system and its general arrangement drawing, checked
with the generic model checks (``arrangement.*``).
Exit code: 0 all checks passed, 1 a check or a subsystem build failed, 2 the system could not be resolved.
"""

import argparse
import copy
import json
import sys
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from iaiep.cad import cli as build_cli
from iaiep.cad.arrangement import arrangement_plan
from iaiep.cad.checks import designation_check, run_checks
from iaiep.cad.connectivity import CHECK as CONNECTED
from iaiep.cad.connectivity import JointGap, PlanGeometry, connectivity_checks, worker_request
from iaiep.cad.plan import Plan
from iaiep.cad.register import drawing_register, register_markdown
from iaiep.cad.worker import WorkerError, WorkerSettings, run_job
from iaiep.checks import CheckResult, CheckStatus
from iaiep.ekm.content import Content
from iaiep.ekm.model import (
    EXPRESSION_PREFIX,
    EkmRecord,
    Interface,
    Status,
    Subsystem,
    derive,
    read_record,
    resolve_args,
)
from iaiep.rules.engine import Evaluation, RuleError
from iaiep.rules.expressions import ExpressionError, Value, evaluate, parse

CLASSIFICATIONS = ("public", "internal", "confidential", "restricted")
SOURCE = "system interface"


@dataclass(frozen=True)
class Driven:
    name: str
    value: Value
    expression: str | None
    replaced: Value | None  # the subsystem record's own value, if the system changed it


@dataclass
class SubsystemResult:
    subsystem: Subsystem
    path: Path
    data: dict[str, Any]  # the subsystem record with the driven values (as written; buildable)
    ekm: EkmRecord  # composed and derived
    evaluation: Evaluation
    driven: list[Driven]
    content: Content


@dataclass
class SystemResult:
    system: EkmRecord
    evaluation: Evaluation
    subsystems: dict[str, SubsystemResult]
    checks: list[CheckResult] = field(default_factory=list)


def resolve_system(path: Path, extra: Mapping[str, Iterable[Path]] | None = None) -> SystemResult:
    """The system record with its values, every subsystem with the driven values, and the interface checks."""
    contents: dict[str, Content] = {}

    def content(domain: str) -> Content:
        if domain not in contents:
            contents[domain] = Content.for_domain(domain, extra)
        return contents[domain]

    return resolve_system_data(read_record(path), system_records(path), content, path.parent)


def system_records(path: Path) -> dict[str, dict[str, Any]]:
    """The subsystem records of a system record file, by subsystem ID, as read (before any value is driven)."""
    data = read_record(path)
    return {str(s["id"]): read_record(path.parent / str(s["record"])) for s in data.get("subsystems", [])}


def resolve_system_data(
    data: Mapping[str, Any],
    records: Mapping[str, Mapping[str, Any]],
    content: Callable[[str], Content],
    base: Path = Path(),
) -> SystemResult:
    """As ``resolve_system``, from the system record's data and its subsystem records' data by subsystem ID (for
    example a revision, ADR-0030). ``content`` gives the content of a domain. The data given is not changed."""
    data = copy.deepcopy(dict(data))
    system_content = content(str(data.get("domain", "")))
    system, evaluation = derive(system_content.compose(data), system_content.packages)
    if not system.subsystems:
        raise ValueError(f"{system.id}: not a system record (it has no subsystems)")
    values = system.values()
    rank = CLASSIFICATIONS.index(system.data_classification)

    subsystems: dict[str, SubsystemResult] = {}
    for sub in system.subsystems:
        if sub.id not in records:
            raise ValueError(f"subsystem {sub.id}: no record given")
        sub_data = copy.deepcopy(dict(records[sub.id]))
        if CLASSIFICATIONS.index(str(sub_data.get("data_classification", "restricted"))) > rank:
            raise ValueError(
                f"subsystem {sub.id} ({sub.record}) is classified {sub_data.get('data_classification')!r}, "
                f"above the system's {system.data_classification!r}"
            )
        driven = _drive(system, sub, sub_data, values)
        c = content(str(sub_data.get("domain", "")))
        try:
            ekm, sub_evaluation = derive(c.compose(sub_data), c.packages)
        except (ValueError, ValidationError) as exc:
            raise ValueError(f"subsystem {sub.id} ({sub.record}): {exc}") from exc
        subsystems[sub.id] = SubsystemResult(sub, base / sub.record, sub_data, ekm, sub_evaluation, driven, c)

    result = SystemResult(system, evaluation, subsystems)
    result.checks = [
        *_system_constraints(evaluation),
        *[c for s in subsystems.values() for c in _subsystem_constraints(s)],
        *[c for i in system.interfaces for c in interface_checks(i, values, subsystems)],
        designation_check(system, system_content.policies),
    ]
    return result


def _drive(system: EkmRecord, sub: Subsystem, data: dict[str, Any], values: dict[str, Value]) -> list[Driven]:
    """Set the driven values in the subsystem record's data (in place)."""
    params: dict[str, Any] = data.setdefault("parameters", {})
    driven = []
    for name, spec in sub.drives.items():
        try:
            value = resolve_args(spec, values)
        except ExpressionError as exc:
            raise ValueError(f"subsystem {sub.id}: drives {name}: {exc}") from exc
        expression = spec[len(EXPRESSION_PREFIX) :] if isinstance(spec, str) and spec.startswith("=") else None
        inputs = sorted(parse(expression).names) if expression else []
        own = params.get(name)
        unit = own.get("unit", "") if own else ""
        if not unit and len(inputs) == 1 and inputs[0] in system.parameters:
            unit = system.parameters[inputs[0]].unit
        params[name] = {
            "value": value,
            "unit": unit,
            "status": Status.DERIVED.value,
            "rule": f"system {system.id}: drives {sub.id}.{name}" + (f" = {expression}" if expression else ""),
            "inputs": [f"{system.id}.{n}" for n in inputs],
        }
        replaced = own.get("value") if own and own.get("value") != value else None
        driven.append(Driven(name, value, expression, replaced))
    return driven


def interface_env(
    interface: Interface, values: Mapping[str, Value], subsystems: Mapping[str, SubsystemResult]
) -> dict[str, Value]:
    """The names an interface constraint can use: the system's values and ``<subsystem>.<value>`` of its parts."""
    env: dict[str, Value] = dict(values)
    for sid in interface.between:
        env |= {f"{sid}.{n}": v for n, v in subsystems[sid].ekm.values().items()}
    return env


def interface_checks(
    interface: Interface, values: Mapping[str, Value], subsystems: Mapping[str, SubsystemResult]
) -> list[CheckResult]:
    """Each constraint of the interface on the system's values and the subsystems' final values."""
    env = interface_env(interface, values, subsystems)
    checks = []
    for n, constraint in enumerate(interface.constraints, start=1):
        check_id = f"interface.{interface.id}.{n}"
        try:
            ok = bool(evaluate(constraint, env))
        except ExpressionError as exc:
            checks.append(CheckResult(id=check_id, status=CheckStatus.FAIL, detail=str(exc), source=SOURCE))
            continue
        shown = ", ".join(f"{name} = {_show(env[name])}" for name in sorted(parse(constraint).names))
        detail = f"{constraint} ({shown})"
        status = CheckStatus.PASS if ok else CheckStatus.FAIL
        if ok and not interface.approved:
            detail += f"; interface NOT APPROVED (source: {interface.source})"
        checks.append(
            CheckResult(id=check_id, status=status, detail=detail, source=SOURCE, criterion_approved=interface.approved)
        )
    return checks


def _system_constraints(evaluation: Evaluation) -> list[CheckResult]:
    return [
        CheckResult(
            id=f"rule.{c.rule}",
            status=CheckStatus.PASS if c.passed else CheckStatus.FAIL,
            detail=c.detail,
            source=c.package,
            criterion_approved=c.approved,
        )
        for c in evaluation.constraints
    ]


def _subsystem_constraints(sub: SubsystemResult) -> list[CheckResult]:
    """A subsystem's own rule constraints, failed ones only (its build reports them all)."""
    return [
        CheckResult(id=f"{sub.subsystem.id}.rule.{c.rule}", status=CheckStatus.FAIL, detail=c.detail, source=c.package)
        for c in sub.evaluation.failed_constraints
    ]


def _show(value: Value) -> str:
    return f"{value:.6g}" if isinstance(value, float) else str(value)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="iaiep-system", description="Resolve a system record and its interfaces.")
    parser.add_argument("system", type=Path, help="system record (TOML or JSON)")
    parser.add_argument("--out", type=Path, required=True, help="output directory")
    parser.add_argument("--build", action="store_true", help="build every subsystem with iaiep-build (FreeCAD)")
    parser.add_argument("--drawings", action="store_true", help="with --build: also make the drawings and their PDFs")
    for kind in ("rules", "library", "policies", "patterns", "design-basis"):
        parser.add_argument(f"--{kind}", type=Path, action="append", default=[], help=f"extra directory ({kind})")
    parser.add_argument("--store", type=Path, help="revision store (default: $IAIEP_STORE or store/)")
    args = parser.parse_args(argv)
    extra = {
        "rules": args.rules,
        "library": args.library,
        "policies": args.policies,
        "patterns": args.patterns,
        "design_basis": args.design_basis,
    }
    try:
        from iaiep import authority  # it builds on this module

        root = authority.store_root(args.store)
        content_for = build_cli._content_for({k: list(v) for k, v in extra.items()})
        inputs = [read_record(args.system), *system_records(args.system).values()]
        verdicts = [authority.check(d, root, content_for) for d in inputs]
        if not all([authority.report(verdicts[0]), *(authority.report(v) for v in verdicts[1:] if not v.allowed)]):
            return 2
        result = resolve_system(args.system, extra)
    except (OSError, ValueError, ValidationError, RuleError) as exc:
        print(f"Invalid system: {exc}", file=sys.stderr)
        return 2

    arrangement: tuple[EkmRecord, Plan] | None = None
    if any(s.placement is not None for s in result.system.subsystems):
        try:
            arrangement = arrangement_plan(
                result.system, {sid: (s.ekm, s.content) for sid, s in result.subsystems.items()}
            )
            joint = JointGap.of(Content.for_domain(result.system.domain, extra).bases, result.system.project_basis)
        except (ValueError, ValidationError) as exc:
            print(f"Invalid arrangement: {exc}", file=sys.stderr)
            return 2

    records = args.out / "records"
    records.mkdir(parents=True, exist_ok=True)
    for sid, sub in result.subsystems.items():
        (records / f"{sid}.json").write_text(json.dumps(sub.data, indent=2), encoding="utf-8")
    arrangement_dir = args.out / "arrangement"
    if arrangement is not None:
        arrangement_dir.mkdir(parents=True, exist_ok=True)
        (arrangement_dir / "plan.json").write_text(arrangement[1].model_dump_json(indent=2), encoding="utf-8")

    builds: dict[str, int] = {}
    if args.build:
        passthrough = [f"--{k}={d}" for k in ("rules", "library", "policies", "patterns") for d in getattr(args, k)]
        passthrough += [f"--design-basis={d}" for d in args.design_basis]
        passthrough += ["--drawings"] if args.drawings else []
        passthrough += [f"--store={args.store}"] if args.store else []
        for sid in result.subsystems:
            print(f"Building {sid} ...")
            builds[sid] = build_cli.main([str(records / f"{sid}.json"), "--out", str(args.out / sid), *passthrough])
        if arrangement is not None:
            print("Building the arrangement ...")
            try:
                result.checks += build_arrangement(*arrangement, arrangement_dir, args.drawings, joint)
            except WorkerError as exc:
                print(f"CAD worker error (arrangement): {exc}", file=sys.stderr)
                builds["arrangement"] = 2
    if (
        arrangement is not None
        and "arrangement" not in builds
        and not any(c.id.startswith(f"arrangement.{CONNECTED}") for c in result.checks)
    ):
        result.checks += arrangement_connectivity(arrangement[1], joint, None)

    report = _report(result, args.system, builds)
    (args.out / "system.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    (args.out / "system.md").write_text(_markdown(report), encoding="utf-8")
    failed = [c for c in result.checks if c.failed]
    print(f"{len(result.checks)} system checks: {len(failed)} failed. Report: {args.out / 'system.md'}")
    for c in failed:
        print(f"  FAIL {c.id}: {c.detail}")
    for sid, code in builds.items():
        if code != 0:
            print(f"  BUILD {sid}: exit code {code}")
    return 1 if failed or any(code != 0 for code in builds.values()) else 0


def build_arrangement(
    record: EkmRecord, plan: Plan, out: Path, drawings: bool = False, joint: JointGap | None = None
) -> list[CheckResult]:
    """Build the arrangement plan with the worker; the generic model checks and, with the joint tolerance, whether the
    whole system is one body (ADR-0033), prefixed ``arrangement.``."""
    request = worker_request(PlanGeometry.of(plan, joint.mm), joint.mm) if joint else None
    run = run_job(build_cli.worker_job(plan, drawings, request), out, WorkerSettings.from_env())
    checks = run_checks(plan, run.result, out)
    if joint is not None:
        measured = run.result.get("measurements", {}).get("connectivity")
        checks += connectivity_checks(plan, joint, measured, CheckStatus.FAIL, "the system")[0]
    (out / "plan.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")
    register = drawing_register(record, plan, run.result, run.files_sha256)
    (out / "register.json").write_text(json.dumps(register, indent=2), encoding="utf-8")
    (out / "register.md").write_text(register_markdown(register), encoding="utf-8")
    report = {
        "generator": plan.generator,
        "worker_template": build_cli.WORKER_TEMPLATE,
        "geometry_signature": run.result.get("geometry_signature", {}).get("sha256"),
        "files_sha256": run.files_sha256,
        "checks": [c.model_dump(mode="json") for c in checks],
    }
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return [c.model_copy(update={"id": f"arrangement.{c.id}"}) for c in checks]


def arrangement_connectivity(plan: Plan, joint: JointGap, measured: Mapping[str, Any] | None) -> list[CheckResult]:
    """The whole system must be one body: the arrangement holds every part that could join another, so a separate
    body fails (ADR-0033). Without the CAD model only certain gaps are found."""
    checks, _ = connectivity_checks(plan, joint, measured, CheckStatus.FAIL, "the system")
    return [c.model_copy(update={"id": f"arrangement.{c.id}"}) for c in checks]


def _report(result: SystemResult, path: Path, builds: Mapping[str, int]) -> dict[str, Any]:
    s = result.system
    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "system_file": str(path),
        "id": s.id,
        "uuid": str(s.uuid),
        "data_classification": s.data_classification,
        "design_basis": s.design_basis,
        "parameters": {
            n: {"value": p.value, "unit": p.unit, "status": p.status.value, "source": p.source or p.rule or ""}
            for n, p in sorted(s.parameters.items())
        },
        "subsystems": {
            sid: {
                "record": sub.subsystem.record,
                "uuid": str(sub.ekm.uuid),
                "designations": {str(a): d for a, d in sub.ekm.designations.items()},
                "driven": [
                    {"name": d.name, "value": d.value, "expression": d.expression, "replaced": d.replaced}
                    for d in sub.driven
                ],
                "build_exit_code": builds.get(sid),
            }
            for sid, sub in result.subsystems.items()
        },
        "relationships": [r.model_dump() for r in s.derived_relationships() if r.kind == "interfaces_with"],
        "checks": [c.model_dump(mode="json") for c in result.checks],
    }


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# System report: {report['id']}",
        "",
        "- Status: **DRAFT - NOT FOR FABRICATION**",
        f"- Data classification: {report['data_classification']}",
        f"- Design basis in effect: {', '.join(report['design_basis']) or 'none'}",
        f"- Generated: {report['generated_at']}",
        "",
        "## System values",
        "",
        "| Parameter | Value | Status | Provenance |",
        "|:---|:---|:---|:---|",
        *[
            f"| {n} | {p['value']} {p['unit']} | {p['status']} | {p['source']} |"
            for n, p in report["parameters"].items()
        ],
        "",
        "## Subsystems and driven values",
        "",
        "| Subsystem | Record | Value | Driven to | Expression | Record's own value (replaced) |",
        "|:---|:---|:---|:---|:---|:---|",
    ]
    for sid, sub in report["subsystems"].items():
        for d in sub["driven"]:
            replaced = "" if d["replaced"] is None else str(d["replaced"])
            lines.append(
                f"| {sid} | {sub['record']} | {d['name']} | {d['value']} | {d['expression'] or ''} | {replaced} |"
            )
    lines += ["", "## Checks", "", "| Check | Status | Detail |", "|:---|:---|:---|"]
    lines += [
        f"| {c['id']} | {c['status']}{' (criterion not approved)' if c.get('criterion_approved') is False else ''} "
        f"| {c['detail']} |"
        for c in report["checks"]
    ]
    built = {sid: s["build_exit_code"] for sid, s in report["subsystems"].items() if s["build_exit_code"] is not None}
    if built:
        lines += ["", "## Subsystem builds", ""]
        lines += [f"- {sid}: exit code {code} (report: `{sid}/report.md`)" for sid, code in built.items()]
    return "\n".join([*lines, ""])


if __name__ == "__main__":
    sys.exit(main())
