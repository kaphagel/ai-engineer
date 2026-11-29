# ADR-0012: EKM storage technology (spike P0-4)

- **Status:** Accepted
- **Date:** 2026-11-29
- **Related:** v4 §5.2, §5.3, §7.2, §10.1–10.3, AD-07, AD-08; ADR-0008, ADR-0010; gaps G-3, G-4 (PROJECT_STATUS)
- **Evidence:** `spikes/ekm-store/` (sized synthetic hopper of the end-to-end demo; scale test with 500 copies)

## Context

The EKM connects persistent object identities, parameters, provenance, documents and relationships (v4 §5.2) and must support change and impact analysis (§7.2). Phase 0 had to choose the storage and query technology: relational with JSON, a property graph, or RDF.

## Method

The hopper's EKM record was exported as a dependency graph: record, elements, parts (with UUIDs), parameters with status, rules, drawing dimensions, extracted requirements and source documents, with edges from each node to what it depends on (`derived_from`, `derived_by`, `uses`, `hosted_by`, `part_of`, `owned_by`, `specified_by`, `cites`). One hopper gives 306 nodes and 358 edges. A scale test repeats it 500 times with fresh identities, sharing rules, requirements and documents: 131,543 nodes and 179,000 edges.

The impact query asks which nodes depend, directly or transitively, on a changed node. Two start nodes were used: the extracted requirement for the hopper plate thickness, and the rule with the most dependents. Every store's answer was compared with a plain Python traversal.

| Store | Load (1 / 500 hoppers) | Impact query, 1 hopper (199 / 195 nodes affected) | Impact query, 500 hoppers (99,500 / 97,500 nodes) | Correct |
|:---|:---|:---|:---|:---|
| PostgreSQL 17: node and edge tables, recursive CTE | 0.3 s / 7.8 s | 0.02 s | **0.7–0.9 s** | all |
| Apache AGE 1.6 on PostgreSQL 16: Cypher variable-length match | 0.4 s / 4.6 s | 0.05–0.07 s | **259–267 s** | all |
| Apache Jena Fuseki (community image `stain/jena-fuseki`): SPARQL property path | 0.8–1.0 s / 9.7 s | 0.07–0.26 s | 1.8–4.9 s | all |

AGE enumerates paths rather than nodes for variable-length patterns, so it becomes impractical as soon as dependencies fan out. AGE also needed a hand-written bulk load: creating vertices and edges through Cypher is far too slow, and AGE's ID mapping is not straightforward.

## Findings about the EKM content

These findings matter more than the store choice.

1. **Most provenance is text.** Of the hopper's 67 parameters, only one (the plate thickness) cites its extracted requirement in a form that can be followed (`extraction: <field>`). The sizing results (height, tiers, slot length) cite their rules and inputs as free text. Impact analysis from a requirement is therefore incomplete today (gap G-3).
2. **Element-to-element dependencies are implicit.** Elements refer to the element they stand on by name in their arguments (`host = "shell"`, `extend_over`, `stop_below`). Without these links, a plate-thickness change reached 27 nodes; with them it reached 199. The record must declare them as relationships (gap G-4).
3. **Impact sets are large.** One requirement change touches 199 of 306 nodes of a hopper. Impact analysis must group and rank its results (by object, sub-assembly and deliverable) so an engineer can decide on rework (§7.2: it proposes, it does not invalidate).
4. **Parameters have no identity of their own.** They are addressed as record UUID plus name. That is sufficient for properties, but revisions and baselines (§10.2) need a stable key per parameter: (record UUID, parameter name, revision).

## Decision

1. **The EKM is stored in PostgreSQL**, version 17 or the version current when Phase 2 starts:
   - one row per engineering object with its UUID, kind and revision
   - typed relationships in an edge table
   - records and external representations (EKM record, Systems Modeling API JSON from SysML v2, AP242 references) as JSONB documents or file references
   - impact and traceability queries as recursive CTEs over the edge table, with an index on the target column

   No separate graph or RDF service.
2. **Not chosen:** Apache AGE (unusable for transitive impact at this scale), and an RDF triple store as the primary store (slower, an extra Java service, SPARQL skills needed). An RDF or ISO 15926 export can be added later if a customer or tool needs it (v4 §6.4).
3. **Phase 2 EKM design**, required by the findings:
   - provenance and dependencies as **typed relationships**, never only as text: requirement → parameter, rule → value, element → element, component → host, dimension → parameter
   - the generators (sizing, EKM adapter) write them
   - parameters keyed by (record UUID, name) with revisions
   - impact results grouped and ranked for the engineer

## Consequences

- The schema design, migrations, revisions and baselines are Phase 2 work (v4 §14) and get their own ADR.
- The spike's exporter shows which links the current record lacks. It is the starting point for the Phase 2 relationship model, not a component to keep.
- Running the documented end-to-end demo for this spike uncovered a regression (accessory positions copied from the base case into sized hoppers). It was fixed separately with a regression test (commit `3b732c6`).
