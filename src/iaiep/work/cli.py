"""Command line of the virtual organisation (ADR-0014). Output is the debug log; there is no user interface yet.

    iaiep-org load [--file config/organisation.toml]
    iaiep-org members
    iaiep-org create --workflow esp-hopper --name NAME --as MEMBER --param key=value ... [--classification C]
    iaiep-org run PROJECT
    iaiep-org approve|reject PROJECT TASK --as MEMBER [--comment TEXT]
    iaiep-org retry PROJECT TASK --as MEMBER
    iaiep-org status PROJECT
    iaiep-org history PROJECT
    iaiep-org provenance PROJECT

PROJECT is a project name or the start of its ID. Exit code: 0 done, 1 a task failed or an action was refused,
2 the command could not run.
"""

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

import psycopg

from iaiep import db
from iaiep.config import ConfigError
from iaiep.org import Organisation, store
from iaiep.work import engine
from iaiep.work.services import registered
from iaiep.work.workflow import find

log = logging.getLogger("iaiep.org.cli")
ROOT = Path.cwd()


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="iaiep-org", description="The virtual engineering organisation.")
    p.add_argument("--quiet", action="store_true", help="info messages only, no debug messages")
    sub = p.add_subparsers(dest="command", required=True)
    load = sub.add_parser("load", help="load the organisation into the database (migrates first)")
    load.add_argument("--file", type=Path, default=Path("config/organisation.toml"))
    sub.add_parser("members", help="list members and their permissions")
    create = sub.add_parser("create", help="create a project from a workflow")
    create.add_argument("--workflow", required=True)
    create.add_argument("--workflows", type=Path, default=Path("config/workflows"))
    create.add_argument("--name", required=True)
    create.add_argument("--as", dest="member", required=True)
    create.add_argument("--param", action="append", default=[], help="key=value (paths relative to the repository)")
    create.add_argument(
        "--classification", default="confidential", choices=["public", "internal", "confidential", "restricted"]
    )
    create.add_argument("--base-dir", type=Path, default=Path("out/projects"))
    for name in ("run", "status", "history", "provenance"):
        sub.add_parser(name).add_argument("project")
    for name in ("approve", "reject", "retry"):
        d = sub.add_parser(name)
        d.add_argument("project")
        d.add_argument("task")
        d.add_argument("--as", dest="member", required=True)
        if name != "retry":
            d.add_argument("--comment", default="")
    return p


def _print_tasks(tasks: list[engine.Task]) -> bool:
    for t in tasks:
        who = t.assignee or "-"
        note = f"  {t.error}" if t.error else ""
        print(f"  {t.key:<14} {t.status:<18} {who:<20} {t.title}{note}")
    return not any(t.status in ("failed", "rejected") for t in tasks)


def _show(rows: list[dict[str, Any]]) -> None:
    for r in rows:
        print(
            "  "
            + "  ".join(f"{k}={json.dumps(v, default=str) if isinstance(v, dict | list) else v}" for k, v in r.items())
        )


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    logging.basicConfig(format="%(asctime)s %(levelname)-7s %(name)s: %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("iaiep").setLevel(logging.INFO if args.quiet else logging.DEBUG)
    logging.getLogger("iaiep_esp").setLevel(logging.INFO if args.quiet else logging.DEBUG)
    try:
        with db.connect() as conn:
            if args.command == "load":
                db.migrate(conn)
                store(conn, Organisation.load(args.file), registered())
                return 0
            if args.command == "members":
                for m in conn.execute(
                    "SELECT id, kind, department, roles, service FROM org_member ORDER BY department, id"
                ):
                    service = m["service"] or "-"
                    print(f"  {m['id']:<20} {m['kind']:<6} {m['department']:<11} roles={m['roles']} service={service}")
                return 0
            if args.command == "create":
                params = dict(p.split("=", 1) for p in args.param)
                pid = engine.create_project(
                    conn,
                    find(args.workflows, args.workflow),
                    args.name,
                    params,
                    args.member,
                    args.base_dir,
                    args.classification,
                )
                print(pid)
                return 0
            if args.command == "run":
                return 0 if _print_tasks(engine.run(conn, args.project, registered(), ROOT)) else 1
            if args.command == "status":
                project = engine.find_project(conn, args.project)
                print(
                    f"{project['name']} ({project['id']}), workflow {project['workflow']}@{project['workflow_version']}"
                )
                return 0 if _print_tasks(engine.tasks(conn, project["id"])) else 1
            if args.command in ("approve", "reject"):
                engine.decide(conn, args.project, args.task, args.member, args.command == "approve", args.comment)
                return 0
            if args.command == "retry":
                engine.retry(conn, args.project, args.task, args.member)
                return 0
            if args.command == "history":
                _show(engine.history(conn, args.project))
                return 0
            if args.command == "provenance":
                _show(engine.provenance(conn, args.project))
                return 0
    except engine.Refused as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        return 1
    except (ConfigError, psycopg.Error, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    return 2
