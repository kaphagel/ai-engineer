"""The virtual organisation (ADR-0014): organisation rules, permissions, independence, audit and recovery.

Uses a small organisation and workflow with fake services, so no CAD worker or model is needed.
"""

import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest

from iaiep.db import Connection
from iaiep.org import Organisation, store
from iaiep.work import engine
from iaiep.work.services import ServiceContext, ServiceResult
from iaiep.work.workflow import Workflow

ORG: dict[str, Any] = {
    "schema_version": 1,
    "name": "test",
    "departments": [{"id": "design", "name": "Design"}, {"id": "quality", "name": "Quality"}],
    "roles": [
        {"id": "manager", "name": "Manager", "permissions": ["project.create"]},
        {"id": "designer", "name": "Designer", "permissions": ["design.produce"]},
        {"id": "verifier", "name": "Verifier", "permissions": ["verification.perform"]},
        {"id": "owner", "name": "Owner", "permissions": ["approval.grant"]},
    ],
    "members": [
        {
            "id": "boss",
            "uuid": str(uuid.uuid4()),
            "name": "Boss",
            "kind": "human",
            "department": "design",
            "roles": ["manager"],
        },
        {
            "id": "owner",
            "uuid": str(uuid.uuid4()),
            "name": "Owner",
            "kind": "human",
            "department": "quality",
            "roles": ["owner"],
            "competencies": ["test"],
        },
        {
            "id": "maker",
            "uuid": str(uuid.uuid4()),
            "name": "Maker",
            "kind": "agent",
            "department": "design",
            "roles": ["designer"],
            "competencies": ["test"],
            "service": "make",
        },
        {
            "id": "checker",
            "uuid": str(uuid.uuid4()),
            "name": "Checker",
            "kind": "agent",
            "department": "quality",
            "roles": ["verifier"],
            "competencies": ["test"],
            "service": "check",
        },
    ],
}
WORKFLOW = Workflow.model_validate(
    {
        "id": "test-flow",
        "version": "0.1.0",
        "domain": "test",
        "tasks": [
            {"key": "make", "title": "Make", "department": "design", "permission": "design.produce", "service": "make"},
            {
                "key": "check",
                "title": "Check",
                "department": "quality",
                "permission": "verification.perform",
                "service": "check",
                "depends_on": ["make"],
                "verifies": ["make"],
            },
            {
                "key": "approval",
                "title": "Approve",
                "department": "quality",
                "permission": "approval.grant",
                "gate": True,
                "depends_on": ["check"],
            },
        ],
    }
)


class Services:
    """Fake services that count their calls; ``make`` writes a file that ``check`` reads."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def make(self, ctx: ServiceContext) -> ServiceResult:
        self.calls.append("make")
        out = ctx.workdir / "part.txt"
        out.write_text("a part\n", encoding="utf-8")
        return ServiceResult(ok=True, outputs={"part.txt": out}, version="make 1.0")

    def check(self, ctx: ServiceContext) -> ServiceResult:
        self.calls.append("check")
        ok = ctx.inputs["make/part.txt"].read_text(encoding="utf-8") == "a part\n"
        return ServiceResult(ok=ok, version="check 1.0")

    def registry(self) -> dict[str, Any]:
        return {"make": self.make, "check": self.check}


def setup(conn: Connection, tmp_path: Path, org: dict[str, Any] = ORG) -> tuple[Services, str]:
    services = Services()
    store(conn, Organisation.model_validate(org), services.registry())
    engine.create_project(conn, WORKFLOW, "p1", {}, "boss", tmp_path / "projects", "public", root=tmp_path)
    return services, "p1"


def test_an_agent_with_human_authority_or_an_unknown_department_is_refused() -> None:
    bad = {**ORG, "roles": [*ORG["roles"][:3], {"id": "owner", "name": "Owner", "permissions": ["approval.grant"]}]}
    bad["members"] = [
        *ORG["members"],
        {**ORG["members"][2], "id": "rogue", "uuid": str(uuid.uuid4()), "roles": ["owner"], "department": "nowhere"},
    ]
    with pytest.raises(ValueError) as exc:
        Organisation.model_validate(bad)
    assert "may not hold 'approval.grant'" in str(exc.value) and "unknown department 'nowhere'" in str(exc.value)


def test_an_agent_whose_service_is_not_registered_is_refused(conn: Connection) -> None:
    with pytest.raises(ValueError, match="service 'check' is not registered"):
        store(conn, Organisation.model_validate(ORG), {"make"})


def test_a_project_runs_to_the_human_gate_and_only_a_human_with_the_right_may_approve(
    conn: Connection, tmp_path: Path
) -> None:
    services, project = setup(conn, tmp_path)
    final = {t.key: t for t in engine.run(conn, project, services.registry(), tmp_path)}
    assert [final[k].status for k in ("make", "check", "approval")] == ["done", "done", "awaiting_approval"]
    assert (final["make"].assignee, final["check"].assignee) == ("maker", "checker")
    for who, reason in (("checker", "approval is human authority"), ("boss", "lacks permission approval.grant")):
        with pytest.raises(engine.Refused, match=reason):
            engine.decide(conn, project, "approval", who, approve=True)
    assert engine.decide(conn, project, "approval", "owner", approve=True).status == "approved"
    refusals = [e for e in engine.history(conn, project) if e["action"] == "refused"]
    assert [e["actor"] for e in refusals] == ["checker", "boss"]


def test_verification_by_the_producing_department_is_refused(conn: Connection, tmp_path: Path) -> None:
    same = {**ORG, "members": [m if m["id"] != "checker" else {**m, "department": "design"} for m in ORG["members"]]}
    flow = WORKFLOW.model_copy(
        update={
            "tasks": [
                WORKFLOW.tasks[0],
                WORKFLOW.tasks[1].model_copy(update={"department": "design"}),
                WORKFLOW.tasks[2],
            ]
        }
    )
    services = Services()
    store(conn, Organisation.model_validate(same), services.registry())
    engine.create_project(conn, flow, "p2", {}, "boss", tmp_path / "projects", "public", root=tmp_path)
    check = {t.key: t for t in engine.run(conn, "p2", services.registry(), tmp_path)}["check"]
    assert check.status == "failed" and "verification must be independent" in (check.error or "")
    assert services.calls == ["make"]


def test_provenance_names_task_member_inputs_and_versions_and_the_log_is_append_only(
    conn: Connection, tmp_path: Path
) -> None:
    services, project = setup(conn, tmp_path)
    engine.run(conn, project, services.registry(), tmp_path)
    rows = engine.provenance(conn, project)
    assert [(r["name"], r["task"], r["assignee"], r["version"]) for r in rows] == [
        ("part.txt", "make", "maker", "make 1.0")
    ]
    inputs = conn.execute("SELECT count(*) AS n FROM task_input").fetchone()
    assert inputs is not None and inputs["n"] == 1  # check read make/part.txt, with its hash
    with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
        conn.execute("UPDATE event SET actor = 'someone else'")
    conn.rollback()


def test_an_interrupted_run_resumes_without_repeating_done_tasks(conn: Connection, tmp_path: Path) -> None:
    services, project = setup(conn, tmp_path)
    pid = engine.find_project(conn, project)["id"]
    conn.execute("UPDATE task SET status = 'done' WHERE project = %s AND key = 'make'", (pid,))
    conn.execute(
        "UPDATE task SET status = 'running', assignee = 'checker' WHERE project = %s AND key = 'check'", (pid,)
    )
    conn.commit()
    final = {t.key: t for t in engine.run(conn, project, services.registry(), tmp_path)}
    assert final["check"].status == "failed" and "interrupted" in (final["check"].error or "")
    engine.retry(conn, project, "check", "boss")
    assert services.calls == []  # make was done: not repeated


def test_a_retried_task_keeps_its_earlier_attempt_and_later_tasks_see_only_the_latest(
    conn: Connection, tmp_path: Path
) -> None:
    services, project = setup(conn, tmp_path)
    attempts: list[int] = []

    def flaky_make(ctx: ServiceContext) -> ServiceResult:
        attempts.append(1)
        out = ctx.workdir / "part.txt"
        out.write_text("a part\n" if len(attempts) > 1 else "a broken part\n", encoding="utf-8")
        return ServiceResult(ok=len(attempts) > 1, outputs={"part.txt": out}, version=f"make {len(attempts)}")

    registry = {**services.registry(), "make": flaky_make}
    assert {t.key: t.status for t in engine.run(conn, project, registry, tmp_path)}["make"] == "failed"
    engine.retry(conn, project, "make", "boss")
    final = {t.key: t for t in engine.run(conn, project, registry, tmp_path)}
    assert (final["make"].attempt, final["make"].status, final["check"].status) == (2, "done", "done")
    rows = [(r["name"], r["attempt"], r["version"]) for r in engine.provenance(conn, project)]
    assert rows == [("part.txt", 1, "make 1"), ("part.txt", 2, "make 2")]  # the failed attempt stays recorded


def test_an_input_file_changed_after_it_was_recorded_is_refused(conn: Connection, tmp_path: Path) -> None:
    services, project = setup(conn, tmp_path)
    pid = engine.find_project(conn, project)["id"]
    engine.run(conn, project, {"make": services.make}, tmp_path)  # check is not registered: it fails
    (tmp_path / engine.find_project(conn, project)["directory"] / "make" / "1" / "part.txt").write_text("tampered\n")
    engine.retry(conn, project, "check", "boss")
    engine.run(conn, project, services.registry(), tmp_path)
    check = engine.get_task(conn, pid, "check")
    assert check.status == "failed" and "changed or missing" in (check.error or "")
    assert services.calls == ["make"]  # the check service never saw the tampered file


def test_the_configured_organisation_and_workflows_are_valid_and_their_services_registered() -> None:
    from iaiep.work.services import registered
    from iaiep.work.workflow import find

    root = Path(__file__).parents[2] / "config"
    org = Organisation.load(root / "organisation.toml")
    services = registered()
    assert {m.service for m in org.members if m.service} <= set(services)
    flow = find(root / "workflows", "esp-hopper")
    assert {t.service for t in flow.tasks if t.service} <= set(services)
    assert {t.department for t in flow.tasks} <= {d.id for d in org.departments}
