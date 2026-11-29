"""The work engine: projects from workflows, task assignment, permission checks, artifacts and events (ADR-0014).

Every state change is committed at once, so a stopped run resumes where it was; tasks found ``running`` at start
were interrupted and are marked failed (they can be retried). Every refusal is written to the event log before it
is raised.
"""

import hashlib
import logging
import shutil
import traceback
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast
from uuid import UUID

from psycopg.types.json import Jsonb

from iaiep.db import Connection
from iaiep.org import permissions
from iaiep.work.services import Service, ServiceContext, ServiceResult
from iaiep.work.workflow import Workflow

log = logging.getLogger(__name__)
FINISHED = ("done", "approved")


class Refused(Exception):
    """An action that the organisation's rules do not permit (logged as a ``refused`` event)."""


@dataclass(frozen=True)
class Task:
    id: UUID
    project: UUID
    key: str
    title: str
    department: str
    permission: str
    service: str | None
    gate: bool
    verifies: list[str]
    depends_on: list[str]
    status: str
    assignee: str | None
    attempt: int
    error: str | None
    result: dict[str, Any] | None


def _task(row: dict[str, object]) -> Task:
    fields: dict[str, Any] = {f: row[f] for f in Task.__dataclass_fields__}
    return Task(**fields)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def event(
    conn: Connection, actor: str, action: str, project: UUID | None = None, task: UUID | None = None, **detail: Any
) -> None:
    conn.execute(
        "INSERT INTO event (project, task, actor, action, detail) VALUES (%s, %s, %s, %s, %s)",
        (project, task, actor, action, Jsonb(detail)),
    )
    log.debug("event %s by %s %s", action, actor, detail or "")


def refuse(conn: Connection, actor: str, reason: str, project: UUID | None = None, task: UUID | None = None) -> Refused:
    event(conn, actor, "refused", project, task, reason=reason)
    conn.commit()
    log.warning("refused (%s): %s", actor, reason)
    return Refused(reason)


def member(conn: Connection, member_id: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM org_member WHERE id = %s", (member_id,)).fetchone()
    if row is None:
        raise refuse(conn, member_id, f"unknown member {member_id!r}")
    return cast(dict[str, Any], row)


# --- projects ------------------------------------------------------------------------------------------------------


def create_project(
    conn: Connection,
    workflow: Workflow,
    name: str,
    parameters: dict[str, str],
    created_by: str,
    base_dir: Path,
    classification: str = "confidential",
    root: Path | None = None,
) -> UUID:
    """A new project with the workflow's tasks, all pending. Project data is confidential unless stated (C.1). The
    SHA-256 of every parameter that names a file (relative to ``root``) is recorded, so provenance starts at the
    project's input files."""
    member(conn, created_by)
    if "project.create" not in permissions(conn, created_by):
        raise refuse(conn, created_by, f"{created_by} may not create projects (needs project.create)")
    missing = [p for p in workflow.required_parameters if p not in parameters]
    unknown = [p for p in parameters if p not in workflow.required_parameters + workflow.optional_parameters]
    if missing or unknown:
        raise ValueError(f"workflow {workflow.id}: missing parameters {missing}, unknown parameters {unknown}")
    project_id = uuid.uuid4()
    directory = base_dir / f"{name}-{project_id.hex[:8]}"
    with conn.transaction():
        conn.execute(
            "INSERT INTO project (id, name, workflow, workflow_version, domain, data_classification, directory, "
            "parameters, created_by) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                project_id,
                name,
                workflow.id,
                workflow.version,
                workflow.domain,
                classification,
                str(directory),
                Jsonb(parameters),
                created_by,
            ),
        )
        for position, t in enumerate(workflow.tasks):
            conn.execute(
                "INSERT INTO task (id, project, key, position, title, department, permission, service, gate, verifies, "
                "depends_on, status) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending')",
                (
                    uuid.uuid4(),
                    project_id,
                    t.key,
                    position,
                    t.title,
                    t.department,
                    t.permission,
                    t.service,
                    t.gate,
                    t.verifies,
                    t.depends_on,
                ),
            )
        base = root or Path.cwd()
        files = {k: sha256(base / v) for k, v in parameters.items() if (base / v).is_file()}
        event(
            conn,
            created_by,
            "project.created",
            project_id,
            workflow=f"{workflow.id}@{workflow.version}",
            name=name,
            parameters=parameters,
            parameter_files_sha256=files,
        )
    log.info("project %s created (%s) by %s: %s", name, project_id, created_by, directory)
    return project_id


def find_project(conn: Connection, ref: str) -> dict[str, Any]:
    """A project by name or by (a prefix of) its ID; the newest one if a name is used twice."""
    row = conn.execute(
        "SELECT * FROM project WHERE name = %s OR id::text LIKE %s ORDER BY created_at DESC LIMIT 1", (ref, ref + "%")
    ).fetchone()
    if row is None:
        raise ValueError(f"no project {ref!r}")
    return cast(dict[str, Any], row)


def tasks(conn: Connection, project: UUID) -> list[Task]:
    """The project's tasks in workflow order."""
    return [_task(r) for r in conn.execute("SELECT * FROM task WHERE project = %s ORDER BY position", (project,))]


def get_task(conn: Connection, project: UUID, key: str) -> Task:
    row = conn.execute("SELECT * FROM task WHERE project = %s AND key = %s", (project, key)).fetchone()
    if row is None:
        raise ValueError(f"project has no task {key!r}")
    return _task(row)


def _set(conn: Connection, task: Task, status: str, actor: str, **fields: Any) -> None:
    sets = ", ".join(f"{k} = %s" for k in fields)
    values = [Jsonb(v) if k == "result" else v for k, v in fields.items()]
    conn.execute(
        f"UPDATE task SET status = %s, updated_at = now(){', ' + sets if sets else ''} WHERE id = %s".encode(),
        (status, *values, task.id),
    )
    event(
        conn,
        actor,
        f"task.{status}",
        task.project,
        task.id,
        key=task.key,
        **{k: v for k, v in fields.items() if k != "result"},
    )


# --- running ---------------------------------------------------------------------------------------------------


def recover(conn: Connection, project: UUID) -> list[str]:
    """Tasks still marked running were interrupted (the process stopped): mark them failed."""
    found = [t for t in tasks(conn, project) if t.status == "running"]
    for t in found:
        _set(conn, t, "failed", "system", error="interrupted: the run stopped while the task was running")
    conn.commit()
    return [t.key for t in found]


def _promote(conn: Connection, project: UUID) -> None:
    all_tasks = tasks(conn, project)
    status = {t.key: t.status for t in all_tasks}
    for t in all_tasks:
        if t.status == "pending" and all(status[d] in FINISHED for d in t.depends_on):
            _set(conn, t, "awaiting_approval" if t.gate else "ready", "system")
    conn.commit()


def _producers(conn: Connection, task: Task) -> dict[str, str]:
    """Departments of the members who produced the tasks this one verifies."""
    if not task.verifies:
        return {}
    rows = conn.execute(
        "SELECT t.key, m.department FROM task t JOIN org_member m ON m.id = t.assignee "
        "WHERE t.project = %s AND t.key = ANY(%s)",
        (task.project, task.verifies),
    ).fetchall()
    return {cast(str, r["key"]): cast(str, r["department"]) for r in rows}


def check_assignee(conn: Connection, task: Task, member_id: str, domain: str) -> str | None:
    """Why ``member_id`` may not do ``task``, or None."""
    m = member(conn, member_id)
    if task.permission not in permissions(conn, member_id):
        return f"{member_id} lacks permission {task.permission}"
    if m["department"] != task.department:
        return f"{member_id} belongs to {m['department']}, the task to {task.department}"
    if domain not in m["competencies"]:
        return f"{member_id} has no competency in {domain}"
    if task.service is not None and m["service"] != task.service:
        return f"{member_id} does not run service {task.service}"
    same = sorted(k for k, d in _producers(conn, task).items() if d == m["department"])
    if same:
        return f"{member_id} is in the department that produced {', '.join(same)}: verification must be independent"
    return None


def _assign(conn: Connection, task: Task, domain: str) -> str | None:
    candidates = [
        r["id"]
        for r in conn.execute(
            "SELECT id FROM org_member WHERE kind = 'agent' AND service = %s ORDER BY id", (task.service,)
        )
    ]
    reasons = []
    for c in candidates:
        why = check_assignee(conn, task, cast(str, c), domain)
        if why is None:
            return cast(str, c)
        reasons.append(why)
    _set(
        conn,
        task,
        "failed",
        "system",
        error="no member may do this task: " + ("; ".join(reasons) or "no agent runs the service"),
    )
    conn.commit()
    return None


def _inputs(conn: Connection, task: Task, attempt: int, root: Path) -> dict[str, Path]:
    """Artifacts of the latest attempt of the finished tasks of the project; refuses if a file changed since it
    was recorded."""
    rows = conn.execute(
        "SELECT a.id, a.name, a.path, a.sha256, t.key FROM artifact a JOIN task t ON t.id = a.task "
        "WHERE a.project = %s AND t.status IN ('done', 'approved') AND a.attempt = t.attempt",
        (task.project,),
    ).fetchall()
    inputs = {}
    for r in rows:
        path = root / cast(str, r["path"])
        if not path.is_file() or sha256(path) != r["sha256"]:
            raise refuse(
                conn,
                "system",
                f"artifact {r['key']}/{r['name']} changed or missing since it was recorded",
                task.project,
                task.id,
            )
        conn.execute(
            "INSERT INTO task_input (task, attempt, artifact, sha256) VALUES (%s, %s, %s, %s)",
            (task.id, attempt, r["id"], r["sha256"]),
        )
        inputs[f"{r['key']}/{r['name']}"] = path
    return inputs


def _execute(conn: Connection, task: Task, agent: str, service: Service, project: dict[str, Any], root: Path) -> None:
    _set(conn, task, "running", agent, assignee=agent, attempt=task.attempt + 1)
    conn.commit()
    attempt = task.attempt + 1
    try:
        inputs = _inputs(conn, task, attempt, root)
    except Refused as exc:
        _set(conn, task, "failed", "system", error=str(exc))
        conn.commit()
        log.error("task %s FAILED: %s", task.key, exc)
        return
    workdir = root / project["directory"] / task.key / str(attempt)
    shutil.rmtree(workdir, ignore_errors=True)
    workdir.mkdir(parents=True)
    ctx = ServiceContext(
        project_id=project["id"],
        project=project["name"],
        task=task.key,
        parameters=project["parameters"],
        inputs=inputs,
        workdir=workdir,
        root=root,
    )
    conn.commit()
    log.info("%s runs %s (%s) for task %s", agent, task.service, task.title, task.key)
    try:
        result = service(ctx)
    except Exception as exc:  # a failing service fails its task; the run continues with other tasks
        log.debug("service %s raised:\n%s", task.service, traceback.format_exc())
        result = ServiceResult(ok=False, message=f"{type(exc).__name__}: {exc}")
    with conn.transaction():
        for name, path in result.outputs.items():
            digest = sha256(path)
            conn.execute(
                "INSERT INTO artifact (id, project, task, attempt, name, path, sha256, producer_version) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    uuid.uuid4(),
                    task.project,
                    task.id,
                    attempt,
                    name,
                    str(path.relative_to(root)),
                    digest,
                    result.version,
                ),
            )
            event(conn, agent, "artifact.created", task.project, task.id, name=name, attempt=attempt, sha256=digest)
        outcome = {"summary": result.summary, "version": result.version, "message": result.message}
        if result.ok:
            _set(conn, task, "done", agent, result=outcome)
        else:
            _set(conn, task, "failed", agent, result=outcome, error=result.message or "the service reported a failure")
    log.log(
        logging.INFO if result.ok else logging.ERROR,
        "task %s %s: %s",
        task.key,
        "done" if result.ok else "FAILED",
        result.message or result.summary,
    )


def run(conn: Connection, project_ref: str, services: dict[str, Service], root: Path) -> list[Task]:
    """Run the project's agent tasks until none is ready; returns the tasks' final states."""
    project = find_project(conn, project_ref)
    pid = project["id"]
    interrupted = recover(conn, pid)
    if interrupted:
        log.warning("interrupted tasks marked failed (retry them): %s", ", ".join(interrupted))
    domain = cast(str, project["domain"])
    while True:
        _promote(conn, pid)
        ready = [t for t in tasks(conn, pid) if t.status == "ready" and t.service is not None]
        if not ready:
            break
        task = ready[0]
        service = services.get(cast(str, task.service))
        if service is None:
            _set(conn, task, "failed", "system", error=f"service {task.service} is not registered")
            conn.commit()
            continue
        agent = _assign(conn, task, domain)
        if agent is not None:
            _execute(conn, task, agent, service, project, root)
    final = tasks(conn, pid)
    waiting = [t.key for t in final if t.status == "awaiting_approval"]
    if waiting:
        log.info("waiting for a human decision: %s", ", ".join(waiting))
    return final


# --- human decisions and retries ---------------------------------------------------------------------------------


def decide(conn: Connection, project_ref: str, key: str, member_id: str, approve: bool, comment: str = "") -> Task:
    """A human approves or rejects a gate task."""
    project = find_project(conn, project_ref)
    task = get_task(conn, project["id"], key)
    m = member(conn, member_id)
    if not task.gate:
        raise refuse(conn, member_id, f"task {key} is not a decision gate", task.project, task.id)
    if m["kind"] != "human":
        raise refuse(conn, member_id, f"{member_id} is an AI agent: approval is human authority", task.project, task.id)
    if task.permission not in permissions(conn, member_id):
        raise refuse(conn, member_id, f"{member_id} lacks permission {task.permission}", task.project, task.id)
    if task.status != "awaiting_approval":
        raise refuse(conn, member_id, f"task {key} is {task.status}, not awaiting approval", task.project, task.id)
    with conn.transaction():
        _set(
            conn,
            task,
            "approved" if approve else "rejected",
            member_id,
            assignee=member_id,
            result={"comment": comment, "decision": "approved" if approve else "rejected"},
        )
    log.info(
        "%s %s task %s%s", member_id, "approved" if approve else "rejected", key, f": {comment}" if comment else ""
    )
    return get_task(conn, task.project, key)


def retry(conn: Connection, project_ref: str, key: str, member_id: str) -> Task:
    """Put a failed agent task back to ready. Needs a member who could do the task or who manages projects."""
    project = find_project(conn, project_ref)
    task = get_task(conn, project["id"], key)
    member(conn, member_id)
    allowed = permissions(conn, member_id)
    if task.permission not in allowed and "project.create" not in allowed:
        raise refuse(conn, member_id, f"{member_id} may not retry task {key}", task.project, task.id)
    if task.status != "failed" or task.gate:
        raise refuse(
            conn, member_id, f"task {key} is {task.status}; only failed agent tasks are retried", task.project, task.id
        )
    with conn.transaction():
        _set(conn, task, "ready", member_id, error=None)
    return get_task(conn, task.project, key)


def history(conn: Connection, project_ref: str) -> list[dict[str, Any]]:
    project = find_project(conn, project_ref)
    return [
        cast(dict[str, Any], r)
        for r in conn.execute(
            "SELECT e.at, e.actor, e.action, t.key AS task, e.detail FROM event e LEFT JOIN task t ON t.id = e.task "
            "WHERE e.project = %s ORDER BY e.id",
            (project["id"],),
        )
    ]


def provenance(conn: Connection, project_ref: str) -> list[dict[str, Any]]:
    """For every artifact: the task, the member, when, the inputs (with hashes) and the service version (A4)."""
    project = find_project(conn, project_ref)
    rows = conn.execute(
        "SELECT a.name, a.attempt, a.sha256, a.created_at, t.key AS task, t.assignee, t.service, "
        "a.producer_version AS version, "
        "COALESCE((SELECT array_agg(it.key || '/' || ia.name || '@' || left(i.sha256, 12) ORDER BY it.key, ia.name) "
        "  FROM task_input i JOIN artifact ia ON ia.id = i.artifact JOIN task it ON it.id = ia.task "
        "  WHERE i.task = t.id AND i.attempt = a.attempt), '{}') AS inputs "
        "FROM artifact a JOIN task t ON t.id = a.task WHERE a.project = %s ORDER BY a.created_at, a.name",
        (project["id"],),
    )
    return [cast(dict[str, Any], r) for r in rows]
