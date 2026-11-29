# ADR-0014: Phase 1 – organisational foundation (design and acceptance criteria)

- **Status:** Accepted
- **Date:** 2026-11-29
- **Related:** v4 §4 (EOM), §7.1, §8 (agents, skills, tasks), §11.1–11.2, §12.2–12.3, §14 Phase 1, AD-01–AD-03, AD-11, AD-12; ADR-0006, ADR-0012, ADR-0013

## Context

v4 Phase 1 implements "EOM, departments, agent roles, projects, tasking, permissions and audit", with the outcome "a working virtual engineering organisation with controlled project workflows" (§14). Phase 0 is complete. The product owner decided (29 Nov):
- **Demo:** an ESP hopper project moving through the departments, reusing the existing pipeline as tasks.
- **Interface:** none yet; debug messages are enough. The final product will be a modified VS Code, an "engineering manager".
- **Agents:** use the local Ollama server.
- **Users:** a local demo where you pick a person; no login.

## Decision

1. **The organisation is data.** `config/organisation.toml` defines:
   - departments
   - roles, each with permissions from the platform vocabulary
   - members, human or agent, with roles, competencies (equipment domains) and, for agents, the service they run

   It is loaded into PostgreSQL (`iaiep-org load`) and validated:
   - **Approval and release permissions are only allowed for humans** (v4 §4.4, AD-12): an agent role that holds them is refused.
   - Every member's department exists.
   - Every service an agent names is registered.
2. **Work is durable records in PostgreSQL** (v4 §8.4, §12.3; ADR-0012).
   - **Projects** are instantiated from a workflow template held as data (`config/workflows/*.toml`).
   - **Tasks** carry a type, the department and permission they need, dependencies, status (`pending` → `ready` → `running` → `done`, or `failed`; approval gates add `awaiting_approval` → `approved` or `rejected`), the assignee and the result.
   - **Artifacts** are files under the project directory, recorded with path, SHA-256 and producing task.
   - An **append-only event log** records who did what, when, with which inputs and versions. A database trigger refuses updates and deletes.
3. **Agents are members that run a service.** A service is a Python callable registered by ID. Domain packages register theirs through the entry-point group `iaiep.services`, so the core knows no equipment. Services receive the task, its input artifacts and a work directory, and return output artifacts and a summary. Agents use the model only where a skill needs it: the intake service runs the requirement-analysis skill on the local Ollama server (ADR-0006), or replays a recorded response for tests. The other services are deterministic (v4 §8.3).
4. **Permissions are checked on every action** and every refusal is logged:
   - the assignee must hold the task's permission
   - **verification** must be done by a member of a department other than the one that produced the verified artifacts (AD-11)
   - **approval** needs a human with the approval permission (AD-12)
5. **The orchestrator** (`iaiep-org run`) repeats: release tasks whose dependencies are done, assign each ready task to a member with the required permission and competency, run its service, record the result. Tasks still `running` at start-up are marked `failed` ("interrupted") and can be retried (`iaiep-org retry`). Humans act through `iaiep-org approve|reject TASK --as MEMBER`. Output is Python logging at debug level.
6. **First workflow `esp-hopper`:**
   1. Intake (Engineering/Project Management, requirement-analysis skill)
   2. Sizing and design (Mechanical: input set from the extraction, sizing rules and the engineering owner's decisions file)
   3. CAD (CAD department: hopper pipeline on the FreeCAD worker)
   4. Independent verification (Quality & Verification: re-evaluates the checks and key values from the produced artifacts, independent of the producing departments)
   5. Approval gate (engineering owner, human)
7. **No message broker.** Coordination goes through the task and event tables. The NATS service in the dev container, a remnant of spec v3.0, is removed. The dev container's default model becomes `qwen3:30b-a3b-16k` with `LLM_CONTEXT_TOKENS=16384`, as Ollama needs (ADR-0006).
8. **Database code:** psycopg 3, plain SQL, forward-only numbered migrations (`iaiep-db migrate`), and no ORM.

## Acceptance criteria (Phase 1)

| ID | Criterion |
|:---|:---|
| A1 | The organisation loads from data. An invalid organisation (an agent with approval rights, an unknown department or service) is refused with a clear message. |
| A2 | An `esp-hopper` project runs end to end (intake → design → CAD → verification → human approval), with intake on the local Ollama model at least once. Every step is a task with assignee, status, input and output artifacts (with SHA-256) and events. |
| A3 | Permissions are enforced and logged as refusals: an agent cannot approve, a producing department cannot verify its own output, and a member without the right permission cannot act. |
| A4 | The event log answers, for every output: which task, which member, when, which inputs (hashes) and which service or skill version. Updating or deleting events fails. |
| A5 | A run stopped in the middle resumes: done tasks are not repeated, and an interrupted task is reported and can be retried. |
| A6 | CI runs the database tests against a PostgreSQL service. The FreeCAD worker and live model runs stay outside CI, as now. |

## Consequences

- The VS Code-based engineering manager (product owner's target) will be a client of the same database and services. Its design is a later ADR; nothing in Phase 1 depends on a user interface.
- Real login, multiple users and project isolation come later (v4 §12.2). The local demo trusts the `--as` member.
- The existing CLIs (`iaiep-tsd-extract`, `iaiep-hopper-size`, `iaiep-hopper`) stay usable on their own; the services wrap them.
