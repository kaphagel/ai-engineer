"""Generic build from an EKM record (ADR-0007, ADR-0008): no equipment knowledge.

    iaiep-build RECORD.toml --rules DIR --library DIR --policies DIR --out DIR

Loads the EKM record, derives its values with the rule packages it names, builds the operation plan with the general
capabilities and the component library, runs the FreeCAD worker and checks the result with generic checks:
valid solids, no interference, clearance zones free, openings matching the placed items, rule constraints, the
BOM against the design, part identities in the BOM and native model, and designations against their policy.
Writes ekm.json (with derived values), plan.json, report.json and report.md.
Exit code: 0 all checks passed, 1 a check failed, 2 the run could not be completed.
"""

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from iaiep.cad.build import Built, build
from iaiep.cad.checks import designation_check, rule_checks, run_checks
from iaiep.cad.drawing_def import drawing_definition
from iaiep.cad.plan import Plan
from iaiep.cad.report import assembly_markdown, section_text
from iaiep.cad.worker import WorkerError, WorkerSettings, run_job
from iaiep.checks import CheckResult, CheckStatus
from iaiep.designation import Policy, find_policies
from iaiep.ekm.library import LibraryItem, find_items
from iaiep.ekm.model import EkmRecord, derive
from iaiep.rules.engine import Evaluation, RuleError
from iaiep.rules.model import RulePackage, find_packages

BUILDER_ID = "iaiep.ekm-build"
BUILDER_VERSION = "0.4.0"
WORKER_TEMPLATE = {"id": "weldment", "version": "0.5.0"}
JOB_SCHEMA_VERSION = 2


def build_plan(ekm: EkmRecord, built: Built) -> Plan:
    generator = {"id": BUILDER_ID, "version": BUILDER_VERSION}
    return Plan(
        generator=generator,
        name=ekm.id.replace("-", "_"),
        parts=built.parts,
        assemblies=built.assemblies,
        cuts=built.cuts,
        regions=built.regions,
        drawing=drawing_definition(ekm, built, generator),
        record={n: str(p.value) for n, p in sorted(ekm.parameters.items()) if p.value is not None},
    )


def check(
    ekm: EkmRecord,
    evaluation: Evaluation,
    packages: dict[str, RulePackage],
    plan: Plan,
    result: dict[str, Any],
    out: Path,
) -> list[CheckResult]:
    checks = run_checks(plan, result, out)
    checks += rule_checks(ekm, evaluation, packages)
    return checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="iaiep-build", description="Build and check a design from its EKM record.")
    parser.add_argument("ekm", type=Path, help="EKM record (TOML or JSON)")
    parser.add_argument("--rules", type=Path, action="append", required=True, help="directory of rule packages")
    parser.add_argument("--library", type=Path, action="append", default=[], help="directory of library items")
    parser.add_argument("--policies", type=Path, action="append", default=[], help="directory of designation policies")
    parser.add_argument("--out", type=Path, required=True, help="output directory (replaced)")
    args = parser.parse_args(argv)

    try:
        ekm = EkmRecord.load(args.ekm)
        packages: dict[str, RulePackage] = {}
        for d in args.rules:
            packages |= find_packages(d)
        library: dict[str, LibraryItem] = {}
        for d in args.library:
            library |= find_items(d)
        policies: dict[str, Policy] = {}
        for d in args.policies:
            policies |= find_policies(d)
        ekm, evaluation = derive(ekm, packages)
        built = build(ekm, library)
        plan = build_plan(ekm, built)
    except (OSError, ValueError, ValidationError, RuleError) as exc:
        print(f"Invalid design: {exc}", file=sys.stderr)
        return 2

    started = datetime.now(UTC)
    job = {"schema_version": JOB_SCHEMA_VERSION, "template": WORKER_TEMPLATE, "plan": plan.model_dump(mode="json")}
    try:
        run = run_job(job, args.out, WorkerSettings.from_env())
    except WorkerError as exc:
        print(f"CAD worker error: {exc}", file=sys.stderr)
        return 2

    checks = check(ekm, evaluation, packages, plan, run.result, args.out)
    checks.append(designation_check(ekm, policies))
    (args.out / "ekm.json").write_text(ekm.model_dump_json(indent=2), encoding="utf-8")
    (args.out / "plan.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")
    report = {
        "generated_at": started.isoformat(timespec="seconds"),
        "ekm_file": str(args.ekm),
        "data_classification": ekm.data_classification,
        "builder": {"id": BUILDER_ID, "version": BUILDER_VERSION},
        "rule_packages": [packages[p].ref for p in ekm.rule_packages],
        "library_items": sorted({library[c.item].ref for c in ekm.components}),
        "worker_template": WORKER_TEMPLATE,
        "freecad_version": run.result.get("freecad_version"),
        "worker_image": run.image_id,
        "files_sha256": run.files_sha256,
        "overridden_rules": evaluation.overridden,
        "unavailable_rules": evaluation.unavailable,
        "checks": [c.model_dump(mode="json") for c in checks],
        "geometry_signature": run.result.get("geometry_signature", {}).get("sha256"),
    }
    (args.out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (args.out / "report.md").write_text(_markdown(ekm, report, checks, run.result), encoding="utf-8")

    failed = [c for c in checks if c.failed]
    unapproved = [c for c in checks if c.status is CheckStatus.PASS_UNAPPROVED]
    print(
        f"{len(checks)} checks: {len(failed)} failed, {len(unapproved)} against unapproved rules. "
        f"Report: {args.out / 'report.md'}"
    )
    for c in failed:
        print(f"  FAIL {c.id}: {c.detail}")
    return 1 if failed else 0


def _markdown(ekm: EkmRecord, report: dict[str, Any], checks: list[CheckResult], result: dict[str, Any]) -> str:
    derived = {n: p for n, p in ekm.parameters.items() if p.status == "derived"}
    given = {n: p for n, p in ekm.parameters.items() if p.status != "derived"}
    lines = [
        f"# Build report: {ekm.drawing.get('title', ekm.id)}",
        "",
        "- Status: **DRAFT - NOT FOR FABRICATION**",
        f"- Data classification: {ekm.data_classification}",
        f"- Builder {BUILDER_ID} {BUILDER_VERSION}; worker template weldment {WORKER_TEMPLATE['version']}; "
        f"FreeCAD {report['freecad_version']}",
        f"- Rule packages: {', '.join(report['rule_packages'])}; library items: {', '.join(report['library_items'])}",
        f"- Generated: {report['generated_at']}",
        "",
        "## EKM record",
        "",
        "| Parameter | Value | Status | Provenance |",
        "|:---|:---|:---|:---|",
        *[
            f"| {n} | {p.value} {p.unit} | {p.status} | {p.source or p.rationale or ''} |"
            for n, p in sorted(given.items())
        ],
        *[f"| {n} | {_short(p.value)} {p.unit} | derived | {p.rule} |" for n, p in sorted(derived.items())],
        "",
        "## Checks",
        "",
        "| Check | Status | Detail |",
        "|:---|:---|:---|",
        *[f"| {c.id} | {c.status.value} | {c.detail} |" for c in checks],
        "",
        *assembly_markdown(result),
        "## Parts list (all parts)",
        "",
        "| Item | Mark | Qty | Description | Section | Mass kg |",
        "|:---|:---|:---|:---|:---|:---|",
        *[
            f"| {i['item']} | {i['mark']} | {i['quantity']} | {i['description']} | "
            f"{section_text(i)} | {i['total_mass_kg']:.1f} |"
            for i in result.get("bom", [])
        ],
        "",
        "## Output files (SHA-256)",
        "",
        *[f"- `{n}` {h[:16]}" for n, h in report["files_sha256"].items()],
        "",
    ]
    return "\n".join(lines)


def _short(value: Any) -> str:
    if isinstance(value, float):
        return f"{value:.4g}"
    if isinstance(value, list):
        return "[" + ", ".join(_short(v) for v in value) + "]"
    return str(value)


def _check(check_id: str, ok: bool, detail: str, source: str) -> CheckResult:
    return CheckResult(id=check_id, status=CheckStatus.PASS if ok else CheckStatus.FAIL, detail=detail, source=source)


if __name__ == "__main__":
    sys.exit(main())
