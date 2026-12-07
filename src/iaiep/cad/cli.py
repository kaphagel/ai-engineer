"""Generic build from an EKM record (ADR-0007, ADR-0008): no equipment knowledge.

    iaiep-build RECORD.toml --out DIR [--library DIR] [--rules DIR] [--policies DIR] [--patterns DIR]
                [--design-basis DIR] [--reference FILE]

Loads the content the record's domain package registered (rule packages, library items, designation policies,
patterns, design basis; ``iaiep.ekm.content``), plus any directories given (for example the company's design basis,
ADR-0019), composes the record with the pattern it names and the design-basis values it uses, derives
its values with the rule packages it names, builds the operation plan with the general capabilities and the component
library, runs the FreeCAD worker and checks the result with generic checks: valid solids, no interference, clearance
zones free, openings matching the placed items, rule constraints, the BOM against the design, part identities in the
BOM and native model, and designations against their policy. A domain verifier registered for the record's pattern
adds its checks (``iaiep.cad.verification``), and with ``--reference`` compares the result with an issued design.
The worker draws a general arrangement and one drawing per sub-assembly item, each its own PDF (ADR-0016 D-15).
Writes ekm.json (with derived values), plan.json, report.json, report.md, and the drawing register with the delivery
list (register.json, register.md; D-16).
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
from iaiep.cad.register import drawing_register, register_markdown
from iaiep.cad.report import assembly_markdown, section_text
from iaiep.cad.structure import stiffener_checks
from iaiep.cad.verification import DomainVerification, verifier_for
from iaiep.cad.worker import WorkerError, WorkerSettings, run_job
from iaiep.checks import CheckResult, CheckStatus
from iaiep.ekm.content import Content
from iaiep.ekm.model import EkmRecord, derive, read_record
from iaiep.rules.engine import RuleError

BUILDER_ID = "iaiep.ekm-build"
BUILDER_VERSION = "0.13.0"
WORKER_TEMPLATE = {"id": "weldment", "version": "0.14.0"}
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


def plan_for(ekm: EkmRecord, content: Content) -> tuple[EkmRecord, Plan]:
    """The record with its derived values and its operation plan."""
    derived, _ = derive(content.with_design_basis(ekm), content.packages)
    return derived, build_plan(derived, build(derived, content.library))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="iaiep-build", description="Build and check a design from its EKM record.")
    parser.add_argument("ekm", type=Path, help="EKM record (TOML or JSON)")
    parser.add_argument("--rules", type=Path, action="append", default=[], help="extra directory of rule packages")
    parser.add_argument("--library", type=Path, action="append", default=[], help="extra directory of library items")
    parser.add_argument("--policies", type=Path, action="append", default=[], help="extra directory of policies")
    parser.add_argument("--patterns", type=Path, action="append", default=[], help="extra directory of patterns")
    parser.add_argument(
        "--design-basis", type=Path, action="append", default=[], help="extra directory of design-basis files"
    )
    parser.add_argument("--reference", type=Path, help="issued reference design to compare with (domain verifier)")
    parser.add_argument("--out", type=Path, required=True, help="output directory (replaced)")
    parser.add_argument(
        "--drawings",
        action="store_true",
        help="also make the drawings and their PDFs (off by default while the 3D model is the focus; slow, ADR-0001)",
    )
    args = parser.parse_args(argv)

    try:
        data = read_record(args.ekm)
        extra = {
            "rules": args.rules,
            "library": args.library,
            "policies": args.policies,
            "patterns": args.patterns,
            "design_basis": args.design_basis,
        }
        content = Content.for_domain(str(data.get("domain", "")), extra)
        ekm, evaluation = derive(content.compose(data), content.packages)
        if ekm.subsystems:
            raise ValueError("a system record (it has subsystems): resolve and build it with iaiep-system (ADR-0020)")
        built = build(ekm, content.library)
        plan = build_plan(ekm, built)
        verifier = verifier_for(ekm)
        if args.reference and verifier is None:
            raise ValueError(f"no domain verifier for {ekm.based_on or 'a record without a pattern'}: no --reference")
    except (OSError, ValueError, ValidationError, RuleError) as exc:
        print(f"Invalid design: {exc}", file=sys.stderr)
        return 2

    started = datetime.now(UTC)
    job = worker_job(plan, args.drawings)
    try:
        run = run_job(job, args.out, WorkerSettings.from_env())
    except WorkerError as exc:
        print(f"CAD worker error: {exc}", file=sys.stderr)
        return 2

    try:
        domain = verifier(ekm, run.result, args.reference) if verifier else DomainVerification()
    except (OSError, ValueError, ValidationError) as exc:
        print(f"Domain verification could not run: {exc}", file=sys.stderr)
        return 2
    checks = run_checks(plan, run.result, args.out)
    checks += rule_checks(ekm, evaluation, content.packages, domain.measured or None)
    checks += domain.checks
    checks.append(designation_check(ekm, content.policies))
    structure_check, structure = stiffener_checks(ekm, plan, content.bases)
    checks.append(structure_check)
    (args.out / "ekm.json").write_text(ekm.model_dump_json(indent=2), encoding="utf-8")
    (args.out / "plan.json").write_text(plan.model_dump_json(indent=2), encoding="utf-8")
    report = {
        "generated_at": started.isoformat(timespec="seconds"),
        "ekm_file": str(args.ekm),
        "data_classification": ekm.data_classification,
        "builder": {"id": BUILDER_ID, "version": BUILDER_VERSION},
        "based_on": ekm.based_on,
        "rule_packages": [content.packages[p].ref for p in ekm.rule_packages],
        "design_basis": ekm.design_basis,
        "library_items": sorted({content.library[c.item].ref for c in ekm.components}),
        "worker_template": WORKER_TEMPLATE,
        "freecad_version": run.result.get("freecad_version"),
        "worker_image": run.image_id,
        "files_sha256": run.files_sha256,
        "overridden_rules": evaluation.overridden,
        "unavailable_rules": evaluation.unavailable,
        "checks": [c.model_dump(mode="json") for c in checks],
        "geometry_signature": run.result.get("geometry_signature", {}).get("sha256"),
        "connection_overlaps": run.result.get("measurements", {}).get("connection_overlaps", []),
        "domain": domain.report,
        "structure": structure,
    }
    register = drawing_register(ekm, plan, run.result, run.files_sha256)
    (args.out / "register.json").write_text(json.dumps(register, indent=2), encoding="utf-8")
    (args.out / "register.md").write_text(register_markdown(register), encoding="utf-8")
    (args.out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (args.out / "report.md").write_text(_markdown(ekm, report, checks, run.result, domain), encoding="utf-8")

    failed = [c for c in checks if c.failed]
    unapproved = [c for c in checks if c.status is CheckStatus.PASS_UNAPPROVED]
    print(
        f"{len(checks)} checks: {len(failed)} failed, {len(unapproved)} against unapproved rules. "
        f"Report: {args.out / 'report.md'}"
    )
    if not args.drawings:
        print("  Drawings not made (add --drawings): drawing and PDF checks not run.")
    for c in failed:
        print(f"  FAIL {c.id}: {c.detail}")
    return 1 if failed else 0


def worker_job(plan: Plan, drawings: bool) -> dict[str, Any]:
    """The worker's job: the plan, and whether to make the drawings (the slow GUI phase, ADR-0001 finding 22)."""
    return {
        "schema_version": JOB_SCHEMA_VERSION,
        "template": WORKER_TEMPLATE,
        "plan": plan.model_dump(mode="json"),
        "drawings": drawings,
    }


def _markdown(
    ekm: EkmRecord,
    report: dict[str, Any],
    checks: list[CheckResult],
    result: dict[str, Any],
    domain: DomainVerification,
) -> str:
    derived = {n: p for n, p in ekm.parameters.items() if p.status == "derived"}
    given = {n: p for n, p in ekm.parameters.items() if p.status != "derived"}
    lines = [
        f"# Build report: {ekm.drawing.get('title', ekm.id)}",
        "",
        "- Status: **DRAFT - NOT FOR FABRICATION**",
        f"- Data classification: {ekm.data_classification}",
        f"- Builder {BUILDER_ID} {BUILDER_VERSION}; worker template weldment {WORKER_TEMPLATE['version']}; "
        f"FreeCAD {report['freecad_version']}",
        f"- Pattern: {ekm.based_on or 'none'}; rule packages: {', '.join(report['rule_packages'])}; "
        f"library items: {', '.join(report['library_items']) or 'none'}",
        f"- Design basis in effect: {', '.join(report['design_basis']) or 'none'}",
        f"- Generated: {report['generated_at']}",
        f"- Checks: {len(checks)}, failed: {sum(c.failed for c in checks)}",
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
        f"Simplified model: copes, cut-outs and corner connections are not modelled, so parts overlap at "
        f"{len(report['connection_overlaps'])} connections (listed in report.json, not counted as errors).",
        "",
        *domain.markdown,
        *_structure_markdown(report["structure"]),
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


def _structure_markdown(structure: dict[str, Any]) -> list[str]:
    rows = [r for r in structure.get("stiffeners", []) if "utilisation" in r or r.get("status") == "not checked"]
    if not rows:
        return []
    load = structure["load"]
    governing: dict[str, dict[str, Any]] = {}
    for r in rows:
        if r["panel"] not in governing or r.get("utilisation", -1) > governing[r["panel"]].get("utilisation", -1):
            governing[r["panel"]] = r
    return [
        "## Structure: wall stiffeners",
        "",
        f"- Method: {structure['service']} (NOT APPROVED): {structure['method']}",
        f"- Validity: {structure['validity']}",
        f"- Load: {load['name']} = {load['pressure_kpa']:g} kPa ({load['status']}, {load['source']})",
        "- Design basis: "
        + "; ".join(f"{n} = {v['value']} ({v['status']}, {v['file']})" for n, v in structure["design_basis"].items()),
        "",
        "| Panel | Governing stiffener | Section | Span mm | Tributary mm | Stress MPa | Utilisation | L/deflection |",
        "|:---|:---|:---|:---|:---|:---|:---|:---|",
        *[
            f"| {p} | {r['stiffener']} | {r['section']} | {r['span_mm']:.0f} | {r['tributary_width_mm']:.0f} | "
            + (
                f"{r['stress_mpa']:.0f} | {r['utilisation']:.2f} | {r['span_to_deflection']:.0f} |"
                if "utilisation" in r
                else f"not checked: {r['note']} | | |"
            )
            for p, r in sorted(governing.items())
        ],
        "",
    ]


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
