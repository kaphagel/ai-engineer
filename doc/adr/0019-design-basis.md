# ADR-0019: Design basis: company and project engineering values as layered data

- **Status:** Accepted (product owner, 4 Dec 2026); first step built (the bend rule)
- **Date:** 2026-12-04
- **Related:** v4 §3.3 (deterministic where possible, provenance), §5.3 (authority), §8.3, §9.4 (calculation services), §10.3, §10.4 (controlled property definitions), AD-09, AD-10; Appendix C.4 (parameter status), C.6 (E-02, E-03); ADR-0007 (rules as data), ADR-0017 (the open bend rule); gaps G-1, G-2
- **Code:** `src/iaiep/ekm/design_basis.py`, `src/iaiep/ekm/content.py`, `src/iaiep/data/design-basis/`, `lookup` in `src/iaiep/rules/expressions.py`, `iaiep-build --design-basis DIR`

## Context

Many values a design needs are not part of one design, and the engineering owner has not given them yet (E-02, E-03): the bend rule (K-factor or bend table), the plate-thickness and stiffener-spacing rules, design load cases and safety factors, section properties, the sizes of the company's standard inspection doors. Until 4 Dec each record carried its own assumed copy (for example `k_factor = 0.33` in every bent-plate record). Replacing the assumption later would have meant editing every record.

The product owner does not involve the engineering department at this stage and asked for a general fix that the company's rules can replace later, and whether that knowledge belongs in RAG or in TOML files.

## Options

| Option | Assessment |
|:---|:---|
| RAG over company manuals as the source of values | A model retrieves text and states a value; the same question can give different answers, the value is not testable or versioned, and the platform cannot show that it is right. Contradicts v4 §8.3, §9.4 and Appendix C.4. Useful later to *find* a rule in a manual and *propose* a design-basis entry for approval |
| Keep values in every record | No change; the open questions stay scattered and every company answer means editing records |
| **Layered design basis as data** | Values and tables in versioned files with status and source; a higher layer replaces a lower one; records and rules use them by name. Formulas that do not fit data go to registered calculation services (ADR-0007) |

## Decision

1. **Design-basis files** (TOML, schema 1): an ID, a version, a **level**, a description and named **values**. A value has a description, a unit, a status (`specified` or `assumed`, Appendix C.4) and a source; a **table** also has `columns` (its keys and its result), and every row must have that many entries. Values are plain data, never expressions.
2. **Levels**, lowest first: `platform` (defaults shipped in `src/iaiep/data/design-basis/`, all `assumed`), `domain` (defaults of a domain package, entry-point key `design_basis`), `company` (extra directories, `iaiep-build --design-basis DIR`; the real company files are confidential and stay git-ignored, Appendix C.1), `project` (applies only to a record that names it in `project_basis`). A higher level replaces a lower one value by value; a value the record gives itself replaces them all.
3. **Consistency:** two files of the same level in effect must not give the same value, a project file must be named to apply, and a higher level must keep a table's columns and a value's unit (so records and rules keep working when the company replaces a table).
4. **What a record receives:** only the design-basis values it refers to by name (in its elements, components, parameters, drawing layout or rule packages) become parameters, with their status and the source `design basis <id>@<version> (<level>): <source>`. The record lists every file in effect in `design_basis` (provenance; reported in `report.json` and `report.md`). An assumed value is reported by `design.assumed_values` as before, so nothing assumed looks established.
5. **Tables** are read with the expression function `lookup(table, key, ...)`: the first row whose keys match gives its result. A key matches as `"*"`, as a closed range `[low, high]`, as a text pattern with `*` and `?`, or by equality. The fallback row goes last.
6. **First use, the bend rule (ADR-0017):** the platform default `bend_k_factors` (columns material, thickness_mm, inner_radius_mm, k_factor) has one fallback row K = 0.33, assumed; `bend_rule_note` is the drawing note that goes with it, so a company file that gives a bend table also gives the note. Every bent element looks up its own K: `k_factor = "=lookup(bend_k_factors, material, <thickness>, <inner radius>)"`. The synthetic examples and the local confidential reference records were changed this way; their plans and geometry are unchanged.

### The other open questions, on the same mechanism (later steps)

| Open question | Design-basis form | Code needed once |
|:---|:---|:---|
| Inside or outside web dimension (ADR-0017) | The existing `legs_measured` argument of `bent_plate`, set per record from a design-basis value if the company has one convention | none |
| Plate thickness, stiffener spacing, profile choice (E-02) | Selection tables, read with `lookup` in rule packages | none |
| Section properties (G-1) | Computed from the section dimensions already in the catalogue; a shared section catalogue as a design-basis table | the property calculation |
| Design load cases, design code, safety factors (E-02, E-03) | Load-case tables and factors as data; the method that checks a plate or stiffener against them is a registered, versioned calculation service with test cases (ADR-0007 §2, v4 §9.4) | the calculation service and its rule type |
| Standard inspection door sizes, instrument datasheets (G-2) | Library size families: one item with a size table, chosen by `lookup` | size families in the library |

## Consequences

- When the engineering owner answers, the answer is a company design-basis file (status `specified`, source the company document), not a code or record change. Every record that uses the value picks it up on its next build; its report names the file and version.
- A synthetic company file (`domains/esp/examples/design-basis/company_synthetic.toml`) shows the form; with it the screen's flat patterns change and nothing else does.
- Records must refer to design-basis values by name; a record that writes its own value keeps it (on purpose, as a one-off override) and does not follow the company file.
- Values are matched by name across the record and its rule packages, a generous scan: a name that only occurs in a description is also given to the record. That is harmless (an unused parameter) and keeps the mechanism free of knowledge of where expressions occur.
- Not yet: design-basis values that depend on other values (they are data only), approval records per value (status and source only), and a design basis in the Phase 2 EKM store; the files move there with the EKM store.
