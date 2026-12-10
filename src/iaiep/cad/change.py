"""Revisions and change requests of a record (ADR-0029).

    iaiep-change baseline RECORD.toml --store DIR --by MEMBER          revision 1, approved by a person
    iaiep-change propose REQUEST.toml --store DIR                      working copy, built, checked, report
    iaiep-change approve CHANGE_ID --store DIR --by MEMBER             commits the next revision
    iaiep-change reject CHANGE_ID --store DIR --by MEMBER --reason T   discards the working copy
    iaiep-change history RECORD_UUID --store DIR                       revisions and audit log
    iaiep-change checkout RECORD_UUID --revision N --store DIR --out FILE
    iaiep-change impact SYSTEM.toml --set PART.NAME=VALUE[UNIT] ...    what-if: which connected parts must change
    iaiep-change export UUID [--revision N] [--out FILE] [--confidential]  the resolved design for agents (ADR-0032)

A system record (ADR-0020) is revised together with its parts (ADR-0030): ``baseline SYSTEM.toml`` takes its
subsystem records with it, and a change request names a part's value as ``<subsystem>.<name>``. A change that breaks
an interface cannot be approved; the report lists the parts that must change and those further along the chain.

``baseline`` and ``propose`` build the design with the FreeCAD worker (``iaiep-build``) unless ``--no-cad``; a failed
CAD build or a failed check means the proposal cannot be approved. ``--organisation`` names the organisation file
that says who may approve (ADR-0014; default ``config/organisation.toml``); ``--acceptance``, ``--library`` and
``--design-basis`` add content directories as in ``iaiep-build``.
Exit code: 0 done (a proposal ready for approval), 1 refused (failed checks, no authority, a revision conflict),
2 invalid input or the run could not be completed.
"""

import argparse
import json
import re
import sys
import tomllib
import uuid
from collections.abc import Callable
from pathlib import Path
from uuid import UUID

from pydantic import ValidationError

from iaiep import revisions as rv
from iaiep.acceptance import load_rule_sets
from iaiep.cad import cli as build_cli
from iaiep.cad.system import system_records
from iaiep.checks import CheckResult, CheckStatus
from iaiep.ekm.content import Content
from iaiep.ekm.model import read_record
from iaiep.impact import markdown as impact_markdown
from iaiep.impact import suggestion_markdown
from iaiep.org import Organisation
from iaiep.rules.engine import RuleError
from iaiep.suggest import suggest

ORGANISATION = Path("config/organisation.toml")


def cad_runner(extra: list[str], store: Path | None = None) -> rv.CadRunner:
    """Runs ``iaiep-build`` on a record file and summarises its report; the build is checked against ``store``."""

    def run(record: Path, out: Path) -> rv.CadResult:
        code = build_cli.main([str(record), "--out", str(out), *extra, *([f"--store={store}"] if store else [])])
        report_file = out / "report.json"
        if not report_file.is_file():
            return rv.CadResult(exit_code=code)
        report = json.loads(report_file.read_text(encoding="utf-8"))
        checks = report["checks"]
        return rv.CadResult(
            exit_code=code,
            failed=[c["id"] for c in checks if c["status"] == "fail" and c.get("severity", "error") == "error"],
            inconclusive=[c["id"] for c in checks if c["status"] == CheckStatus.INCONCLUSIVE],
            files_sha256=report.get("files_sha256", {}),
            freecad_version=report.get("freecad_version"),
            geometry_signature=report.get("geometry_signature"),
        )

    return run


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="iaiep-change", description="Revisions and change requests of a record.")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--store", type=Path, help="revision store (default: $IAIEP_STORE or store/)")
        p.add_argument("--organisation", type=Path, default=ORGANISATION, help="organisation file (who may approve)")

    def content_options(p: argparse.ArgumentParser) -> None:
        p.add_argument("--no-cad", action="store_true", help="check the plan only, without the FreeCAD worker")
        for name in ("acceptance", "library", "design-basis"):
            p.add_argument(f"--{name}", type=Path, action="append", default=[], help=f"extra {name} directory")

    p = sub.add_parser("baseline", help="make revision 1 of a record")
    p.add_argument("record", type=Path)
    p.add_argument("--by", required=True, help="approving member (a person with approval.grant)")
    common(p)
    content_options(p)
    p = sub.add_parser("propose", help="apply a change request to a working copy and check it")
    p.add_argument("request", type=Path)
    common(p)
    content_options(p)
    for name in ("approve", "reject"):
        p = sub.add_parser(name)
        p.add_argument("change", type=UUID)
        p.add_argument("--by", required=True)
        common(p)
        if name == "reject":
            p.add_argument("--reason", required=True)
    p = sub.add_parser("history", help="list the revisions and the audit log")
    p.add_argument("record", type=UUID)
    common(p)
    p = sub.add_parser("impact", help="what-if: the connected parts a change to a system would affect")
    p.add_argument("system", type=Path)
    p.add_argument("--set", action="append", required=True, metavar="PART.NAME=VALUE", help="for example 14mm")
    p.add_argument("--suggest", action="store_true", help="also suggest follow-on changes (ADR-0031)")
    p.add_argument("--organisation", type=Path, default=ORGANISATION)
    p.add_argument("--store", type=Path, help=argparse.SUPPRESS)
    content_options(p)
    p = sub.add_parser("export", help="write the resolved design of a revision for agents (read-only)")
    p.add_argument("record", type=UUID)
    p.add_argument("--revision", type=int, help="default: the current revision")
    p.add_argument("--out", type=Path, help="default: STORE/<uuid>/export/revision-NNNN.json")
    p.add_argument("--confidential", action="store_true", help="allow a design that is not public (stays local)")
    common(p)
    for name in ("acceptance", "library", "design-basis"):
        p.add_argument(f"--{name}", type=Path, action="append", default=[], help=f"extra {name} directory")
    p = sub.add_parser("checkout", help="write the record of a revision")
    p.add_argument("record", type=UUID)
    p.add_argument("--revision", type=int, help="default: the current revision")
    p.add_argument("--out", type=Path, required=True)
    common(p)
    args = parser.parse_args(argv)

    from iaiep import authority  # it builds on iaiep.cad.cli

    args.store = authority.store_root(args.store)
    store = rv.RevisionStore(args.store)
    try:
        organisation = Organisation.load(args.organisation)
        return COMMANDS[args.command](args, store, organisation)
    except rv.ChangeError as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError, ValidationError, RuleError, tomllib.TOMLDecodeError) as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2


def _source(path: Path) -> dict[str, object]:
    """A record, or a system record bundled with its subsystem records (ADR-0030)."""
    data = read_record(path)
    return rv.bundle(data, system_records(path)) if data.get("subsystems") else data


def _domain(data: dict[str, object]) -> str:
    top = data["system"] if rv.is_bundle(data) else data
    return str(top.get("domain", "")) if isinstance(top, dict) else ""


def parse_set(text: str) -> rv.Operation:
    """``bracket.hole_diameter_mm=14mm``, ``x_mm=[25,75]mm``, ``flag=true`` or ``name=text``."""
    target, sep, raw = text.partition("=")
    if not sep or not target:
        raise ValueError(f"--set {text!r}: give NAME=VALUE")
    m = re.fullmatch(r"\s*(\[[^\]]*\]|[-+]?[0-9.]+(?:[eE][-+]?[0-9]+)?)\s*([^\s\d.\[\]][^\s]*)?\s*", raw)
    if m:
        return rv.Operation(op="set_parameter", target=target, value=json.loads(m[1]), unit=m[2])
    value: object = {"true": True, "false": False}.get(raw.strip().lower(), raw.strip())
    return rv.Operation.model_validate({"op": "set_parameter", "target": target, "value": value})


def _content(args: argparse.Namespace, domain: str) -> tuple[Content, rv.CadRunner | None]:
    content = Content.for_domain(domain, {"library": args.library, "design_basis": args.design_basis})
    extra = [
        f"--{kind}={d}"
        for kind in ("acceptance", "library", "design-basis")
        for d in getattr(args, kind.replace("-", "_"))
    ]
    return content, None if args.no_cad else cad_runner(extra, args.store)


def _baseline(args: argparse.Namespace, store: rv.RevisionStore, org: Organisation) -> int:
    data = _source(args.record)
    content, cad = _content(args, _domain(data))
    rev = rv.baseline(store, data, content, load_rule_sets(args.acceptance), args.by, org, cad)
    print(f"Revision {rev.number} of {rev.record_id} ({rev.record}) approved by {rev.approved_by}.")
    _print_open(rev.checks)
    return 0


def _propose(args: argparse.Namespace, store: rv.RevisionStore, org: Organisation) -> int:
    request = rv.ChangeRequest.model_validate(tomllib.loads(args.request.read_text(encoding="utf-8")))
    latest = store.latest(request.record)
    data = store.record_data(request.record, latest.number) if latest else {}
    content, cad = _content(args, _domain(data))
    proposal = rv.propose(store, request, content, load_rule_sets(args.acceptance), org, cad)
    work = store.change_dir(request.record, request.id)
    state = "ready for approval" if proposal.approvable else "CANNOT BE APPROVED (failed checks)"
    print(f"Change {request.id} on revision {proposal.base_revision}: {state}. Report: {work / 'report.md'}")
    for c in proposal.parameters:
        print(f"  {c.name}: {rv.show(c.before)} -> {rv.show(c.after)} {c.unit}")
    if proposal.impact is not None:
        print("\n".join("  " + line for line in impact_markdown(proposal.impact)))
    if proposal.suggestion is not None:
        print("\n".join("  " + line for line in suggestion_markdown(proposal.suggestion)))
        if proposal.suggestion.operations:
            print(f"  Review and propose: {work / 'suggested-request.toml'}")
    _print_open(proposal.checks)
    return 0 if proposal.approvable else 1


def _impact(args: argparse.Namespace, store: rv.RevisionStore, org: Organisation) -> int:
    del store, org
    data = _source(args.system)
    if not rv.is_bundle(data):
        raise ValueError(f"{args.system}: not a system record; impact analysis needs the parts' interfaces")
    content, _ = _content(args, _domain(data))
    rule_sets = load_rule_sets(args.acceptance)
    before = rv.assess(data, content, rule_sets)
    request = rv.ChangeRequest(
        schema_version=rv.SCHEMA_VERSION,
        id=uuid.uuid4(),
        record=before.ekm.uuid,
        expected_revision=1,
        description="what-if",
        rationale="what-if",
        proposed_by="what-if",
        operations=[parse_set(s) for s in args.set],
    )
    after = rv.assess(rv.apply(data, before, request), content, rule_sets)
    found = rv.connected_impact(before, after, content, rule_sets)
    assert found is not None
    print("\n".join(impact_markdown(found)))
    if args.suggest and not found.closed:
        changed = rv.apply(data, before, request)
        print("\n".join(suggestion_markdown(suggest(changed, before, request, content, rule_sets))))
    return 0 if found.closed else 1


def _approve(args: argparse.Namespace, store: rv.RevisionStore, org: Organisation) -> int:
    rev = rv.approve(store, args.change, args.by, org)
    print(f"Revision {rev.number} of {rev.record_id} approved by {rev.approved_by}; revision {rev.parent} is kept.")
    return 0


def _reject(args: argparse.Namespace, store: rv.RevisionStore, org: Organisation) -> int:
    rv.reject(store, args.change, args.by, args.reason, org)
    print(f"Change {args.change} rejected; the working copy is discarded, the current revision is unchanged.")
    return 0


def _history(args: argparse.Namespace, store: rv.RevisionStore, org: Organisation) -> int:
    del org
    for r in store.revisions(args.record):
        print(f"{r.number:4d}  {r.approved_at:%Y-%m-%d %H:%M}  {r.approved_by:20s} {r.description}")
    for e in store.events(args.record):
        print("  " + ", ".join(f"{k}={v}" for k, v in e.items()))
    return 0


def _export(args: argparse.Namespace, store: rv.RevisionStore, org: Organisation) -> int:
    from iaiep.export import export

    del org
    latest = store.latest(args.record)
    if latest is None:
        raise rv.ChangeError(f"record {args.record} has no revision")
    data = store.record_data(args.record, latest.number)
    top = data["system"] if rv.is_bundle(data) else data
    if top.get("data_classification") != "public" and not args.confidential:
        raise rv.ChangeError(
            f"{latest.record_id} is {top.get('data_classification')!r}: give --confidential to export it (the file "
            "stays local; whether an agent may send it to a cloud model is the model-routing policy's decision)"
        )
    args.no_cad = True
    content, _ = _content(args, _domain(data))
    model = export(store, args.record, content, load_rule_sets(args.acceptance), args.revision)
    number = model["revision"]["number"]
    out = args.out or store.record_dir(args.record) / "export" / f"revision-{number:04d}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(model, indent=1, default=str), encoding="utf-8")
    s = model["summary"]
    print(f"Revision {number} of {latest.record_id} exported to {out}")
    print(
        f"  {s['checks']} checks: {len(s['failed'])} failed, {len(s['inconclusive'])} inconclusive, "
        f"{len(s['not_run'])} not run, {len(s['passed_against_unapproved_criteria'])} against unapproved criteria"
    )
    return 0


def _checkout(args: argparse.Namespace, store: rv.RevisionStore, org: Organisation) -> int:
    """A record to a file; a system to a directory: ``system.json`` and ``<subsystem>.json`` per part."""
    del org
    latest = store.latest(args.record)
    if latest is None:
        raise rv.ChangeError(f"record {args.record} has no revision")
    number = args.revision or latest.number
    data = store.record_data(args.record, number)
    if not rv.is_bundle(data):
        args.out.write_bytes(rv.canonical(data))
        print(f"Revision {number} written to {args.out}")
        return 0
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "system.json").write_bytes(rv.canonical(data["system"]))
    for sid, record in data["records"].items():
        (args.out / f"{sid}.json").write_bytes(rv.canonical(record))
    print(
        f"Revision {number} of {latest.record_id} written to {args.out}/ (system.json and {len(data['records'])} parts)"
    )
    if number != latest.number:
        print(f"  Revision {latest.number} is current: this checkout cannot be built (ADR-0032).")
    return 0


def _print_open(checks: list[CheckResult]) -> None:
    for c in checks:
        if c.failed or c.warned or c.status is CheckStatus.INCONCLUSIVE:
            print(f"  {c.status.value.upper()}{' (warning)' if c.warned else ''} {c.id}: {c.detail}")


COMMANDS: dict[str, Callable[[argparse.Namespace, rv.RevisionStore, Organisation], int]] = {
    "baseline": _baseline,
    "propose": _propose,
    "approve": _approve,
    "reject": _reject,
    "history": _history,
    "checkout": _checkout,
    "impact": _impact,
    "export": _export,
}

if __name__ == "__main__":
    sys.exit(main())
