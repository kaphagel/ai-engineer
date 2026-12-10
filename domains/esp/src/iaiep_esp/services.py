"""ESP services that the organisation's agents run (ADR-0014). Registered as entry points ``iaiep.services``.

The services wrap the existing pipeline: requirement analysis (the skill, on the configured model or replaying a
record), hopper sizing (an EKM record naming the pattern esp.hopper-trough), the general CAD build ``iaiep-build`` on
the FreeCAD worker, and an independent verification that rebuilds the plan from the record and checks the delivered
files against it, without using the CAD run's own checks.
"""

import json
import logging
from importlib.metadata import version

from iaiep.cad import cli as build_cli
from iaiep.cad.checks import run_checks
from iaiep.checks import CheckStatus
from iaiep.ekm.model import EkmRecord
from iaiep.work.engine import sha256
from iaiep.work.services import ServiceContext, ServiceResult, files_in
from iaiep_esp.content import esp_content
from iaiep_esp.hopper import sizing
from iaiep_esp.tsd import extract

log = logging.getLogger(__name__)
PACKAGE = f"iaiep-esp {version('iaiep-esp')}"


def requirement_analysis(ctx: ServiceContext) -> ServiceResult:
    """Parameters: ``case`` (requirement-analysis case.json), optional ``replay`` (record.json: no model call) and
    ``expected`` (expected outcomes: F-3 is evaluated)."""
    argv = [str(ctx.path("case")), "--out", str(ctx.workdir)]
    if "expected" in ctx.parameters:
        argv += ["--expected", str(ctx.path("expected"))]
    if "replay" in ctx.parameters:
        argv += ["--replay", str(ctx.path("replay"))]
        log.info("replaying a recorded model response (no model call)")
    else:
        log.info("calling the model for the requirement analysis (local CPU models can take about 15 minutes)")
    code = extract.main(argv)
    outputs = files_in(ctx.workdir)
    if "result.json" not in outputs:
        return ServiceResult(ok=False, outputs=outputs, message=f"no result (exit code {code})")
    result = json.loads(outputs["result.json"].read_text(encoding="utf-8"))
    record = json.loads(outputs["record.json"].read_text(encoding="utf-8"))
    skill = record["skill"]
    return ServiceResult(
        ok=code == 0,
        outputs=outputs,
        summary={**result["summary"], "model": record.get("model"), "replayed": "replay" in ctx.parameters},
        message="" if code == 0 else "F-3 evaluation failed",
        version=f"{skill['skill_id']} {skill['version']} ({skill['package_hash'][:12]})",
    )


def hopper_sizing(ctx: ServiceContext) -> ServiceResult:
    """Parameter ``sizing``: the sizing file with the engineering owner's decisions (sizing rules: ADR-0019)."""
    extraction = ctx.inputs["intake/result.json"].parent
    code = sizing.main([str(extraction), "--sizing", str(ctx.path("sizing")), "--out", str(ctx.workdir)])
    outputs = files_in(ctx.workdir)
    if code != 0 or sizing.RECORD_FILE not in outputs:
        return ServiceResult(ok=False, outputs=outputs, message=f"sizing failed (exit code {code})", version=PACKAGE)
    record = json.loads(outputs[sizing.RECORD_FILE].read_text(encoding="utf-8"))
    p = record["parameters"]
    return ServiceResult(
        ok=True,
        outputs=outputs,
        summary={
            "height_mm": p["height_mm"]["value"],
            "tiers_mm": p["tier_heights_mm"]["value"],
            "plate_thickness_mm": p["plate_thickness_mm"]["value"],
            "hopper_uuid": record["uuid"],
        },
        version=PACKAGE,
    )


def hopper_cad(ctx: ServiceContext) -> ServiceResult:
    """The general build on the FreeCAD worker: model, drawings with their register, flat patterns, STEP and the CAD
    run's checks, including the hopper verification registered for the pattern."""
    record = ctx.inputs[f"design/{sizing.RECORD_FILE}"]
    code = build_cli.main([str(record), "--out", str(ctx.workdir)])
    outputs = files_in(ctx.workdir)
    if "report.json" not in outputs:
        return ServiceResult(ok=False, outputs=outputs, message=f"no CAD result (exit code {code})", version=PACKAGE)
    report = json.loads(outputs["report.json"].read_text(encoding="utf-8"))
    failed = [
        c["id"] for c in report["checks"] if c["status"] == CheckStatus.FAIL and c.get("severity", "error") == "error"
    ]
    gen, tpl = report["builder"], report["worker_template"]
    return ServiceResult(
        ok=code == 0,
        outputs=outputs,
        summary={"checks": len(report["checks"]), "failed": failed},
        message="" if code == 0 else f"{len(failed)} CAD checks failed",
        version=f"{gen['id']} {gen['version']}, worker {tpl['id']} {tpl['version']}, "
        f"FreeCAD {report.get('freecad_version')}",
    )


def hopper_verification(ctx: ServiceContext) -> ServiceResult:
    """Independent verification (v4 §11.1): the files the CAD agent delivered are exactly those its run reported,
    and they pass the general checks against a plan rebuilt here from the record."""
    cad_dir = ctx.inputs["cad/result.json"].parent
    report = json.loads(ctx.inputs["cad/report.json"].read_text(encoding="utf-8"))
    findings = []
    for name, digest in report.get("files_sha256", {}).items():
        path = cad_dir / name
        if not path.is_file() or sha256(path) != digest:
            findings.append(f"{name}: differs from the CAD run's record")
    content = esp_content()
    ekm = EkmRecord.load(ctx.inputs[f"design/{sizing.RECORD_FILE}"], content.patterns)
    _, plan = build_cli.plan_for(ekm, content)
    result = json.loads(ctx.inputs["cad/result.json"].read_text(encoding="utf-8"))
    checks = run_checks(plan, result, cad_dir)
    findings += [f"{c.id}: {c.detail}" for c in checks if c.failed]
    unapproved = [c.id for c in checks if c.unapproved]
    verdict = "conforms" if not findings else "nonconforming"
    record = {"verdict": verdict, "findings": findings, "checks": [c.model_dump(mode="json") for c in checks]}
    (ctx.workdir / "verification.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    lines = [
        f"# Independent verification: {verdict}",
        "",
        f"- Checks re-run on the delivered files: {len(checks)}",
        f"- Against unapproved criteria: {len(unapproved)}",
        f"- Findings: {len(findings)}",
        "",
    ]
    lines += [f"  - {f}" for f in findings]
    (ctx.workdir / "verification.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    log.info("verification: %s (%d checks, %d findings)", verdict, len(checks), len(findings))
    return ServiceResult(
        ok=not findings,
        outputs=files_in(ctx.workdir),
        summary={"verdict": verdict, "checks": len(checks), "findings": len(findings), "unapproved": len(unapproved)},
        message="" if not findings else f"{len(findings)} nonconformities",
        version=PACKAGE,
    )
