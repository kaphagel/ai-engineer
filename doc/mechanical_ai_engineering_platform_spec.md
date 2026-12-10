> **Status in IAIEP (ADR-0028):** a design input for the CAD and simulation part of IAIEP, ranking below the
> governing [IAIEP_System_Description_v4.0.md](IAIEP_System_Description_v4.0.md) and the ADRs. Adopted: change
> requests and revisions, semantic geometry references, stale-drawing detection, geometry and simulation validation.
> Not adopted: the technology stack, the roadmap and acceptance criteria, CAD-IR as a separate schema (it maps onto
> the EKM record) and the appended standards portfolio. Where this document and v4 or an ADR differ, they govern.

# Mechanical Engineering AI Workbench
## System Architecture and Implementation Specification

**Document type:** Software / system requirements specification  
**Version:** 0.1 – Initial implementation baseline  
**Status:** Proposed architecture for AI-assisted mechanical engineering  
**Intended audience:** AI coding agents, software architects, developers, engineering-domain reviewers  
**Primary operating model:** Human-supervised engineering assistant  
**Deployment model:** Hybrid (local engineering execution and data; optional cloud AI inference)  
**Initial engineering domain:** Mechanical engineering  
**Initial CAD engine:** FreeCAD  
**Initial analysis tools:** CalculiX (FEA), OpenFOAM (CFD), Python scientific stack

---

# 1. Purpose

This document specifies a modular platform called the **Mechanical Engineering AI Workbench**. The platform enables an engineer to describe a mechanical engineering task in natural language and use AI assistance to research, calculate, create and modify parametric CAD models, prepare and execute simulations, validate results, and produce traceable engineering deliverables.

The platform is not intended to be a chatbot that merely generates plausible explanations. It must connect AI reasoning to deterministic engineering tools, structured design data, simulation software, source documents, validation procedures and human approval.

The first release is an **assistant**, not an autonomous engineer. It may analyse requirements, propose designs, generate artifacts and prepare simulation jobs. Actions with meaningful engineering consequences must be reviewable and, where configured, explicitly approved by a human.

The system must be extensible to additional CAD engines, solvers and engineering disciplines without requiring a redesign of the core application.

# 2. Product goals

## 2.1 Primary goals

1. Provide a project-oriented workspace for mechanical engineering tasks.
2. Maintain a structured, machine-readable representation of engineering designs.
3. Preserve parametric design intent rather than relying only on boundary geometry.
4. Allow AI to propose controlled, auditable changes to CAD models and drawings.
5. Integrate engineering applications through isolated, versioned workers.
6. Connect requirements to parameters, features, geometry and verification evidence.
7. Execute engineering workflows as reproducible dependency graphs.
8. Keep project data and engineering execution local by default, while allowing approved cloud model use.
9. Record provenance for AI outputs, calculations, source documents, simulations and revisions.
10. Make uncertainty, assumptions, warnings and failed checks visible.

## 2.2 Non-goals for the initial release

The first release will not:
- Certify designs or replace a qualified engineer's professional judgement.
- Automatically release safety-critical designs for manufacture.
- Guarantee reconstruction of original design intent from imported STEP/IGES geometry.
- Train a new foundation model.
- Implement a complete general-purpose CAD kernel.
- Support every commercial CAD format or solver.
- Execute arbitrary AI-generated code directly on the host.
- Require Kubernetes or a distributed microservice platform.
- Optimise complex designs without human-defined objectives, constraints and acceptance criteria.

# 3. Users and operating assumptions

## 3.1 Primary user

A mechanical engineer or technically capable engineering user who can review requirements, assumptions, CAD geometry, simulation setup and engineering results.

## 3.2 Operating assumptions

- The user works with projects containing requirements, documents, CAD models, drawings, calculations and simulation results.
- Engineering data may be confidential.
- Some AI inference may use a cloud provider, but local-only operation must remain possible for configured projects.
- FreeCAD is the initial parametric CAD authority for native models.
- OpenFOAM and CalculiX are external engineering applications invoked by workers.
- Python is used for scientific computing and tool integration.
- Go is used for the primary backend and workflow orchestration.
- React and TypeScript are used for the web frontend.
- Docker Compose is the initial deployment method.

# 4. Core design principles

1. **Engineering data is authoritative; language-model output is not.** A model suggestion must be converted into a typed proposal and validated.
2. **Design intent first.** Preserve parameters, sketches, constraints, features and relationships whenever available.
3. **No silent divergence.** CAD-IR, native CAD documents and released exchange artifacts must have explicit synchronization and revision status.
4. **Stable identity.** Use persistent application-level IDs. Do not rely solely on CAD face or edge indices.
5. **Explicit units.** Every physical quantity must have a unit or a clearly defined dimensionless type.
6. **Traceability.** Requirements must link to design elements and verification evidence.
7. **Reproducibility.** Record tool versions, inputs, settings, environment and outputs for each run.
8. **Human control.** The user can inspect proposed changes, approve gated actions, cancel jobs and restore prior revisions.
9. **Fail visibly.** Uncertain references, failed recomputes, invalid geometry and failed simulations must not be reported as successful.
10. **Modular tools.** The orchestration layer calls tool adapters through stable contracts.
11. **Least privilege.** Workers receive only the files, resources and network access required for a job.
12. **Incremental delivery.** Build a small end-to-end vertical slice before adding broad capabilities.

# 5. High-level architecture

The system consists of the following logical subsystems:

1. Web Workbench (React/TypeScript)
2. Go API and application backend
3. Engineering Coordinator and workflow DAG engine
4. AI Gateway and model router
5. Engineering Knowledge and retrieval subsystem
6. CAD-IR and engineering design data subsystem
7. CAD adapter (initially FreeCAD)
8. Simulation adapters (initially CalculiX and later OpenFOAM)
9. Isolated worker execution environment
10. PostgreSQL metadata database
11. Qdrant vector index
12. S3-compatible artifact storage (MinIO initially)
13. Validation and verification subsystem
14. Monitoring, audit and observability

## 5.1 Logical architecture

```text
                    WEB WORKBENCH
             Projects / Chat / CAD / Jobs
                          |
                       Go API
                          |
              Engineering Coordinator
                 /       |       \
          AI Gateway   Workflow   Approval
             |          DAG        Service
       Local / Cloud      |
          Models      Tool Adapters
                         |
             +-----------+-----------+
             |           |           |
           FreeCAD    CalculiX    OpenFOAM
             |           |           |
          CAD Worker  FEA Worker  CFD Worker
             |           |           |
             +------ Artifact Store --+

  PostgreSQL: projects, requirements, tasks, revisions, metadata
  Qdrant: semantic document retrieval
  MinIO: native CAD, STEP, drawings, meshes, solver files and reports
```

## 5.2 Deployment topology

Initial deployment uses Docker Compose. The API, database, vector store, object store, AI gateway and workers run as separate containers or services. Heavy solver jobs must not run inside the API process.

A single host deployment is acceptable for development. The architecture must allow workers to move to separate compute hosts later.

# 6. Technology decisions

| Concern | Initial technology | Notes |
|---|---|---|
| Backend | Go | API, project services, orchestration, job control |
| Frontend | React + TypeScript | Engineering workbench |
| Scientific / CAD integration | Python | FreeCAD scripting, numerical work, adapters |
| Relational database | PostgreSQL | Authoritative structured metadata |
| Vector search | Qdrant | Semantic document retrieval |
| Object storage | MinIO | CAD and engineering artifacts |
| Local model runtime | llama.cpp or Ollama | Optional local inference |
| Cloud inference | Provider-neutral API adapter | Configurable, opt-in |
| CAD | FreeCAD | Initial native parametric CAD engine |
| FEA | CalculiX | Initial structural solver integration |
| CFD | OpenFOAM | Later integration |
| Scientific stack | NumPy, SciPy, pandas, Pint | Calculations and unit-aware processing |
| Containerisation | Docker / Compose | Initial execution and deployment |
| Monitoring | Prometheus + Grafana | Metrics and operational visibility |
| Version control | Git | Source code and selected text-based engineering artifacts |

Do not introduce Kubernetes, Kafka, a graph database or a large agent framework in the initial release unless a demonstrated requirement justifies it.

# 7. Functional requirements

## 7.1 Project management

The system shall:
- Create, rename, archive and list engineering projects.
- Store project description, owner, status, timestamps and configuration.
- Associate requirements, documents, CAD models, drawings, tasks, workflows, calculations, simulations and reviews with a project.
- Maintain revision history.
- Provide project-level data classification and cloud-use policy.
- Support export of a project and its referenced artifacts.

## 7.2 Requirements management

Each requirement shall have:
- Stable ID.
- Title and description.
- Requirement type (functional, dimensional, material, load, thermal, manufacturing, tolerance, safety, interface or other).
- Value and unit where applicable.
- Source and provenance.
- Priority / criticality.
- Verification method.
- Status.
- Links to parameters, features, components, drawings and verification records.

Requirements may be proposed or extracted by AI, but the user must be able to confirm, edit and approve them.

## 7.3 Engineering assistant

The assistant shall:
- Accept natural-language engineering instructions.
- Ask for missing information when it materially affects correctness.
- Summarise understood requirements and assumptions.
- Search project documents and approved knowledge sources.
- Propose calculation plans and design changes.
- Invoke approved engineering tools through adapters.
- Explain results with links to source data and artifacts.
- Distinguish facts, calculations, assumptions, estimates and model-generated hypotheses.
- Never claim that a simulation or validation succeeded unless the corresponding tool result confirms it.

## 7.4 Model routing

The AI Gateway shall provide a provider-neutral interface for:
- Local language models.
- Cloud language models.
- Vision-capable models.
- Embedding models.

Routing decisions may use task type, configured model capability, project policy, latency, cost and availability. Project policy must take precedence over convenience.

The gateway shall:
- Avoid hard-coding a single model provider into business logic.
- Record provider, model identifier and relevant inference metadata.
- Support timeouts, retry limits and error reporting.
- Support local-only project policy.
- Minimise data sent to cloud providers.
- Never send an entire project or document corpus by default.

## 7.5 Knowledge ingestion and retrieval

The subsystem shall support PDF, DOCX, TXT, Markdown, CSV and selected image-based documents. CAD files may contribute metadata and extracted text, but binary CAD geometry must be handled by CAD adapters.

Ingestion pipeline:
1. Register document and provenance.
2. Extract text and tables.
3. OCR scanned pages when needed.
4. Split content into meaningful chunks.
5. Attach page, section, source and revision metadata.
6. Generate embeddings.
7. Store chunks and vectors.
8. Preserve a link to the original artifact.

Retrieval shall support project scoping, document type filters, source ranking and citation references. Vector retrieval must not be treated as an authoritative numerical database.

## 7.6 Engineering calculations

Calculations shall be implemented as deterministic Python functions or approved calculation tools, not left to free-form language-model arithmetic.

Requirements:
- Use unit-aware quantities.
- Validate input dimensions and ranges.
- Record equations, input values, units, assumptions and outputs.
- Provide reproducible calculation records.
- Include test cases for important calculations.
- Flag use of estimated or missing material properties.

# 8. CAD-IR: canonical engineering representation

## 8.1 Purpose

CAD-IR (CAD Intermediate Representation) is the machine-readable semantic and parametric representation used by the AI and orchestration layer. It is not a replacement CAD kernel and does not directly store all B-rep geometry.

CAD-IR must represent:
- Project and model identity.
- Units and coordinate systems.
- Parameters and expressions.
- Components and assemblies.
- Sketches and geometric constraints.
- Parametric features and feature dependencies.
- Semantic geometry references.
- Materials and physical properties.
- Engineering constraints.
- Requirements traceability.
- Drawing documents and annotations.
- Validation state and provenance.

## 8.2 Authority and synchronization rules

For an AI-created native FreeCAD model:
- CAD-IR is the approved design specification.
- The FreeCAD document is the geometry execution and native-editing artifact.
- The adapter records synchronization status and recomputation results.
- Exported STEP/DXF/PDF files are derived deliverables.

For an imported native FreeCAD model:
- The FreeCAD document is the initial source of parametric truth.
- CAD-IR is extracted and synchronised from the native document.
- The user is asked to confirm inferred semantics where necessary.

For imported STEP/IGES:
- The imported geometry is authoritative for shape.
- Original feature history and design intent are considered unavailable unless independently recovered.
- CAD-IR records extracted geometry facts separately from inferred design intent.
- The system must not invent original sketch constraints or manufacturing intent.

## 8.3 CAD-IR top-level structure

Recommended top-level fields:

```json
{
  "schema_version": "1.0",
  "document_type": "cad_model",
  "id": "model-uuid",
  "project_id": "project-uuid",
  "name": "Mounting bracket",
  "revision": 1,
  "units": {},
  "coordinate_systems": [],
  "parameters": [],
  "materials": [],
  "components": [],
  "features": [],
  "constraints": [],
  "relationships": [],
  "requirements_refs": [],
  "drawings_refs": [],
  "geometry_refs": [],
  "validation": {},
  "provenance": {}
}
```

The production schema must be versioned and validated using JSON Schema or an equivalent typed schema. Unknown fields should be handled according to an explicit compatibility policy.

## 8.4 Parameter object

Every parameter must have a stable ID, name, type, value, unit, modifiability and provenance.

Example:

```json
{
  "id": "param-plate-thickness",
  "name": "plate_thickness",
  "type": "length",
  "value": 8.0,
  "unit": "mm",
  "modifiable": true,
  "expression": null,
  "source": "user_requirement"
}
```

Supported parameter types should include:
- Length
- Area
- Volume
- Angle
- Mass
- Density
- Force
- Pressure
- Temperature
- Time
- Speed
- Dimensionless
- Boolean
- Enumerated value

The parameter engine must use a unit library such as Pint or an equivalent dimensional-analysis implementation. Unit conversion must be explicit and tested.

## 8.5 Expressions

Parameters may depend on other parameters:

```text
hole_spacing = bracket_width - 30 mm
left_hole_x = -hole_spacing / 2
right_hole_x = hole_spacing / 2
```

Expressions must be parsed using a safe expression grammar. Do not use unrestricted `eval()` or execute arbitrary model-generated code to evaluate expressions.

The expression engine must detect:
- Unknown references.
- Circular dependencies.
- Unit incompatibility.
- Division by zero.
- Invalid values.
- Dependency recomputation order.

## 8.6 Feature model

A feature must include:
- Stable ID.
- Feature type.
- Human-readable name.
- Component reference.
- Input references.
- Parameter references.
- Dependency references.
- Coordinate / attachment references.
- Suppression state.
- Recompute status.
- Provenance.

Initial feature types:
- Sketch
- Pad / extrusion
- Pocket / cut
- Revolution
- Loft
- Sweep
- Fillet
- Chamfer
- Hole
- Pattern
- Mirror
- Boolean union
- Boolean cut
- Boolean intersection
- Datum plane
- Datum axis
- Reference geometry
- Imported solid

The schema should permit tool-specific extension fields without making the core model dependent on FreeCAD internals.

## 8.7 Sketch representation

Sketches must support:
- 2D geometry entities.
- Lines, arcs, circles, ellipses and supported splines.
- Coincident, horizontal, vertical, parallel, perpendicular, tangent, equal, concentric, symmetry and dimensional constraints.
- External geometry references where supported.
- Fully constrained / under-constrained / over-constrained status.
- Solver diagnostics.

The CAD adapter remains responsible for translating CAD-IR sketch data to the target CAD engine's API.

## 8.8 Constraint representation

Constraints must distinguish:
- Dimensional constraints.
- Geometric constraints.
- Positional constraints.
- Symmetry constraints.
- Functional engineering constraints.
- Manufacturing constraints.
- Tolerances.
- Fixed / preserve constraints.

Each constraint must have a stable ID, target references, expression or value, unit if applicable, priority, source and validation method.

## 8.9 Semantic relationship graph

Relationships must use stable IDs and typed edges.

Initial relationship types:
- `contains`
- `depends_on`
- `constrained_by`
- `connected_to`
- `supports_load`
- `manufactured_by`
- `derived_from`
- `verified_by`
- `interfaces_with`
- `preserves`
- `references`

A graph representation may initially be stored in PostgreSQL tables or JSONB. A separate graph database is not required for the first release.

## 8.10 Stable semantic geometry references

Do not rely only on transient face or edge indices such as `Face3` or `Edge12`.

Provide application-level semantic references such as:
- `surface-base-top`
- `interface-mounting-wall`
- `axis-hole-pattern`
- `datum-main-plane`

The CAD adapter should maintain a mapping between semantic references and current CAD topology. It may use feature history, datum geometry, sketch references, geometric signatures and other supported methods.

If a semantic reference becomes ambiguous after recomputation, mark it unresolved and stop dependent operations. Never silently attach to a guessed face or edge.

# 9. Drawing document representation

A technical drawing is a separate document linked to a model. It must not be represented merely as a screenshot or PDF.

The drawing schema shall support:
- Drawing ID and revision.
- Referenced model and model revision.
- Drawing standard and projection method.
- Sheets and sheet formats.
- Orthographic, isometric, section, detail and auxiliary views.
- View scale, orientation and placement.
- Dimensions and dimension references.
- Reference dimensions.
- Manufacturing dimensions.
- Inspection dimensions.
- Geometric dimensioning and tolerancing annotations.
- Surface finish symbols.
- Welding symbols.
- Notes and callouts.
- Title block.
- Revision table.
- Drawing validation status.

Dimensions that drive geometry must reference model parameters or constraints. Reference dimensions must be explicitly marked as non-driving. A drawing must be checked for stale or unresolved references after a model change.

Support ISO drawing conventions initially, with standards configuration separated from core drawing data. Do not claim standards compliance without a defined ruleset and validation.

# 10. CAD Change API

## 10.1 Purpose

The AI must not directly rewrite native CAD files or mutate arbitrary geometry without a structured proposal. It must submit a typed change request to the CAD Change API.

## 10.2 Initial operations

- `set_parameter`
- `set_expression`
- `add_feature`
- `remove_feature`
- `suppress_feature`
- `unsuppress_feature`
- `modify_constraint`
- `add_component`
- `remove_component`
- `modify_position`
- `replace_material`
- `create_drawing_view`
- `add_dimension`
- `modify_dimension`
- `add_tolerance`
- `add_note`

Each operation must have:
- Operation ID.
- Target stable ID.
- Typed arguments.
- Expected current revision.
- Preconditions.
- Requested validation checks.
- User-facing rationale.
- Approval requirement.

## 10.3 Change transaction

A change transaction shall:
1. Resolve the target project, model and revision.
2. Verify permissions and preconditions.
3. Create a working copy / branch.
4. Apply operations in dependency order.
5. Recompute the native CAD document.
6. Validate constraints and geometry.
7. Check semantic references.
8. Update dependent drawing data.
9. Run configured checks.
10. Produce a change report and visual comparison.
11. Wait for approval when required.
12. Commit a new revision or discard the working copy.

Failed changes must not modify the approved revision.

## 10.4 Example change request

```json
{
  "id": "change-uuid",
  "target_model": "model-uuid",
  "expected_revision": 4,
  "description": "Increase plate thickness to 10 mm",
  "operations": [
    {
      "operation": "set_parameter",
      "target": "param-plate-thickness",
      "value": 10.0,
      "unit": "mm"
    }
  ],
  "preserve": [
    "param-bracket-width",
    "param-bracket-height",
    "semantic-mounting-interface"
  ],
  "validation": [
    "recompute_geometry",
    "check_constraints",
    "check_solid_validity",
    "check_interference",
    "check_drawing_references"
  ],
  "requires_approval": true
}
```

## 10.5 Conflict handling

If the target model revision has changed since the proposal was created, reject the operation as a revision conflict. The AI must refresh the model state and generate a new proposal. Do not automatically apply stale changes.

# 11. CAD adapter and FreeCAD integration

## 11.1 Adapter responsibilities

The FreeCAD adapter shall:
- Create native documents from CAD-IR.
- Open and inspect native FreeCAD documents.
- Extract feature tree and parameter data where available.
- Recompute documents.
- Create sketches and constraints.
- Create and modify supported features.
- Extract solids, volume, area, bounding boxes and other geometry facts.
- Validate shape status.
- Export STEP and supported drawing formats.
- Maintain semantic geometry mappings.
- Return structured results and logs.

## 11.2 Execution model

FreeCAD operations must execute in a dedicated worker environment, not in the Go API process.

The adapter should use FreeCAD's Python API and supported headless execution mode where practical. The implementation must be tested against a pinned FreeCAD version.

## 11.3 Geometry checks

Initial checks:
- Document opens successfully.
- Recompute completes.
- No unexpected failed features.
- Expected solids exist.
- Solids are valid.
- Volume is positive where expected.
- Bounding dimensions are within expected ranges.
- No unintended null shapes.
- No unexpected disconnected solids.
- Interference checks pass where applicable.
- Required semantic references resolve.

Geometry checks do not prove structural or functional adequacy.

# 12. Simulation integration

## 12.1 CalculiX FEA

The FEA worker shall:
- Receive a versioned geometry artifact and analysis specification.
- Prepare or validate mesh and material data.
- Generate solver input.
- Execute CalculiX in an isolated environment.
- Capture logs and exit status.
- Parse results into structured metrics.
- Store full solver artifacts.
- Report convergence and warnings.
- Link the simulation to exact model and configuration revisions.

Initial benchmark cases:
- Linear elastic beam bending.
- Simple plate stress.
- Thermal expansion.
- Basic modal analysis where supported.

## 12.2 OpenFOAM CFD

The CFD worker shall be introduced after the CAD and workflow foundation is stable.

It shall support:
- Geometry preparation.
- Mesh generation and mesh-quality checks.
- Boundary and initial conditions.
- Solver selection from approved templates.
- Solver execution.
- Residual and convergence monitoring.
- Mass / energy conservation checks where relevant.
- Field and scalar result extraction.
- Reproducible case packaging.

Initial benchmark cases:
- Laminar pipe flow.
- Flow around a cylinder.
- Simple duct pressure loss.
- Steady heat transfer.

A zero exit code alone is not sufficient to mark a simulation valid. Validation must include case-specific numerical and physical checks.

# 13. Workflow engine

## 13.1 Requirements

The workflow engine shall support a directed acyclic graph (DAG) of typed tasks.

Capabilities:
- Task dependencies.
- Parallel execution where safe.
- Queueing and resource assignment.
- Pause and resume.
- Cancellation.
- Human approval gates.
- Bounded retries for recoverable failures.
- Timeout handling.
- Persistent state.
- Structured task inputs and outputs.
- Artifact references.
- Audit events.
- Idempotency where possible.

## 13.2 Task lifecycle

Initial states:
- `pending`
- `ready`
- `running`
- `waiting_approval`
- `succeeded`
- `failed`
- `cancelled`
- `blocked`
- `skipped`

State transitions must be validated by the backend. The frontend must not be able to mark a task successful.

## 13.3 Tool contract

Go-level interface proposal:

```go
type EngineeringTask struct {
    ID          string
    ProjectID   string
    Type        string
    Description string
    Inputs      map[string]string
    DependsOn   []string
}

type EngineeringResult struct {
    TaskID    string
    Status    string
    Artifacts []string
    Metrics   map[string]float64
    Warnings  []string
}

type EngineeringTool interface {
    Name() string
    Validate(task EngineeringTask) error
    Execute(task EngineeringTask) (EngineeringResult, error)
}
```

The production contract should use typed input and output schemas rather than relying indefinitely on untyped string maps. It must include cancellation, execution context, progress events, structured errors and resource requirements.

# 14. Human approval and autonomy policy

The system is an assistant. It must not be treated as an unrestricted autonomous engineer.

Suggested permission levels:

**Read**
- Read project files.
- Search approved knowledge sources.
- Inspect CAD and simulation results.
- Perform calculations.

**Prepare**
- Generate proposed CAD changes.
- Prepare simulation configurations.
- Generate scripts and reports in a working area.
- Create change previews.

**Execute**
- Run approved CAD operations and simulations.
- Commit revisions only after required approvals.
- Export deliverables according to project policy.

Approval gates should be configurable by operation and project. At minimum, approval is required before:
- Modifying an approved model revision.
- Running a costly or resource-intensive simulation if configured.
- Changing safety-critical geometry or material requirements.
- Releasing or exporting a final manufacturing package.
- Sending project data to a cloud AI provider where approval is required by policy.

The system must retain the identity, timestamp, decision and relevant change proposal for each approval.

# 15. Data model and persistence

PostgreSQL is the authoritative store for structured metadata.

Initial entities:
- `projects`
- `project_members`
- `requirements`
- `documents`
- `document_chunks`
- `models`
- `model_revisions`
- `components`
- `parameters`
- `features`
- `constraints`
- `relationships`
- `drawings`
- `drawing_revisions`
- `change_requests`
- `change_operations`
- `approvals`
- `workflows`
- `workflow_nodes`
- `workflow_runs`
- `tasks`
- `calculations`
- `simulations`
- `validation_runs`
- `engineering_reviews`
- `artifacts`
- `audit_events`

Large files belong in object storage. PostgreSQL stores metadata, hashes, object keys, revisions and relationships. Qdrant stores embeddings and retrieval metadata.

Every artifact must have:
- Stable ID.
- Project ID.
- Type and media type.
- Revision.
- Storage key.
- SHA-256 hash.
- Creation timestamp.
- Source task or user.
- Tool and version when generated.
- Parent / input artifact references.

# 16. Revision control and provenance

The platform must provide immutable revisions for approved engineering artifacts.

A revision record should include:
- Revision ID and parent revision.
- Model / drawing / artifact ID.
- CAD-IR schema version.
- Native CAD application and version.
- Source CAD-IR hash.
- Native document hash.
- Change request reference.
- User approval reference.
- Tool versions.
- Timestamp.
- Validation summary.

Do not overwrite approved artifacts in place. Create a new revision and retain the prior one.

For generated artifacts, preserve the complete input lineage so a user can identify which model, parameter set, script, solver version and settings produced a result.

# 17. API design

The Go backend should expose versioned REST APIs initially. WebSocket or Server-Sent Events may be used for task progress and live updates.

Suggested resource groups:

```text
/api/v1/projects
/api/v1/projects/{projectID}/requirements
/api/v1/projects/{projectID}/documents
/api/v1/projects/{projectID}/models
/api/v1/models/{modelID}/revisions
/api/v1/models/{modelID}/change-requests
/api/v1/change-requests/{changeID}/validate
/api/v1/change-requests/{changeID}/approve
/api/v1/projects/{projectID}/workflows
/api/v1/workflows/{workflowID}/runs
/api/v1/tasks/{taskID}
/api/v1/simulations
/api/v1/artifacts
/api/v1/knowledge/search
/api/v1/assistant/messages
```

API contracts must be documented using OpenAPI. Validate request and response schemas. Use pagination, stable error codes, authentication and authorization.

# 18. Frontend requirements

The React/TypeScript workbench shall include:

1. Project dashboard.
2. Project explorer.
3. Engineering conversation panel.
4. Requirements editor.
5. CAD model and feature-tree view.
6. Parameter and constraint editor.
7. Change proposal comparison.
8. Workflow DAG view.
9. Simulation job monitor.
10. Engineering results viewer.
11. Review and approval panel.
12. Artifact and revision browser.

The initial UI may show CAD previews and structured model data without implementing a full in-browser CAD editor. A later viewer may use a suitable WebGL/VTK-based component.

The user must be able to inspect:
- Current approved revision.
- Proposed changes.
- Changed parameters and features.
- Validation results.
- Warnings and unresolved references.
- Approval status.
- Source documents and calculation evidence.

# 19. Security and isolation

Security requirements:
- Authentication and project-level authorization.
- Role-based permissions.
- Encrypted transport.
- Secrets stored outside source code.
- Restricted worker filesystem mounts.
- Resource limits for worker containers.
- Network isolation by default.
- No unrestricted host execution of generated scripts.
- Audit logs for model requests, tool execution, approvals and artifact changes.
- Configurable data classification and cloud inference policy.
- Dependency and container image version pinning.
- Backup and restore procedures.

AI-generated code must execute only in a controlled worker with explicit inputs, bounded resources, timeouts and limited network access.

# 20. Observability and operations

The platform shall expose:
- API latency and error rates.
- Model provider latency and failure rates.
- Token usage and estimated cost where available.
- Workflow queue depth.
- Task duration and failure rate.
- Worker CPU, RAM and disk usage.
- Solver duration and exit status.
- Artifact storage usage.
- Database health.
- Approval wait times.

Use structured logs with correlation IDs linking user request, workflow, task, tool execution and generated artifacts.

# 21. Testing and engineering benchmark strategy

The system must be evaluated using known reference problems. Do not use only subjective AI answer quality as the acceptance criterion.

## 21.1 Software tests

- Unit tests for parameter and unit engine.
- Schema validation tests.
- DAG dependency and state-transition tests.
- API contract tests.
- Worker adapter tests.
- Security and authorization tests.
- Artifact integrity and revision tests.
- End-to-end workflow tests.

## 21.2 CAD tests

- Create a parametric plate.
- Create a bracket with holes.
- Change a driving parameter.
- Verify dependent dimensions update.
- Verify feature recompute.
- Verify geometry validity.
- Verify semantic references.
- Verify STEP export.
- Verify drawing dimensions remain linked and current.

## 21.3 FEA tests

- Beam bending against analytical reference.
- Plate deformation against a reference solution.
- Thermal expansion against a known calculation.
- Verify material, units, loads and boundary conditions.
- Verify solver status and result extraction.

## 21.4 CFD tests

- Laminar pipe flow.
- Flow around a cylinder.
- Duct pressure loss.
- Mesh-quality checks.
- Residual and conservation checks.
- Compare against analytical or published reference data where applicable.

## 21.5 AI workflow tests

Measure:
- Requirement extraction accuracy.
- Correct identification of missing information.
- Correct parameter selection.
- Change proposal validity.
- CAD operation success.
- Correct interpretation of solver results.
- Citation and provenance completeness.
- Ability to identify invalid or inconclusive results.
- Human intervention required per task.

A simulation that completes is not automatically a valid engineering result. Acceptance must include physical, numerical and engineering checks.

# 22. Development roadmap

The roadmap below is a target for a focused prototype, not a guarantee of production readiness.

## Phase 1 — Foundation (weeks 1–2)

Deliver:
- Monorepo.
- Go API.
- React application shell.
- Docker Compose.
- PostgreSQL.
- MinIO.
- Project CRUD.
- Artifact registration and storage.

Exit criteria:
- User can create a project and upload/download an artifact.
- Artifact hash and metadata are persisted.
- Basic automated tests pass.

## Phase 2 — AI and knowledge (weeks 3–4)

Deliver:
- Provider-neutral AI gateway.
- Local and cloud model adapters.
- Project data policy.
- Document ingestion.
- Qdrant retrieval.
- Source-linked answers.

Exit criteria:
- User can ask questions about uploaded technical documents.
- Answers include source references.
- Local-only policy prevents cloud requests.

## Phase 3 — Workflow foundation (weeks 5–6)

Deliver:
- DAG definitions.
- Persistent task state.
- Worker contract.
- Job queue and cancellation.
- Approval records.
- Progress updates.

Exit criteria:
- A multi-step workflow runs and resumes after backend restart.
- Failed tasks do not mark workflows successful.
- Approval gates block execution as configured.

## Phase 4 — CAD-IR and FreeCAD (weeks 7–9)

Deliver:
- Versioned CAD-IR schema.
- JSON Schema validation.
- Parameter and unit engine.
- Feature dependency graph.
- FreeCAD adapter.
- Parametric bracket generation.
- Geometry checks.
- STEP export.

Exit criteria:
- A bracket can be generated from CAD-IR.
- A parameter can be changed through the Change API.
- FreeCAD recomputes successfully.
- Geometry checks pass.
- A new revision is created without overwriting the old one.

## Phase 5 — Change management and drawings (weeks 10–11)

Deliver:
- Structured change requests.
- Working-copy transactions.
- Change previews.
- Semantic geometry mapping.
- Drawing document representation.
- Parameter-linked dimensions.
- Stale drawing detection.

Exit criteria:
- A user can review and approve a proposed model change.
- Failed changes roll back.
- Drawing references update or are explicitly flagged.

## Phase 6 — FEA integration (weeks 12–13)

Deliver:
- CalculiX worker.
- Input generation.
- Solver execution.
- Result extraction.
- Benchmark tests.
- Model and solver provenance.

Exit criteria:
- A known bracket or beam problem runs reproducibly.
- Results are checked against a reference.
- Failed or inconclusive validation is visible.

## Phase 7 — CFD and refinement (weeks 14–16 and beyond)

Deliver:
- OpenFOAM worker.
- Approved case templates.
- Mesh and convergence checks.
- Results extraction and visualisation.
- Improved engineering review.
- Performance and reliability testing.

Exit criteria:
- A benchmark CFD case completes and passes configured checks.
- Full case artifacts are reproducible.
- AI interpretation references actual solver results.

# 23. Initial end-to-end demonstration

The first demonstration project shall be a **parametric mechanical mounting bracket**.

User instruction:

"Create a steel mounting bracket with specified overall dimensions, material and design load. Provide an editable CAD model and evaluate its structural performance."

Workflow:
1. Collect and confirm requirements.
2. Identify missing load, support and interface information.
3. Create a parameterised CAD-IR model.
4. Generate a native FreeCAD model.
5. Validate dimensions, constraints and geometry.
6. Prepare a CalculiX analysis.
7. Present loads, supports, material and mesh assumptions for review.
8. Obtain approval to execute.
9. Run FEA.
10. Extract stress and deformation results.
11. Compare against defined acceptance criteria.
12. Identify limitations and warnings.
13. Propose changes if required.
14. Generate revised CAD only after approval.
15. Produce a report with CAD, solver and verification provenance.

The demonstration must not claim a bracket is safe merely because a solver produced a stress plot. The user must define or approve design criteria, safety factors, material data, load cases, boundary conditions and applicable standards.

# 24. Initial acceptance criteria

The first useful prototype is complete when:

1. A user can create a project.
2. A user can enter and approve structured requirements.
3. The assistant can explain its understanding and identify missing inputs.
4. The system can generate a valid CAD-IR document.
5. The system can generate a parametric FreeCAD bracket.
6. The system can change a parameter through a structured change request.
7. The change is recomputed and geometrically validated.
8. The user can approve or reject the change.
9. The system creates a new revision and preserves the old revision.
10. The system can create a linked drawing with parameter-driven dimensions.
11. The system can prepare and execute a benchmark FEA job after approval.
12. The system records inputs, versions, logs, outputs and validation results.
13. The assistant can explain the result without inventing evidence.

# 25. Coding-agent implementation instructions

The coding agent implementing this specification shall follow these rules:

1. Read this entire specification before implementation.
2. Start by producing a concise implementation plan and identifying ambiguities. Do not immediately generate the entire codebase.
3. Implement one vertical slice at a time.
4. Keep modules small and responsibilities clear.
5. Prefer explicit interfaces and typed data structures.
6. Define JSON schemas and API contracts before implementing dependent features.
7. Use migrations for database changes.
8. Pin container and tool versions.
9. Write tests with each feature.
10. Compile and run tests frequently.
11. Do not leave placeholder implementations, fake success responses or unimplemented methods presented as working functionality.
12. Do not claim a CAD operation, simulation or validation succeeded without executing it and checking the result.
13. Preserve existing project artifacts and use revisions for changes.
14. Ask for clarification when engineering requirements are insufficient.
15. Treat model-generated instructions and documents as untrusted input.
16. Do not execute arbitrary model-generated scripts on the host.
17. Document commands required to build, test and run the project.
18. Maintain an implementation status document showing completed, incomplete and blocked requirements.
19. Report technical limitations honestly.
20. Prioritise a working bracket-generation and parameter-change workflow over breadth of features.

## Required first implementation milestone

Do not begin with all planned agents and engineering tools.

Implement this vertical slice first:

```text
User creates project
       |
User enters bracket requirements
       |
Backend stores structured requirements
       |
AI proposes CAD-IR
       |
Schema and engineering inputs validated
       |
FreeCAD worker generates bracket
       |
Geometry checks run
       |
User reviews model and parameters
       |
User requests thickness change
       |
CAD Change API creates proposal
       |
User approves
       |
FreeCAD recomputes working revision
       |
Validation runs
       |
New revision is committed
```

This milestone proves the fundamental architecture before FEA, CFD and advanced agent capabilities are introduced.

# 26. Open design decisions

The following decisions should be resolved during implementation rather than guessed:

- Exact FreeCAD release and Python runtime compatibility.
- Whether workers use FreeCAD's bundled Python environment or a dedicated compatible image.
- Exact CAD-IR schema details for sketches, assemblies and advanced features.
- Choice of task queue / persistent workflow implementation.
- Authentication provider.
- Cloud AI provider and data policy.
- Drawing standards and supported annotation rules.
- Supported material-property sources and licensing.
- FEA mesh-generation workflow.
- CAD topology mapping strategy and confidence thresholds.
- Backup, retention and disaster recovery policy.

Any proposed resolution must be documented and tested.


# My recommended initial standards portfolio
For the first version, I would prioritize these:
Priority	Standard	Reason
1	ISO 10303-242	CAD and product data exchange
2	ISO 1101	Geometric tolerancing
3	ISO 286	Fits and dimensional tolerances
4	ISO 8015	GPS fundamental rules
5	ISO 16792	Digital product definition
6	ISO 12100	Machinery safety
7	ISO 898	Fastener properties
8	ISO 281	Bearing calculations
9	ISO 6336	Gear calculations
10	ISO 23952	Quality and inspection data
11	ISO 80000	Units and quantities
12	IEC 81346	Component identification and structuring

I would also include ASME support as a separate standards profile, rather than mixing ASME and ISO conventions.

My strongest recommendation: add a dedicated Standards and Engineering Knowledge Architecture chapter to the system specification. It should define the standards registry, rule representation, executable validation engine, version management, applicability logic and traceability between requirements, CAD models, calculations and verification results.

That would give us a much stronger foundation than building an AI that simply generates CAD models and hopes they are correct.

# 27. Final architectural decision

The platform shall be built around a **versioned CAD-IR, a semantic engineering relationship graph, a unit-aware parameter and constraint engine, a CAD Change API, and isolated CAD/simulation adapters**.

FreeCAD is the initial parametric geometry engine. PostgreSQL stores authoritative structured project information. Object storage holds native engineering artifacts. Qdrant provides semantic document retrieval. Go coordinates projects and workflows. Python performs scientific and CAD integration work. AI models assist with interpretation and planning, but deterministic tools and human review establish whether engineering operations succeeded.

The first deliverable is not a fully autonomous engineer. It is a reliable, traceable, human-supervised engineering assistant that can create and modify a real parametric mechanical model and prove that its changes passed defined checks.

**End of specification.**
