# ADR-0018: Experimental MCP server (read-only and what-if)

- **Status:** Accepted as an experiment (product owner, 1 Dec 2026); version 0.x, no stability promise
- **Date:** 2026-12-01
- **Related:** v4 §8 (agent definitions: approved tools and MCP servers), §9.3 (MCP and service interfaces), §9.4, §12 (audit); Appendix C.1 (D-15 confidential data), C.2 (D-16 model routing); ADR-0006, ADR-0007, ADR-0014, ADR-0017

## Context

The product owner asked what an MCP server for the platform would give, and whether it is too early for one. Advantages:

- any MCP client (an assistant in VS Code, a local agent) can use the platform through typed tools instead of shell commands;
- questions such as "what if the hopper were 9 m long?" are answered by the deterministic build and checks, not by a model guessing (ADR-0006, v4 §9.4);
- it tests whether this interface should become the base of the VS Code engineering manager (ADR-0014).

It is too early for a full server:

- records are TOML files today and move to the EKM store in Phase 2 (ADR-0012);
- relationships are not yet explicit (G-4), and the plan schema is still changing;
- the platform cannot yet enforce which data may go to which model route through an MCP client;
- write, approval, workflow and FreeCAD tools need permissions, audit and human confirmation (v4 §9.3), which are not designed yet.

## Decision

1. **Experimental server `iaiep-mcp`, version 0.x** (`src/iaiep/mcp_server.py`, MCP Python SDK 2.x). The server runs over stdio only, started by the client on the same machine, and offers no network transport.
2. **Read-only and what-if tools only**, at the level of operations that survive the move to the EKM store. Their MCP names carry the prefix `iaiep_` (for example `iaiep_explain_value`):

   | Tool | What it does |
   |:---|:---|
   | `list_content` | records, patterns, rule packages, library items and designation policies, with ID, version, approval and classification |
   | `validate_record` | composes the record with its pattern, derives the values and builds the plan; reports what failed, the assumed values and the unapproved rules |
   | `explain_value` | a parameter's value, unit, status and source, or the rule and inputs that derived it, and what depends on it |
   | `plan_summary` | parts by role, masses, sub-assemblies and overall size of the plan, optionally with changed parameters (what-if) |
   | `compare_variant` | the base plan against one with changed parameters: parts added, removed and changed, mass, rules that fail |

   All tools are marked read-only. None writes files, starts FreeCAD, runs a workflow or approves anything.
3. **Public data only.** A record is named by its file name in the domain packages' example directories, not by a path. Records, library items and rule packages whose classification is not `public` are refused, and no extra directories (such as the confidential `data/reference/`) are loaded. This holds until model-route classification can be enforced for MCP clients (D-15, D-16).
4. **Errors name their cause.** A refused input (a path instead of a file name, a record that is not public or not an EKM record, an unknown parameter) returns a tool error with the reason and close matches. An invalid design is an answer, not an error: `ok` is false and `error` carries the builder's message, the same as `iaiep-build`.
5. **Logging** goes to stderr; MCP clients show it. Writing tool calls to the event log (ADR-0014) comes with the non-experimental server.
6. **The try-out decides** whether this interface becomes the engineering manager's: the product owner uses it in VS Code (`.vscode/mcp.json`) on the synthetic examples.

## Not in this version

Writing or proposing changes to records, rules or the library; approval and release; workflow tasks; FreeCAD builds (they take minutes and need background jobs); confidential data; authentication for remote clients.

## Consequences

- The tools wrap the existing build and checks; no logic is duplicated, so the answers are the same as `iaiep-build` without FreeCAD.
- Changing a tool's inputs or outputs is allowed while the version is 0.x, but must be noted in this ADR.
- A non-experimental server needs a new ADR covering permissions per role (the `<resource>.<action>` vocabulary), audit in the event log, classification of model routes, background jobs for FreeCAD, and human confirmation of high-impact operations (v4 §9.3).

## Progress

**1 Dec 2026: version 0.1.0 built.** `src/iaiep/mcp_server.py`, MCP Python SDK 2.3 (`mcp>=2.3,<3`), entry point `iaiep-mcp`, VS Code configuration `.vscode/mcp.json`. Tested in-process (`tests/unit/test_mcp_server.py`) and over stdio with the SDK's client: the five tools answer on the synthetic records, refusals arrive with their reason, and a confidential record is refused. Waiting for the product owner's try-out.
