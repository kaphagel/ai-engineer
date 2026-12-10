# IAIEP – Industrial AI Engineering Platform: System Description

**Version 4.0 | Standards-Based, AI-Driven Engineering Organisation**

28 November 2026

Conceptual system description – architecture baseline for further specification

# Document control

| Field | Description |
|:---|:---|
| Document title | IAIEP – Industrial AI Engineering Platform: System Description |
| Version | 4.0 – architectural baseline (governing document of the repository) |
| Date | 28 November 2026 |
| Status | Adopted by ADR-0008. Conceptual system description; detailed specifications follow per phase as ADRs |
| Purpose | Describe the platform vision, organisation, information architecture, standards strategy, workflows and governance. |
| Primary initial domain | Industrial air-pollution control equipment, beginning with electrostatic precipitators (ESP). |
| Source | Converted from `IAIEP_System_Description_v4.0.docx` (kept in `archive/`); this Markdown file is the master copy. |

## Revision history

| Version | Summary |
|:---|:---|
| 1.x | Initial concept for an AI-enabled engineering platform and virtual engineering organisation. |
| 2.0 | Knowledge-driven generative engineering, flexible engineering design model, hybrid agents, CAD/CFD integration and human approval gates. |
| 3.0 | Comprehensive architecture and implementation specification for an AI coding agent, with a governed AI skill layer (archived: `archive/IAIEP_Comprehensive_Specification_v3.0.md`). |
| 4.0 | Formalises the virtual engineering organisation and matrix structure; introduces IEC 81346, ISO 10303-242 (AP242) and SysML v2 as complementary standards foundations; defines EOM and EKM concepts. Replaces v3.0 entirely (ADR-0008). Appendix B (phase acceptance criteria) and Appendix C (decisions carried into this baseline) added on adoption. |
| 4.0, amendment 1 (29 Nov 2026) | Appendix C.7: IAIEP drawing profile (ISO 5457, ISO 7200, ISO 5456-2, ISO 5455, ISO 128, ISO 3098, ISO 129-1, ISO 2553 weld symbols, EN ISO 5817, EN ISO 13920, ISO 7573, ISO 6433; model as master, drawing scope and document kinds on ISO 16792, ISO 29845, IEC 61355-1), ADR-0016. |
| 4.0, amendment 2 (10 Dec 2026) | Appendix C.8: check verdicts and acceptance rule sets; the CAD and simulation workbench design as a design input below this document, ADR-0028; the one-body (connectivity) check, ADR-0033. |

Detailed specifications are developed per phase and recorded as ADRs in `adr/`. Where an ADR and this document disagree, this document governs until it is revised.

# 1. Executive summary

IAIEP (Industrial AI Engineering Platform) is a standards-based, AI-driven engineering environment designed to operate as a virtual multidisciplinary engineering company. It is not intended to be a single general-purpose chatbot or a collection of disconnected AI assistants. It is an organised system of engineering departments, specialist agents, shared services, project teams, engineering data and controlled workflows.

The platform is intended to take industrial engineering assignments from initial requirements through process and system engineering, calculations, design development, CAD generation, simulation, verification and production of engineering deliverables. Human engineers retain authority over defined technical decisions, safety-critical matters and formal approvals.

The initial application domain is industrial air-pollution control equipment, starting with electrostatic precipitators (ESP), with an architecture that can expand to fabric filters, wet flue-gas desulphurisation (WFGD), SCR, DSI and other industrial systems.

Version 4.0 establishes three complementary standards as core foundations: SysML v2 for system modelling; IEC 81346 for engineering identification, classification and structuring; and ISO 10303-242 (STEP AP242) for product definition and engineering data exchange. An IAIEP Engineering Knowledge Model (EKM) integrates these representations with calculations, properties, requirements, simulation results, documents and lifecycle information. A separate Engineering Organisation Model (EOM) represents the virtual company's departments, roles, agents, authority and project assignments.

# 2. Vision and objectives

## 2.1 Vision

Create a virtual engineering organisation that can perform coordinated, traceable and increasingly autonomous engineering work using AI agents and deterministic engineering software, while preserving professional engineering discipline, independent verification and human accountability.

## 2.2 Objectives

- Translate customer needs, process data and technical specifications into structured engineering requirements.
- Create and maintain a coherent system model, engineering object structure and product definition throughout the lifecycle.
- Perform calculations using validated, deterministic calculation services rather than relying solely on language-model reasoning.
- Generate and revise engineering designs and 3D models using CAD tools and structured engineering parameters.
- Perform simulations, including CFD where appropriate, and connect results to the design elements and revisions they evaluate.
- Coordinate multidisciplinary work through departments and project teams that behave like a real engineering organisation.
- Provide traceability from requirements to functions, engineering objects, calculations, geometry, verification evidence and deliverables.
- Reuse approved engineering knowledge, methods, skills, templates and historical project information without imposing an unnecessarily rigid catalogue of predefined components.
- Support local/private deployment and distributed services, with optional cloud capabilities where permitted.

# 3. Scope and design principles

## 3.1 In scope

- Engineering project intake, planning, coordination and deliverable management.
- Multidisciplinary system and equipment engineering.
- Requirements, functional architecture, behaviour, interfaces and constraints.
- Engineering identification, product structures, locations and object classification.
- Engineering calculations, parameter management and design optimisation.
- Generative and parametric CAD, 3D assembly models, drawings and product data exchange.
- Simulation preparation, execution, post-processing and verification.
- Technical documentation, reports, design reviews and controlled release.
- Engineering knowledge management, RAG and reusable specialist skills.

## 3.2 Out of scope for the initial baseline

- Unsupervised approval or release of safety-critical engineering designs.
- Replacing licensed engineering judgement, statutory responsibilities or customer approval processes.
- Assuming that an AI-generated design is compliant merely because it is represented in a standards-based format.
- Making every engineering record a SysML element or every engineering relationship an IEC 81346 designation.
- Replacing specialist CAD, CAE, PLM or document-management products where integration is more appropriate.

## 3.3 Guiding principles

- Engineering-first: the platform follows engineering processes and responsibilities, not the limitations of a particular AI framework.
- Standards-based, not standards-constrained: use standards as interoperable foundations and extend through governed IAIEP models where necessary.
- One connected engineering truth: avoid disconnected agent-specific copies of project data.
- Stable identity: engineering objects have persistent internal identifiers independent of changeable names or reference designations.
- Deterministic where possible: calculations, rule checks, transformations and validation are executable and testable.
- Generative rather than catalogue-bound: components and templates accelerate design but do not limit the solution space.
- Separation of duties: design and independent verification are distinct responsibilities.
- Human authority: humans approve defined decisions and releases.
- Provenance: every important value, model, calculation and decision has a source, revision and status.

# 4. Organisational architecture

IAIEP is organised as a virtual engineering company. Its organisation is a first-class part of the application architecture and is modelled separately from the engineered plant, equipment and product structures.

## 4.1 Matrix organisation

The organisation uses three intersecting dimensions:

| Dimension | Purpose | Examples |
|:---|:---|:---|
| Permanent departments | Maintain discipline expertise, methods, resources, quality practices and professional responsibility. | Process, Mechanical, Electrical, Instrumentation & Control, Structural, CAD, Manufacturing, Documentation, Quality & Verification. |
| Equipment domains | Maintain technology-specific knowledge, methods, reference architectures and specialist expertise. | ESP, Fabric Filter, WFGD, SCR, DSI, gas-gas heat recovery. |
| Temporary project teams | Execute a defined customer assignment using selected agents and human specialists from several departments. | ESP retrofit project, new-build ESP, performance upgrade, CFD investigation. |

An agent normally belongs to a department and may be assigned to one or more project teams. Equipment-domain expertise may be represented as a competency, role or specialist group rather than forcing every domain into a separate organisational hierarchy.

## 4.2 Illustrative departments

| Department | Typical responsibility |
|:---|:---|
| Engineering / Project Management | Project scope, schedule, coordination, resource allocation, interfaces, risk and deliverables. |
| Process Engineering | Process basis, mass and energy balances, gas properties, process sizing and performance requirements. |
| System Engineering | Requirements, system decomposition, functional architecture, interfaces and system integration. |
| Mechanical Engineering | Equipment design, mechanical sizing, materials, loads, design details and mechanical integrity. |
| Electrical Engineering | Power distribution, high-voltage systems, electrical protection and electrical documentation. |
| Instrumentation & Control | Instrumentation, control philosophy, automation, interlocks and control system interfaces. |
| Structural Engineering | Loads, support structures, foundations interfaces and structural verification. |
| Piping Engineering | Piping systems, routing, pressure parts and associated interfaces where applicable. |
| CAD / Design Engineering | 3D models, assemblies, drawings, model quality and product-data exchange. |
| Manufacturing Engineering | Manufacturability, fabrication methods, tolerances, inspection and production documentation. |
| Technical Office / Integration | Cross-discipline coordination, design integration, technical consistency and interface resolution. |
| Documentation | Technical reports, specifications, manuals, drawing packages and document control. |
| Quality & Verification | Independent checks, compliance evidence, verification planning, nonconformities and release recommendations. |

## 4.3 Department autonomy and governance

Departments should have operational autonomy within agreed project constraints and organisational policies. Department leads or designated coordinating agents allocate work, maintain methods and review discipline outputs. Project management coordinates scope, priorities, schedule and cross-discipline interfaces; it does not need to micromanage every technical action.

Department autonomy does not permit uncontrolled changes to shared engineering baselines. Changes to shared models, released deliverables or controlled requirements must use defined change and review processes.

## 4.4 Engineering Organisation Model (EOM)

The EOM represents the virtual company. It contains organisational units, departments, roles, agent identities, competencies, responsibilities, authority limits, resource availability, project assignments, communication routes, procedures and approval rights. It is distinct from the EKM, which represents the engineering subject matter.

The EOM should support human employees and AI agents as participants, with explicit distinction between their capabilities, authority and accountability. An AI agent may prepare, analyse or recommend an approval, but cannot acquire human sign-off authority merely by holding a role name.

# 5. Engineering information architecture

## 5.1 Core model separation

IAIEP separates organisational information from engineering information while linking them through assignments, responsibility, provenance and workflow records.

| Model / layer | What it represents | Primary purpose |
|:---|:---|:---|
| EOM – Engineering Organisation Model | Departments, roles, agents, competencies, authority, project teams and procedures. | How the engineering organisation works. |
| SysML v2 system model | Requirements, system architecture, functions, behaviour, interfaces, constraints, analysis and verification relationships. | What the system must do and how it is structured and behaves. |
| IEC 81346 information structure | Reference designations, aspects, object identification, classification and structured views. | How engineering objects are identified and organised. |
| AP242 product definition | Product structure, geometry, assemblies, PMI and related product-definition information. | How product definition and geometry are represented and exchanged. |
| EKM – Engineering Knowledge Model | Persistent object identities, semantic links, properties, calculation records, evidence, documents, revisions and provenance. | How all engineering information is connected and queried. |
| Knowledge repositories | Standards, manuals, project references, approved methods, lessons learned and unstructured documents. | What the organisation knows and can retrieve. |

## 5.2 Engineering Knowledge Model (EKM)

The EKM is the integration and semantic layer of IAIEP. It is not intended to replace SysML v2, IEC 81346 or AP242. It connects their authoritative representations with information that is not naturally owned by any one of them.

- Persistent engineering object UUIDs and mappings to external identifiers.
- Object names, types, lifecycle states, ownership and revision references.
- Engineering properties, units, allowable ranges, sources and validity conditions.
- Requirements, functions, interfaces, constraints and verification evidence.
- Calculation definitions, input sets, outputs, software versions and execution records.
- CAD model references, AP242 files, geometry revisions and derived representations.
- Simulation cases, meshes, boundary conditions, solver versions and results.
- Documents, drawings, photographs, source references and approval records.
- Relationships, dependencies, impact links and change history.

## 5.3 Authority and source-of-truth rules

IAIEP must define authority at the information-element level. There should not be a simplistic rule that one format or database is the master for all information.

| Information | Authoritative representation (proposed) |
|:---|:---|
| System requirements and system architecture | SysML v2 model, with controlled EKM indexing and traceability. |
| Reference designations and aspect structures | IEC 81346-compliant designation rules and controlled designation registry. |
| Product geometry and product-definition exchange | Native CAD source where editing is required; AP242 as governed neutral exchange/archival representation. |
| Engineering parameters and calculation records | EKM plus controlled calculation service records; values linked to their originating requirements and object revisions. |
| Organisational roles and authority | EOM. |
| Documents and evidence | Controlled document repository with EKM references and revision metadata. |

Where the same information appears in multiple representations, IAIEP must specify which representation is authoritative, how updates are propagated, and how conflicts are detected and resolved.

# 6. Standards foundation

## 6.1 SysML v2 – system modelling foundation

SysML v2 is the preferred formal modelling language for system engineering. It is used to represent system requirements, decomposition, parts, functions, behaviour, interfaces, constraints, analysis cases and verification relationships. Its textual notation supports reviewable model content and automation; graphical views support human understanding.

The platform should use a SysML v2-capable modelling environment and evaluate the standard Systems Modeling API and Services for programmatic access. The exact toolchain, server implementation, model repository and API maturity must be selected through a technical proof of concept.

## 6.2 IEC 81346 – identification and structuring foundation

IEC 81346 provides principles for structuring systems and assigning reference designations from different aspects. IAIEP should apply the relevant editions and parts, including the applicable rules for functional, product, location and type aspects. The exact designation rules, classification tables, code usage and national/industry conventions must be governed in an IAIEP designation policy.

Illustrative aspect prefixes include = for function, - for product, + for location and % for type. Example identifiers in this document are explanatory only and are not asserted to be compliant designations. Actual designation assignment must be checked against the licensed normative standard and project conventions.

An engineering object may participate in several structures. The same object can have a functional role, a product identity and an installation location. These views must be linked to one persistent IAIEP UUID rather than represented as unrelated duplicate objects.

## 6.3 ISO 10303-242 (STEP AP242) – product definition foundation

AP242 is the preferred neutral product-definition and engineering data-exchange representation for 3D product data. It is intended for product structures, geometry, assemblies and supported product manufacturing information such as dimensions, tolerances and annotations. AP242 is not the complete IAIEP engineering database and should not be used as the sole store for requirements, engineering reasoning, calculations or workflow state.

The platform should retain editable native CAD sources where required and generate or consume AP242 through controlled import/export pipelines. Round-trip fidelity, supported schema edition, PMI coverage, assembly mapping and geometry validation must be tested for each selected CAD tool.

## 6.4 Complementary standards

| Standard | Potential role | Adoption approach |
|:---|:---|:---|
| IEC 62424 | Process engineering representation and exchange, particularly process control engineering data. | Evaluate for P&ID and process/instrumentation integration. |
| ISO 15926 | Lifecycle data integration for process plants. | Evaluate where plant lifecycle and vendor data interoperability require it. |
| ISO 8000 | Data quality principles. | Use as a reference for data quality governance where applicable. |
| IFC / ISO 16739 | Building and infrastructure information exchange. | Optional integration for buildings, structures and civil interfaces. |

Standards editions, amendments, corrigenda, licensing, implementation requirements and conformance claims must be verified before procurement or formal compliance statements. This system description establishes architectural intent, not a declaration of conformity.

# 7. Engineering lifecycle and workflows

## 7.1 Typical project lifecycle

1. Project intake: receive customer requirements, specifications, drawings, operating data and reference documents.
2. Basis of design: identify assumptions, missing information, constraints, applicable standards and acceptance criteria.
3. System engineering: establish requirements, functional architecture, interfaces, constraints and verification strategy in SysML v2.
4. Engineering structuring: create and maintain object identities, reference designations and product/location structures using IEC 81346 principles.
5. Discipline engineering: departments develop process, mechanical, electrical, control, structural and other discipline outputs.
6. Calculation and sizing: execute validated calculation services with controlled inputs, methods, units and software versions.
7. Product definition: create and revise CAD models, assemblies and drawings; exchange product data through AP242 where appropriate.
8. Simulation: prepare and run analysis such as CFD, structural or electrical studies; link inputs and results to exact design revisions.
9. Integration and review: resolve interfaces, check consistency and consolidate deliverables.
10. Independent verification: verify requirements, calculations, models, assumptions and evidence.
11. Human approval and release: obtain authorised approvals and release controlled deliverables.
12. Lifecycle feedback: retain as-designed/as-built information, operational feedback, lessons learned and future change history.

## 7.2 Change and impact analysis

Changes must be managed as engineering events, not just file edits. When a requirement, operating condition, parameter, component or geometry changes, IAIEP should traverse the relevant dependency relationships and identify potentially affected calculations, SysML elements, IEC 81346 objects, CAD models, simulations, documents, tests and approvals.

Impact analysis proposes affected work; it does not automatically declare every downstream item invalid. Domain rules and responsible engineers determine the required rework and re-verification. Each affected artefact must be associated with the revision of its inputs.

## 7.3 Design alternatives and optimisation

IAIEP should support multiple candidate solutions. Alternatives are represented with explicit assumptions, constraints, performance metrics, cost or manufacturability considerations, risks and evidence. The system should not silently overwrite an approved baseline when exploring alternatives.

# 8. AI agent architecture

## 8.1 Hybrid agent model

IAIEP uses a hybrid architecture: specialist agents have defined identities, responsibilities and working context, while shared runtimes and services provide common execution capabilities. Agents should be independent in professional role and task ownership without requiring a separate software runtime for every agent.

## 8.2 Agent definition

Each agent definition should include:

- Unique agent identity and lifecycle status.
- Department, role, equipment-domain competencies and project assignments.
- Responsibilities, permitted actions, authority limits and escalation rules.
- Required inputs, expected outputs and deliverable schemas.
- Approved tools, MCP servers, skills, calculation services and data access.
- Applicable procedures, checklists, standards and knowledge sources.
- Review requirements, quality criteria and performance evaluation.

## 8.3 Skills and deterministic execution

Skills are reusable, versioned procedural capabilities that guide agents through repeatable tasks. They should encode prerequisites, inputs, steps, tool usage, validation, expected outputs, failure handling and evidence requirements. Skills do not replace deterministic software for calculations or formal checks.

For numerical engineering work, the preferred pattern is: agent interprets the task and prepares structured inputs; a validated calculation service executes the method; the service returns typed outputs and evidence; the agent interprets results and prepares the engineering record; a reviewer verifies the result as required.

## 8.4 Agent communication and task management

Agents communicate through structured engineering requests, task records, deliverables, model references and review events. Direct conversational coordination may be used, but critical engineering instructions and decisions must be captured in durable records. Task ownership, status, dependencies, deadlines, blockers and acceptance criteria must be visible to project coordination.

# 9. Engineering execution and tool integration

## 9.1 CAD and product modelling

FreeCAD and Blender are candidate tools for geometry creation, visualisation and automation. The architecture should distinguish editable native project files from neutral AP242 exchange files and rendered visualisations. CAD agents should operate against controlled engineering parameters and object identities, not rely solely on unstructured prompts. Generated drawings follow the IAIEP drawing profile (Appendix C.7).

## 9.2 CFD and simulation

OpenFOAM is a candidate CFD execution platform. IAIEP should manage simulation definitions, geometry revisions, meshing settings, boundary conditions, solver configuration, convergence criteria, results and post-processing. Simulation results must be traceable to the exact geometry and operating-condition revisions used.

## 9.3 MCP and service interfaces

MCP servers and other APIs may expose tools to agents, but tool connectivity is not itself an engineering architecture. Each integration requires access control, input/output schemas, error handling, logging, version compatibility and validation. High-impact operations should require explicit workflow permission or human confirmation.

## 9.4 Engineering calculation services

Calculation services should be independent, testable software components with documented equations, assumptions, units, validity ranges, test cases and versioning. AI agents may select and invoke methods but must not silently substitute unvalidated equations or fabricate calculation results.

# 10. Data, identity and traceability

## 10.1 Persistent identity

Every IAIEP-managed engineering object should have a persistent UUID. Names, reference designations, document numbers, CAD identifiers and external system IDs are attributes or mappings, not substitutes for the persistent identity. If an object is renamed, restructured or assigned a new designation, its identity and history should remain resolvable where the underlying engineering object is still the same.

## 10.2 Revision and configuration

IAIEP must distinguish object identity from object revision. A project baseline should identify the exact revisions of requirements, engineering objects, CAD models, calculations, simulations and documents used for a release. Superseded data must remain retrievable according to retention policy.

## 10.3 Provenance

Important engineering values and decisions should record source, author or agent, timestamp, method, tool/software version, input revisions, assumptions, units, review status and approval status. Imported data should retain source references and transformation history.

## 10.4 Units and data quality

Engineering quantities must use explicit units and dimensional validation. IAIEP should maintain controlled property definitions, quantity types, unit conversions, allowed ranges and rules for missing, estimated, measured and calculated values. Uncertain or assumed values must be labelled as such.

# 11. Verification, governance and human authority

## 11.1 Independent verification

The Quality & Verification function must be organisationally distinct from the agent or department that produced the deliverable. Verification can include independent calculation checks, requirements coverage, model consistency, CAD checks, simulation review, design-rule checks and document review.

## 11.2 Human approval gates

Human approval is required at project-defined gates, particularly for design-basis acceptance, safety-related assumptions, major design selections, departures from standards, critical calculations, verification closure and formal issue or release. Approval rights are defined in the EOM and project governance plan.

## 11.3 Evidence-based engineering

A claim that a design meets a requirement must be supported by defined verification evidence. The platform should distinguish proposed, calculated, simulated, inspected, verified, approved and released states. AI confidence or persuasive language is not verification evidence.

## 11.4 Nonconformities and corrective action

Verification findings should create traceable issues with severity, affected objects and revisions, responsible department, corrective action, due date, retest/review requirements and closure authority.

# 12. Security and deployment

## 12.1 Hybrid deployment

The target architecture supports local and private infrastructure for sensitive engineering data and compute-intensive tools, distributed services for collaboration and shared capabilities, and optional cloud services where customer policy and security classification permit.

## 12.2 Security principles

- Role- and project-based access control for users, agents, services and tools.
- Least-privilege access and explicit separation between read, edit, execute, approve and release permissions.
- Audit logging of agent actions, tool calls, model changes, approvals and data exports.
- Secrets management and secure service-to-service authentication.
- Project and customer data isolation.
- Controlled use of external models and services, with data residency and confidentiality policies.
- Backup, recovery, retention and incident-response procedures.

## 12.3 Operational resilience

The platform should tolerate unavailable models, agents, tools and compute services without corrupting engineering baselines. Tasks must have explicit states, retry policies, failure reporting and recovery procedures. Long-running simulation and CAD jobs should be managed as durable jobs rather than transient chat operations.

# 13. Initial application domain and extensibility

ESP is the initial reference domain because it exercises process, mechanical, electrical, control, structural, CAD, CFD and verification capabilities. The platform should not encode ESP-specific assumptions into its core architecture. Equipment-domain packs should provide domain ontology, calculation methods, design rules, reference architectures, skills, templates and validation cases.

| Domain pack | Potential engineering coverage |
|:---|:---|
| ESP | Gas distribution, discharge and collecting electrodes, high-voltage systems, rapping, hoppers, casing, insulation and performance. |
| Fabric Filter | Filter media, bags, cages, cleaning systems, pressure drop, hoppers and emissions performance. |
| WFGD | Absorber, slurry circulation, oxidation, mist elimination, reagent handling, materials and process performance. |
| SCR | Catalyst, reactor, ammonia/urea system, mixing, pressure drop and emissions performance. |
| DSI | Sorbent storage, dosing, injection, reaction and particulate collection interfaces. |

# 14. Implementation strategy

Implementation should proceed through validated increments. The standards should be adopted through demonstrable use cases rather than treated as documentation-only commitments.

| Phase | Focus | Indicative outcomes |
|:---|:---|:---|
| 0 – Architecture validation | Select candidate SysML v2 environment, IEC 81346 designation policy, AP242 toolchain and EKM technology. | Proofs of concept, standards edition register, interoperability findings and architecture decisions. |
| 1 – Organisational foundation | Implement EOM, departments, agent roles, projects, tasking, permissions and audit. | A working virtual engineering organisation with controlled project workflows. |
| 2 – Engineering information foundation | Implement UUID registry, EKM, SysML v2 integration, IEC 81346 structures and revision links. | A connected engineering model with traceability and controlled changes. |
| 3 – ESP engineering pilot | Implement process basis, selected deterministic calculations, ESP system model and initial product structures. | End-to-end pilot from requirements to reviewed engineering outputs. |
| 4 – CAD and simulation | Integrate FreeCAD/Blender, AP242 exchange and OpenFOAM workflows. | Traceable geometry generation, simulation and result management. |
| 5 – Verification and release | Implement independent verification, evidence management, approvals and deliverable generation. | Controlled release package and auditable engineering baseline. |
| 6 – Domain expansion | Add fabric filter, WFGD and other equipment-domain packs. | Reusable platform with additional industrial technologies. |

Each phase should have acceptance criteria, test datasets, demonstrable user workflows, security review and documented limitations. Tool and standards conformance should be verified before being claimed.

The measurable acceptance criteria adopted so far, and the go/no-go checkpoint after Phase 4, are in Appendix B.

# 15. Key architectural decisions

| ID | Decision | Rationale |
|:---|:---|:---|
| AD-01 | IAIEP is a virtual engineering organisation, not a single general-purpose AI assistant. | Reflects multidisciplinary engineering practice and responsibility. |
| AD-02 | Use a matrix organisation of permanent departments, equipment domains and temporary project teams. | Combines discipline continuity with project flexibility. |
| AD-03 | Use a hybrid agent architecture with independent roles and shared runtimes/services. | Balances autonomy, resource efficiency and governance. |
| AD-04 | Adopt SysML v2 as the preferred formal system modelling language. | Provides structured requirements, architecture, behaviour, constraints and verification. |
| AD-05 | Adopt IEC 81346 principles for engineering identification and structuring. | Provides consistent multi-aspect identification across lifecycle information. |
| AD-06 | Adopt AP242 as the preferred neutral product-definition and 3D exchange representation. | Supports interoperability of product structures and geometry. |
| AD-07 | Create EOM and EKM as separate but connected IAIEP models. | Separates how the organisation works from what it engineers. |
| AD-08 | Use persistent UUIDs independent of reference designations and filenames. | Preserves identity through restructuring and revision. |
| AD-09 | Use deterministic calculation services for engineering calculations wherever practical. | Improves repeatability, testing and auditability. |
| AD-10 | Keep generative engineering flexible; reusable components are optional accelerators. | Avoids restricting solutions to predefined component catalogues. |
| AD-11 | Separate design execution from independent verification. | Reduces self-review risk and improves assurance. |
| AD-12 | Require human approval at defined engineering and release gates. | Preserves accountability and control. |

# 16. Open decisions and risks

## 16.1 Decisions requiring validation

- Select the SysML v2 modelling tool, repository and API implementation; validate textual and graphical workflows and model interchange.
- Define the exact IEC 81346 editions, parts, classification tables, aspect conventions and project designation policy.
- Select AP242 edition and implementation profile; test CAD translators, PMI, assembly structure and round-trip fidelity.
- Choose EKM storage and query technology, including graph, relational and document/blob responsibilities.
- Define mapping and synchronization rules among SysML v2 elements, IEC 81346 objects, AP242 product definitions and EKM records.
- Define the project/document lifecycle and configuration-management approach.
- Define engineering authority matrices, approval gates and AI action permissions.
- Determine how requirements, calculations, simulation evidence and controlled documents are versioned and baselined.

## 16.2 Principal risks

| Risk | Potential consequence | Mitigation |
|:---|:---|:---|
| Standards overlap or ambiguous ownership | Conflicting values and duplicate models. | Define information ownership and mappings at element level. |
| Tool interoperability gaps | Loss of geometry, PMI, relationships or model semantics. | Run representative import/export tests and maintain capability matrices. |
| AI-generated errors | Invalid engineering outputs or false confidence. | Use deterministic services, validation, independent review and human approval. |
| Uncontrolled model changes | Broken traceability and inconsistent deliverables. | Use revision control, baselines, change impact analysis and permissions. |
| Overly complex architecture | Slow implementation and difficult maintenance. | Implement incrementally around a narrow ESP pilot. |
| Weak organisational governance | Unclear responsibility and approval authority. | Formalise EOM roles, RACI/authority matrices and escalation paths. |

# 17. Glossary

| Term | Definition |
|:---|:---|
| IAIEP | Industrial AI Engineering Platform. |
| EOM | Engineering Organisation Model; represents departments, roles, agents, authority and project organisation. |
| EKM | Engineering Knowledge Model; connects engineering objects, properties, requirements, calculations, evidence and representations. |
| EDM | Engineering Design Model; the earlier concept for the integrated engineering design representation, now realised through coordinated standards-based models and the EKM. |
| SysML v2 | Systems Modeling Language version 2, used for formal system modelling. |
| IEC 81346 | Series of standards for industrial systems, installations and equipment structuring principles and reference designation. |
| AP242 | ISO 10303-242 STEP application protocol for managed model-based 3D engineering. |
| MCP | Model Context Protocol; a mechanism for exposing tools and context to AI agents. |
| RAG | Retrieval-Augmented Generation; retrieval of relevant source information to support model responses. |
| PMI | Product Manufacturing Information, such as dimensions, tolerances and annotations. |
| UUID | Universally Unique Identifier; persistent IAIEP identity for an engineering object. |

# Appendix A – Architectural interpretation

The central architectural proposition is that IAIEP is both an engineering organisation and an engineering information system. Its organisational model allocates responsibility and work. Its system models describe requirements and behaviour. Its identification framework gives engineering objects stable, structured references. Its product-definition representation carries geometry and product data. Its knowledge model connects these sources into a traceable engineering baseline.

No single standard is expected to describe the entire platform. SysML v2, IEC 81346 and AP242 have distinct roles and are integrated through governed mappings, persistent identities, controlled revisions and explicit ownership rules.

This document is a system description and architectural baseline. It is not a complete software requirements specification, a detailed data schema, a declaration of standards compliance, or a substitute for licensed normative standards. Those artefacts should be developed in subsequent design and implementation phases.

# Appendix B – Phase acceptance criteria

Added on adoption (ADR-0008). The criteria come from the earlier feasibility work and keep their IDs, because code, skills and evaluation records refer to them. They complete §14 for the phases named here; the other phases get their criteria by ADR before they start.

## B.1 Reference cases

The criteria are measured on **reference cases**: 2–3 real equipment designs from past projects (initially ESP hoppers), each with the input documents it was based on and the deliverables that were actually issued. If no real cases are available, the engineering owner prepares realistic cases instead. Reference data is `confidential` (C.1).

**Avoiding a circular test:** AI extraction (F-3) uses only the documents that existed *before* the reference design was made (customer specification, process data, design basis). The issued deliverables and documents derived from them are hidden from the AI and used only for comparison.

The targets are proposals. The product owner and the engineering owner confirm them before they are measured, and record the current manual effort for F-4 before seeing the platform results.

## B.2 Feasibility criteria (F)

| ID | Question | Measure | Proposed target | Phase |
|:---|:---|:---|:---|:---|
| F-1 | Is the drawing good enough? | Engineering owner reviews each generated drawing set with a checklist, comparing it with the reference drawing | No major findings (errors that would lead to wrong fabrication); every correction can be made by changing parameters, rules or templates, not by hand-editing the drawing | 4 |
| F-2 | Can the company's engineering process use the output? | Import the AP242 file into CATIA and evaluate the complete output set as the company's process would use it: geometry and critical dimensions, plate developments and flat patterns, material and thickness information, BOM, manufacturing information, welding and fabrication details, drawing readability | Imports without errors; critical dimensions match the reference; no information the process needs is missing. Opening the file alone is not sufficient | 4 |
| F-3 | Does the AI read inputs correctly? | AI extracts the input set from the original input documents; compare with the input set validated by the engineering owner. Fields are **critical** (for example dimensions, plate thicknesses, materials, design loads, design conditions) or **non-critical** (for example descriptions, references), as classified by the engineering owner, and measured separately. Also measure whether missing, ambiguous or conflicting information is flagged | Critical fields: 100 % correct or flagged. Non-critical fields: at least 95 % correct. All values with correct source citations. **Zero invented values.** All genuinely missing or ambiguous information is flagged rather than guessed | 3 |
| F-4 | Does it save time? | Total engineering effort for the platform route (preparing inputs, reviewing AI output, correcting inputs, geometry and drawings, preparing the deliverable set), compared with the recorded effort of the manual route for the same deliverables | At least 50 % less total engineering effort. Effort moved from drafting to correction counts in full | 4 |
| F-5 | Can the workshop use it? | Fabrication planner (or the engineering owner on their behalf) reviews the PDF drawings and the DXF flat patterns | Usable without rework | 4 |
| F-6 | Is it repeatable? | Re-run with identical inputs and compare | Identical engineering parameters and object identities; identical geometry within a defined numerical tolerance (for example 0.01 mm for lengths); identical drawing views, dimensions and annotations; identical BOM content. Differences in timestamps, file metadata and internal object ordering are ignored | 4 |
| F-7 | What does it cost? | AI and compute cost per deliverable set | Recorded; accepted by management | 4 |

## B.3 Generative engineering criteria (GE)

Demonstrated on the reference component (initially the ESP hopper) in Phase 4, with the EKM of Phase 2 and the rules of the Phase 3 pilot.

| ID | Scenario | Expected behaviour |
|:---|:---|:---|
| GE-01 | Baseline approved requirements and interfaces | Create a complete EKM record, derive dimensions and relationships where approved, generate editable CAD and deliverables, and pass the configured checks |
| GE-02 | Change the top opening dimensions | Identify affected EKM parameters, interfaces, geometry and drawings; regenerate and reverify |
| GE-03 | Change the outlet dimensions and the height | Re-evaluate dependent geometry, volume, angles and flat patterns; flag criteria or data that need engineering review |
| GE-04 | Supply substantially different proportions or a different valid arrangement | Generate a new construction plan from general geometric operations without new component-specific code or a mandatory matching template |
| GE-05 | Remove or conflict a critical input | Stop the affected design decisions, identify the missing or conflicting source and request clarification; do not invent a value |
| GE-06 | Change a governing design rule or calculation version | Identify affected EKM values and deliverables, recalculate and revalidate, and preserve the prior baseline |
| GE-07 | Re-run identical approved inputs, rules, services and software versions | Produce equivalent EKM records (including object identities), geometry and deliverables within declared numerical tolerances; record model nondeterminism separately |
| GE-08 | Deliberately create an invalid interface or geometric constraint | Detect and report the violation; do not mark the design generation-ready |

## B.4 Go/no-go checkpoint

After Phase 4, F-1 to F-7 and GE-01 to GE-08 are measured on all reference cases and the result is recorded in an ADR:

- **Go:** continue with Phase 5.
- **Partial:** adjust the scope (for example keep drawing generation and drop AI extraction, or the reverse) and re-test.
- **No-go:** record the reasons. Options include changing the CAD approach (for example a CATIA adapter) or stopping.

A second checkpoint after Phase 6 repeats F-1 to F-7 on a wider set of components.

# Appendix C – Decisions carried into this baseline

Added on adoption (ADR-0008). These decisions were taken before this baseline, are not contradicted by it, and are relied on by the code. They keep their IDs. Each one implements a section of this document and can be revised by ADR. C.7 was added after adoption, by ADR-0016.

## C.1 Data classification and confidential data (D-15; §12.2)

Four classes: `public`, `internal`, `confidential` (customer and project data; the default for all project data) and `restricted` (contracts, prices, personal data).

Company reference data (drawings, TSDs, reference cases, evaluation cases) lives in git-ignored folders (`doc/drawings/`, `doc/spec/`, `data/reference/`, `data/evaluation/`) and is never committed or pushed. Committed files do not name customers or projects and do not copy their values; examples in the repository are synthetic and say so. Before every commit, the staged diff is scanned for customer names, project names and real values.

## C.2 Model routing and providers (D-16; §12.2)

All models are reached through one provider-neutral interface (OpenAI-compatible API). **Primary:** a paid cloud provider approved by the company, with EU data residency and contractual exclusion of customer data from training (GDPR); with that approval it may process `internal` and `confidential` data. `restricted` data never leaves local inference. **Secondary:** local inference with Ollama for offline work and experiments. EU data residency and training exclusion are minimum conditions, not a complete assessment: before real project data is sent, the company's data-protection/IT function assesses the provider (subprocessors, provider-side logging and telemetry, prompt and output retention, abuse-monitoring access, contractual terms, and data in the platform's own logs and backups). Each route declares the highest classification it is approved for (`LLM_ROUTE_CLASSIFICATION`); a run refuses before any model call when a source exceeds it. Until a provider is approved, confidential data is processed only by local models.

## C.3 Exchange formats (D-04; §6.3, §9.1)

AP242 for 3D product data; PDF for issued drawings and DXF for editable 2D geometry (including flat patterns for cutting). DWG is not produced; if a contract requires it, it is converted from DXF and recorded as a project-specific exception. Native CAD files remain the editable source (§6.3). The AP242 edition, schema identifier and implementation profile are selected in Phase 0.

## C.4 Parameter status (§10.3, §10.4)

Every engineering parameter in the EKM has one status: `specified` (from an authoritative source or approved requirement; needs its source), `derived` (calculated by an identified rule or calculation service; needs the rule and its inputs), `selected` (chosen by an agent or engineer within documented constraints; needs a rationale), `assumed` (provisional; needs its source; never silently promoted to a fact), `unknown` or `not_applicable` (no value). A specified value is never overwritten by a derived or selected value.

## C.5 Skill packages (S-01; §8.3)

A skill is a versioned package in `skills/<namespace>/<name>/`: `SKILL.md` (frontmatter and procedure), `manifest.yaml` (identity, version, inputs and outputs, tools, permissions, stop conditions), JSON Schemas for input and output, tests and a change log. Permissions use the vocabulary `<resource>.<action>`; a skill whose permissions exceed what the caller may do is refused, not run with reduced permissions. Each package version has a canonical SHA-256 package hash; a released version never changes. In a skill run the model reports values as written and deterministic code verifies and converts them (ADR-0006). Draft skills run only in a development configuration. Skills used by the coding assistant live separately in `.github/skills/`.

## C.6 Decisions that require a qualified engineer or legal advice (E-01 to E-06; §11.2)

These decisions are not taken by the coding agent, by the architect, or by a person without the relevant competence. The product owner appoints a qualified internal engineer as **engineering owner** (an EOM role, §4.4).

| ID | Topic | Who decides |
|:---|:---|:---|
| E-01 | ESP design scope and approved engineering methods | Engineering owner |
| E-02 | Component parameter ranges and design criteria (for example the hopper's minimum valley angle, plate thickness rules, loads) and the rule files that encode them | Engineering owner |
| E-03 | Applicability of EN 1090, EN ISO 3834, EN ISO 5817, EN 10204 and the tolerance classes | Engineering owner |
| E-04 | Applicable regulations and directives, for example the EU Machinery Regulation, ATEX (combustible dust in hoppers), low-voltage and EMC requirements for HV equipment, the Pressure Equipment Directive and CE marking | Compliance/legal advice together with the engineering owner |
| E-05 | Contractual requirements (customer standards, document requirements, liability) | Product owner with legal advice, per contract |
| E-06 | IEC 81346 designation policy: editions and parts, classification tables, aspect conventions, and the relation to designation systems the company and its customers use (for example RDS-PP or KKS) (§6.2) | Engineering owner, with a licensed copy of the standard |

**Rule until these are decided:** real project data may be used as reference and test data (`confidential`). Values that depend on an open decision are `assumed` (C.4). All outputs are marked "DRAFT – NOT FOR FABRICATION". Release stays disabled until the engineering owner is appointed, E-01 to E-03 are decided for the component concerned and the product owner enables it. No output is used for fabrication.

## C.7 Drawing profile (ADR-0016; §9.1)

IAIEP has its own drawing standard, built on the conventions of standards widely used by European steel fabricators. No text, tables or figures of these standards are copied into the repository, and no drawing claims conformance to them (ADR-0013). Editions are listed in the standards register (ADR-0011).

| Topic | Basis |
|:---|:---|
| Sheets; title block; projection | ISO 5457; ISO 7200 (status always "DRAFT – NOT FOR FABRICATION", C.6); first angle, ISO 5456-2 |
| Scales; lines, views, sections and details; lettering | ISO 5455; ISO 128 series; ISO 3098 |
| Dimensions | ISO 129-1 |
| Weld symbols | ISO 2553 (system A); welds are data in the plan, never drawn by hand |
| Weld quality | EN ISO 5817, level C assumed until E-03 |
| General tolerances | EN ISO 13920, classes B and F assumed until E-03 |
| Parts list; item references | ISO 7573 by fabrication sub-assembly; ISO 6433 |
| Model as master; drawing scope; document kinds | ISO 16792; ISO 29845; IEC 61355-1. One 3D model per record; every drawing is generated from it with a scope (the record, a sub-assembly or a part); a part may appear in several drawings under one UUID; each parts list shows direct children and points to their drawings; a drawing register per record |

The drawing set is a general arrangement drawing (elevations, top view, isometric view, sections, details, parts list, general requirements), one drawing per fabrication sub-assembly (sub-assemblies may be nested), part drawings where a flat pattern is not enough, and DXF flat patterns (C.3). Drawings are made per subsystem first; an ESP general arrangement follows when subsystem records are connected by interfaces. Every drawing element is generated from data; corrections are made in the data, never in the drawing (F-1). A company or customer drawing standard (E-05) replaces the affected items by ADR.

## C.8 Check verdicts and acceptance rule sets (ADR-0028; §9.1, §10.4, §11.3)

Every check result is `pass`, `fail`, `inconclusive`, `not_applicable` or `not_run`; whether its criterion is approved is recorded separately, and a pass against an unapproved criterion is never a plain pass. A design is checked against versioned acceptance rule sets, IAIEP's machine-readable form of acceptance rules: every rule input is bound to the source it must come from (geometry of the built design, a record parameter or a simulation result), so a missing, typed-in or out-of-date value is `inconclusive`, never a pass; limits carry units; tolerances cover numerical noise only; no applicable rule is never a pass; a waiver is recorded next to a failed verdict and never changes it. Rule sets from licensed standards are kept outside the repository and the AI assistant's workspace (C.6, ADR-0013). The CAD and simulation workbench design (change requests, revisions, simulation acceptance) is a design input below this document.

A built design is checked to be **one body** (ADR-0033): a part joined to nothing fails the system's arrangement check. A gap proven from the plan (convex hulls, a lower bound) can fail the check; only the measured CAD model can pass it. Within one subsystem a separate body is `inconclusive`, since it may be joined through another subsystem. Joints are declared (ADR-0034): which part is welded, bolted or resting on which, each with a source and approved by the engineering owner; a declared joint whose parts do not touch is an error, and until a design's joints are complete, whether its parts are joined is `inconclusive`.
