"""Command-line pipeline for one hopper (simple orchestration until the agent runtime exists; ADR-0008).

    iaiep-hopper CASE.toml --out DIR [--reference REFERENCE.toml]

Validates the input set, turns it into an EKM record whose rules derive the design, builds the plan with
the general capabilities, runs the FreeCAD worker, checks every output (general checks, rule checks on measured
values, independent key values) and writes ekm.json, report.json and report.md next to the outputs. Exit code:
0 all checks passed, 1 a check failed, 2 the run could not be completed.
"""

import argparse
import json
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from iaiep.cad.checks import designation_check, rule_checks, run_checks
from iaiep.cad.report import assembly_markdown
from iaiep.cad.worker import WorkerError, WorkerSettings, run_job
from iaiep.checks import CheckResult, CheckStatus
from iaiep.ekm.library import find_items
from iaiep_esp.hopper import GENERATOR_ID, GENERATOR_VERSION, WORKER_TEMPLATE_ID, WORKER_TEMPLATE_VERSION
from iaiep_esp.hopper.checks import key_value_checks, measured_values
from iaiep_esp.hopper.ekm import LIBRARY, derived_ekm, designation_policies, rule_packages
from iaiep_esp.hopper.inputs import DRAFT_STATUS, HopperCase
from iaiep_esp.hopper.key_values import KeyValues, key_values
from iaiep_esp.hopper.plan import build_plan
from iaiep_esp.hopper.reference import Difference, Reference, compare

JOB_SCHEMA_VERSION = 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="iaiep-hopper", description="Generate and check an ESP hopper.")
    parser.add_argument("case", type=Path, help="hopper input set (TOML, or JSON from iaiep-hopper-size)")
    parser.add_argument("--out", type=Path, required=True, help="output directory (replaced)")
    parser.add_argument("--reference", type=Path, help="issued reference design to compare with (TOML)")
    parser.add_argument(
        "--library",
        type=Path,
        action="append",
        default=[],
        help="extra directory of library items (for example the confidential company items); repeatable",
    )
    args = parser.parse_args(argv)

    try:
        case = HopperCase.load(args.case)
        reference = Reference.load(args.reference) if args.reference else None
        library = find_items(LIBRARY)
        for directory in args.library:
            library |= find_items(directory)
    except (OSError, ValueError, ValidationError) as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2
    try:
        ekm, evaluation = derived_ekm(case)
        plan = build_plan(case, library)
        key = key_values(case.parameters)
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2
    started = datetime.now(UTC)
    job = {
        "schema_version": JOB_SCHEMA_VERSION,
        "template": {"id": WORKER_TEMPLATE_ID, "version": WORKER_TEMPLATE_VERSION},
        "plan": plan.model_dump(mode="json"),
    }
    try:
        run = run_job(job, args.out, WorkerSettings.from_env())
    except WorkerError as exc:
        print(f"CAD worker error: {exc}", file=sys.stderr)
        return 2

    result = run.result
    measured = measured_values(result["measurements"]) if result.get("ok") else None
    checks = run_checks(plan, result, args.out)
    checks += rule_checks(ekm, evaluation, rule_packages(), measured)
    checks += key_value_checks(key, ekm, measured)
    checks.append(designation_check(ekm, designation_policies()))
    differences = (
        compare(reference, result, case.material.density_kg_m3.value, case.parameters.plate_thickness_mm.value)
        if reference and result.get("ok")
        else []
    )
    (args.out / "ekm.json").write_text(ekm.model_dump_json(indent=2), encoding="utf-8")
    report = {
        "generated_at": started.isoformat(timespec="seconds"),
        "case_file": str(args.case),
        "data_classification": case.data_classification,
        "generator": {"id": GENERATOR_ID, "version": GENERATOR_VERSION},
        "worker_template": {"id": WORKER_TEMPLATE_ID, "version": WORKER_TEMPLATE_VERSION},
        "freecad_version": run.result.get("freecad_version"),
        "worker_image": run.image_id,
        "files_sha256": run.files_sha256,
        "inputs": case.model_dump(mode="json"),
        "rule_packages": [rule_packages()[p].ref for p in ekm.rule_packages],
        "library_items": sorted({library[c.item].ref for c in ekm.components}),
        "key_values": {k: round(v, 6) for k, v in asdict(key).items()},
        "checks": [c.model_dump(mode="json") for c in checks],
        "reference": reference.name if reference else None,
        "differences": [d.model_dump() for d in differences],
        "geometry_signature": run.result.get("geometry_signature", {}).get("sha256"),
        "connection_overlaps": run.result.get("measurements", {}).get("connection_overlaps", []),
    }
    (args.out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (args.out / "report.md").write_text(
        _markdown(case, key, result, checks, reference, differences, report), encoding="utf-8"
    )

    failed = [c for c in checks if c.failed]
    unapproved = [c for c in checks if c.status is CheckStatus.PASS_UNAPPROVED]
    print(
        f"{len(checks)} checks: {len(failed)} failed, {len(unapproved)} against unapproved criteria. "
        f"Report: {args.out / 'report.md'}"
    )
    for c in failed:
        print(f"  FAIL {c.id}: {c.detail}")
    return 1 if failed else 0


def _markdown(
    case: HopperCase,
    key: KeyValues,
    result: dict[str, Any],
    checks: list[CheckResult],
    reference: Reference | None,
    differences: list[Difference],
    report: dict[str, Any],
) -> str:
    failed = sum(c.failed for c in checks)
    masses: dict[str, float] = {}
    for item in result.get("bom", []):
        names = {"plate": "plates", "fitting": "other plates", "bought_in": "bought-in items"}
        kind = names.get(item["kind"], "members")
        masses[kind] = masses.get(kind, 0.0) + item["total_mass_kg"]
    lines = [
        f"# Hopper report: {case.drawing.title} ({case.drawing.drawing_number} rev {case.drawing.revision})",
        "",
        f"- Status: **{DRAFT_STATUS}**",
        f"- Data classification: {case.data_classification}",
        f"- Plan generator: {GENERATOR_ID} {GENERATOR_VERSION}; rule packages {', '.join(report['rule_packages'])}; "
        f"worker template {WORKER_TEMPLATE_ID} {WORKER_TEMPLATE_VERSION}; FreeCAD {report['freecad_version']}",
        f"- Generated: {report['generated_at']}",
        f"- Checks: {len(checks)}, failed: {failed}",
        "",
        "## Key values (independent formulas)",
        "",
        f"- Inside top opening: {key.inner_top_length_mm:.1f} x {key.inner_top_width_mm:.1f} mm",
        f"- Wall slopes: side {key.side_wall_slope_deg:.2f}°, end {key.end_wall_slope_deg:.2f}°; "
        f"valley angle {key.valley_angle_deg:.2f}°",
        f"- Capacity: {key.capacity_m3:.2f} m³",
        "- Mass (BOM): " + ", ".join(f"{k} {v:.0f} kg" for k, v in masses.items()),
        "",
        "## Checks",
        "",
        "| Check | Status | Detail |",
        "|:---|:---|:---|",
        *[f"| {c.id} | {c.status.value} | {c.detail} |" for c in checks],
        "",
        f"Simplified model: copes, cut-outs and corner connections are not modelled, so parts overlap at "
        f"{len(report['connection_overlaps'])} connections (listed in report.json, not counted as errors).",
    ]
    lines += ["", *assembly_markdown(result)]
    if reference:
        lines += [
            "",
            f"## Comparison with reference: {reference.name} ({reference.drawing})",
            "",
            "Informational; the engineering owner decides whether differences matter.",
            "",
            "| Item | Reference | Generated | Difference |",
            "|:---|:---|:---|:---|",
            *[f"| {d.item} | {d.reference} | {d.generated} | {d.difference} |" for d in differences],
        ]
    lines += [
        "",
        "## Output files (SHA-256)",
        "",
        *[f"- `{n}` {h[:16]}" for n, h in report["files_sha256"].items()],
        "",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
