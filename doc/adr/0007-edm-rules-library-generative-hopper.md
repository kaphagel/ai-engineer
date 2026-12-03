# ADR-0007: General design model, rules as data and a component library instead of a programmed hopper

- **Status:** Accepted by the product owner, 2026-11-27, with migration step 1 time-boxed as a prototype and a go/no-go decision after it (see Migration)
- **Date:** 2026-11-27
- **Related:** spec §1, §10.7, §10.8, §11.2, §11.6, §12.3, §12.4, §6.8.2, §24.3, §25 Phase 1 and GE-01 to GE-08; ADR-0004, ADR-0005, ADR-0006
- **Supersedes in part:** ADR-0005 (the plan generator as written; the worker, plan schema and option 2A stay)

## Context

ADR-0005 moved the hopper geometry from the CAD worker into the ESP domain package. The worker is now general, but the layer above it is still a programmed hopper:

- `iaiep_esp.hopper.geometry`, `parts` and `plan` (about 1,400 lines) fix the topology in Python: four walls with fixed names, one panel per wall and tier, vertical stiffeners, one bracket arrangement, bracing at the column lines. Sizes change through parameters; arrangements need new code.
- The input set (`HopperCase`) is the parameter sheet of that template: values with a source string, without parameter status, relationships, interfaces or datums (§10.7).
- Most engineering rules are code. Only the stiffener spacing and the valley angle are data with an approval flag (`rules.py`, `DesignBasis`); beam extensions, bracket layout and bracing placement are written into functions.
- `calculation.py` (534 lines) is a second hand-written hopper used as the independent check, so every feature is written twice.
- Parts are placed in global coordinates computed in Python. The plan has no "on this face", "between these stiffeners" or "connected through this interface", so every new part needs new placement code.

The step 6 accessories (inspection doors, level studs, protective covers) made this visible: the obvious next step was more hopper-specific input fields, generator code and calculation code for each accessory. That contradicts §1 ("must not be limited to … parameterizing a predefined catalogue of finished component templates"), §12.4 ("must not encode every possible equipment component as bespoke application code") and the GE-04 no-bespoke-code criterion.

The product owner's requirements (2026-11-27):

1. Hoppers of different sizes must work from data and rules. **Not every part scales with the hopper:** standard bought-in products (for example the inspection door) always have the same size; rules decide how many there are and where they go.
2. There are **rules for each sub-assembly** (interpreted as the company's sub-deliveries and assemblies, for example hopper shell, stiffening, supports, inspection door; to be confirmed).
3. The **AI proposes** the configuration; deterministic code derives, sizes and checks; a person approves (§12.3, §11.1).
4. Checks become **generic geometry checks plus rule checks**, with independent formulas only for key values.
5. Rules start as **draft rule files** written for the prototype (not approved); they are revised with the engineering owner when the prototype is ready.

## Options

| Option | Description | Assessment |
|:---|:---|:---|
| A | Continue the programmed generator; add accessories as code | Fastest for step 6; fails GE-04 and §12.4; every new arrangement or component costs code twice (generator and calculation) |
| B | Make the generator configurable (more switches and options in `HopperCase`) | Moves the problem: a growing parameter sheet is still a template; options multiply |
| **C** | General design model (EDM), rules as data per sub-assembly, component library, placement by reference, generic geometric capabilities, AI-proposed configuration | Matches §10.7, §11.2, §12.3, §12.4; larger refactoring; parity with today's results must be shown before the old code is removed |

## Decision

**Option C**, built in steps that keep the current pipeline working until the new path reaches parity.

### 1. Engineering Design Model (EDM)

A generic, schema-versioned EDM in the core (`src/iaiep/edm/`), extended by domain schemas (§4.3, §10.7). In Phase 1 it is a JSON document; storage in PostgreSQL follows Phase 4.

- **Parameters** with quantity, value, unit and **status**: `specified` (source document), `derived` (rule ID, version and inputs), `selected` (by the AI or a person, with rationale), `assumed`, `unknown`, `not_applicable`. A derived value never overwrites a specified one; conflicts are kept and reported.
- **Assemblies and parts** with roles (the sub-assembly structure the drawing set and BOM need).
- **Component instances**: a library item (section 3) with its exact revision, a host (part and face), a placement in the host face's own coordinates, and its interfaces.
- **Datums, faces and interfaces** (for example the top flange to the casing, the outlet to the conveyor, a door opening).
- **Relationships** as a typed directed graph (`derived_from`, `constrained_by`, `located_relative_to`, `interfaces_with`), with cycle detection; coupled values (for example height from valley angle and storage volume) go through an explicit solver with a convergence criterion.

### 2. Rules as data, per sub-assembly

Rule packages in the domain package, one per sub-assembly (`domains/esp/src/iaiep_esp/data/rules/<sub-assembly>/rules.toml`, for example `hopper-shell`, `hopper-stiffening`, `hopper-supports`, `hopper-accessories`), in TOML. Each rule carries the fields of §11.2: ID, version, type (`equation`, `constraint`, `selection`, `placement`, `check`), applicability, expression or parameters, units, source, approval state and test cases.

- A **generic rule engine** (`src/iaiep/rules/`) evaluates rules in dependency order. Expressions use a small, restricted language (arithmetic, comparisons, `min`/`max`/`ceil`, table lookup, units); they are parsed, never executed with `eval`.
- **Placement rules** are general functions with parameters, for example "distribute along a host edge, spacing at most s, centred, avoiding zones", "place on a host face at (u, v)", "one per n metres of wall". They contain no hopper knowledge; the rule file says how they are used.
- The first rule files are **drafts written for the prototype**, marked `approved = false` with source "prototype draft rule". They replace the current hard-coded choices one for one, so the results do not change. The engineering owner revises them later (E-02); a change is a rule-version change, not a code change.
- Rule files describe the **design** (the EDM), not drawings. What a drawing shows (views, sections, details, which dimensions) is a separate drawing definition, derived from the model; drawing rules, if needed, are kept apart from design rules.

**Extending the rules.** A new need is met at the lowest of three levels:

| Need | Cost |
|:---|:---|
| A new rule of an existing type (another spacing, limit, position, relation) | Data only: a rule file entry with its tests |
| A new rule type or placement function (for example "at a weld seam", "profile from a table by span") | One generic function with tests, written once, usable by every sub-assembly and domain |
| A new geometric capability (for example a bent plate, a perforated plate, a member between two nodes) | One general capability, written once (GE-04 rule) |

A rule that cannot be written as an expression (a strength check, a coupled or iterative calculation, a solver) calls a **registered calculation service**: versioned, tested code with a declared method, inputs and validity range (§11.3). Rules are therefore never limited by the expression language, and the expression language stays small. Rule files, the EDM and the plan carry a schema version, so their formats can evolve with a migration.

### 3. Component library

Library items as data in the domain package (`domains/esp/src/iaiep_esp/data/library/`), with the fields of §12.4: ID, revision, kind, applicability, interfaces, envelope, clearance zones, mass, material and approval state.

- **Standard products** (bought-in or company standard, for example the inspection door, the level indicator, the level stud): **fixed geometry**. They do not scale with the hopper; their interfaces (for example the wall opening and the frame) and clearance zones (for example access in front of a door) are part of the item. The BOM lists them as bought-in items with catalogue mass and drawing number.
- **Parametric items** (for example a support bracket, a protective cover): geometry from their own parameters and rules, placed through their interfaces.
- Company data (real door sizes, drawing numbers) stays in the git-ignored reference data (D-15); committed items are synthetic.

### 4. Generic geometric capabilities and the plan

The plan builder (`src/iaiep/cad/`, platform side, pure Python, no equipment knowledge) turns the EDM into the worker plan (`iaiep.cad.plan`). Placement is resolved on the platform, so the worker stays a simple executor and the checks see the same coordinates. Capabilities, each tested on its own:

- **Shell from sections**: a ruled shell through planar section polygons at given levels, divided into panels at given levels, plate thickness outwards, mitres at bends. This covers pyramidal hoppers, troughs, transversal troughs and offset outlets as different sections, not different code.
- **Edge members**: a profile along a panel edge (tier and top beams).
- **Patterns**: profiles on a face in a direction with a spacing rule, avoiding zones (stiffeners).
- **Component placement**: a library item on a host face at (u, v), with its interface turned into plan operations (an **opening** is a `cut` with a prism, already foreseen in ADR-0005).
- **Groups**: sub-assemblies for the BOM and the drawing set.

Plan schema additions: `cut` with a prism, a `bought_in` part (envelope solid, catalogue mass, no flat pattern), `group`.

### 5. Design synthesis: the AI proposes

The `esp.hopper-design` skill (§6.8.8) has the model propose the configuration: which sub-assemblies and library items, which rule set, and the `selected` values the rules leave open (for example which panel gets a door and where), each with a rationale. The rule engine derives every other value; the model never sets a derived value or invents a criterion (§6.8.5, §11.1). The proposal is validated (schema, rules, constraints, checks) before CAD, and a person approves it.

For tests and replay there is a deterministic proposer that makes the same kind of proposal from rule defaults, so CI does not need a model (ADR-0006 pattern).

### 6. Checks

- **Generic geometry checks** on the model: valid solids, no interference, keep-out regions, clearance zones of library items free, every part connected to its host, openings matching the interface of the component placed in them, flat patterns matching the model, BOM matching the model.
- **Rule checks**: every `constraint` and `check` rule is evaluated again on values **measured on the model**, not on the values the plan was built from.
- **Independent formulas** only for key values: capacity, wall slopes, valley angle and critical interface dimensions, in a small module written separately from the plan builder.
- Most of `calculation.py` is removed once these checks cover it.

## Migration

Each step keeps the synthetic case, the sizing demo, the reference case and the variant sweep passing; the old and new paths are compared until they agree, then the old code is removed.

1. **Prototype, time-boxed:** EDM schema, rule engine and rule file format; rule files for the hopper shell; shell-from-sections capability, with parity of the hopper panels with the current generator. **Second sub-system in the same step:** a casing wall with an inspection door, built from the same machinery (shell from sections, a library item placed on a panel, an opening cut) and run through the worker. If the casing wall needs hopper code, the design is wrong and is revised before continuing. The product owner then decides go/no-go for the full migration.
2. Edge members, stiffener patterns, supports, brackets and bracing as rule files and library items. Parity of the full model, BOM and drawing.
3. Checks as in section 6; remove the duplicated calculation.
4. **Accessories (former step 6)** as library items and placement rules: inspection door (standard product, opening, clearance zone), level stud and indicator, protective cover. First proof that a new part needs data, not code.
5. AI design synthesis through `esp.hopper-design`; deterministic proposer for CI.
6. GE-04 as data-only cases: offset outlet, transversal trough, pyramidal hopper with a different tier division, horizontal stiffeners. A case that still needs code shows a missing general capability, which is added once and recorded.

## Consequences

- New sizes, arrangements, accessories and later components (conveyor, casing walls, nozzles) become data, rules and library items; capability code is written once and reused.
- Engineering knowledge becomes visible and reviewable as rule files with an approval state, which the engineering owner can revise without reading Python.
- Standard products stay fixed while the hopper scales, by construction.
- Cost: steps 1–3 are a substantial refactoring with no new visible feature; accessories come after them. The expression language and placement functions must be kept small, or they become a programming language of their own.
- Risk: the AI may propose poor positions or configurations. Mitigation: rules bound what it may select, checks catch violations, a person approves.
- The second hand-written hopper disappears, so independence rests on rule checks on measured values, generic geometry checks and a few independent formulas.

## Open questions

1. Is "rules for each sub" the company's sub-delivery structure (for example hopper, inspection door), a finer sub-assembly split, or both?
2. Rule file format: TOML proposed (as the input sets); YAML only if the engineering owner prefers it.
3. Clearance zones of standard products (door access, probe withdrawal length) come from the product drawings; who confirms them?

## Progress

**2026-11-27: step 1 prototype built** (for the product owner's go/no-go decision):

- Core, no equipment knowledge: `iaiep.rules` (restricted expressions parsed from the syntax tree, no `eval`; rule file model; engine with dependency order, cycle detection, bisection solver, given values winning over rules, constraints with approval state, rule test runner), `iaiep.edm` (EDM with parameter status and provenance, elements, placed components, design patterns; component library items), `iaiep.cad.shell` (shell from sections), `iaiep.cad.placement` (library item on a plate: opening, envelope, clearance zone), `iaiep.cad.build` (EDM to plan parts) and `iaiep-build` (EDM to checked model, drawing, BOM, DXF; generic checks).
- Plan schema 2 and worker template `weldment` 0.2.0: prism cuts (openings), bought-in parts (envelope with catalogue mass, own BOM items, any overlap is an interference), openings in flat patterns and DXF, keep-out hits name their region, geometry signature independent of the sign of zero.
- Hopper: the wall panels come from the EDM (`iaiep_esp.hopper.edm`), the rule package `esp.hopper-shell` 0.1.0 and the pattern `hopper-trough`; generator `esp.hopper` 0.8.0. Panels and mitres equal the programmed generator on 7 synthetic variants, the sizing demo and the reference case (unit test keeps comparing until `geometry.py` is removed); the full pipeline gives the same model, BOM, flat patterns and checks.
- Second sub-system: `domains/esp/examples/casing_wall_synthetic.toml` (casing walls in panel rows with two synthetic standard doors, rule package `esp.casing-shell`) builds with the same machinery and **no casing code**; 17 generic checks pass.
- Not yet: stiffeners, beams, supports and bracing still come from the programmed generator (step 2); placement rules (`distribute`, …) and per-component rules; the AI proposer (step 5); unit algebra in expressions (values carry declared units only).

**2026-11-27: step 2 built** (go/no-go evidence):

- Five general capabilities in `iaiep.cad.members`, each knowing plates, edges, faces, levels and sections but no equipment: `edge_members` (beams at panel joints or on the top edge, with extensions and splits), `face_pattern` (members standing on plate faces at given offsets or bays, or distributed by a spacing rule between the plate ends and fixed lines; members stop below another element's zones), `column_stubs` (profile with cap and base plate at grid points; the host is the top plate facing the point), `wall_brackets` (plates between a column and a sloped wall as boxes in a local frame, trimmed by the wall, with the layout vocabulary centred / row / ends / beside), `spans` (members across the shell between opposite inner walls, with end plates and truss webs). Expressions gained `linspace`, `sign`, list repetition and capability functions such as `wall(z)`; elements gained `when` and `sequence`.
- Hopper knowledge moved to data (generator `esp.hopper` 0.9.0): rule package `esp.hopper-structure` 0.1.0 (support grid, column lines, top beam splits, bracing positions, tier beam extensions), the pattern `hopper-trough` (which capabilities, the bracket layout template, names and descriptions) and the input-set adapter `iaiep_esp.hopper.edm` (field mapping only). The hopper plan now comes entirely from the EDM (`parts.py` is no longer used by the plan).
- **Parity:** all profiles and fitting plates equal the programmed generator on 9 cases (7 synthetic variants, the reference case with explicit layouts and with rule layouts, the sizing demo), within 0.0011 mm; the difference is the old code's rounding of rule results to 0.001 mm. The reference pipeline is bit-identical (same geometry signature); the synthetic and demo pipelines differ by at most 0.001 mm; all three pass 77 checks.
- **Reuse:** the synthetic casing gained row beams and stiffeners from the same capabilities with data only; a door placed on a stiffener line is reported as an interference.
- **Findings:** (1) the old generator placed bracing outside a pyramid narrower than the column lines without notice; `spans` refuses. (2) The bracket layout vocabulary and its three expressions (half width, first end, keep on host) were shaped to reproduce the simplified bracket of ADR-0004; a real company bracket may need more vocabulary (medium risk, not hopper code). (3) Capability conventions are structural, not hopper-specific (for example a joint member sits under the next plate of the wall), but they are conventions and must be documented per capability. (4) The negative control found that `iaiep-build` sent only plates to the worker; the part-set check now covers every part.
- Still programmed: the keep-out region, the drawing definition and the independent `calculation.py` (with `rules.resolve`), all step 3/4; `geometry.py`, `parts.py` and `rules.py` stay until then as the parity reference.

**2026-11-28: step 3 built** (the programmed hopper is gone):

- General checks in the core (`iaiep.cad.checks`), used by `iaiep-hopper` and `iaiep-build`: model against plan (every part present; plate flat size, area and position; bounding box and volume of every member, other plate and bought-in item, by role), solids valid, no interference, keep-out regions free; BOM counts and masses against the plan (`iaiep.cad.plan_geometry`); every DXF (closed outlines, one per opening, size); PDF (status marking and every planned dimension); native model. Rule checks: every constraint with its approval state, again on values measured on the model (`rule.<id>.measured`), and `design.assumed_values` listing what is only assumed. A pass is never plain when the rule is not approved or an input is only assumed.
- Hopper-specific checks reduced to the independent key values (`iaiep_esp.hopper.key_values`: inside top opening in closed form, slopes, valley angle, capacity by exact polynomial integration) against the rule values and the model (slopes and the valley angle measured from the plate normals; worker template `weldment` 0.3.0 reports them).
- Keep-out region (`keep_out` of the shell capability) and drawing definition (`drawing_layout` in the design pattern: views, dimensions and notes as expressions, with `each` and `when`; builder `iaiep.cad.drawing_def`) are data. A `capacity` rule joined `esp.hopper-shell`.
- Removed: `calculation.py`, `geometry.py`, `parts.py`, `rules.py` (about 1,800 lines) and their tests. Before removal the current plans of three variants were saved as regression plans (`domains/esp/tests/golden/hopper_plans.json`); the plan is compared with them within 0.01 mm. Sizing (`iaiep-hopper-size`) uses the rule values.
- **Result:** synthetic, reference and demo pipelines give bit-identical geometry and BOM to step 2; 72 checks each, 0 failed. Fewer check lines than before (77) because per-panel and per-group lines are now one check per role with the worst deviation; the reference run now reports 4 unapproved instead of 1, because our draft rule packages are not approved even where the design basis criterion is.
- Skill `esp.hopper-design` 0.3.0 (draft) describes the new procedure and tools.

**2026-11-28: step 4 built** (accessories as data):

- Library items are a union by mounting (`iaiep.edm.library`): `wall_opening` (standard product: opening, envelope, clearance zone; inspection door) and `nozzle` (pipe through the wall on an axis tilted into the vessel, flange, bought-in instrument with a withdrawal zone, optional inner shield of two flat legs clipped to the inner face; level indicator stud with protective cover). `iaiep.cad.placement` turns both into general plan operations; each placement also reports the zone it occupies on the host face.
- Components are placed right after their host element, so `face_pattern` interrupts members where they cross a component (`interrupt_margin_mm`, pieces shorter than `min_length_mm` left out; trimmers not modelled).
- The hopper input set has a generic `components` list (library item, panel, position, tilt, source); `iaiep-hopper --library DIR` adds company items. Generator `esp.hopper` 0.10.0.
- General check `model.openings` replaces the door-only check: every planned opening (also oblique pipe holes) is found on the model with its planned flat size; plate masses account for oblique holes; keep-out checks cover access and withdrawal zones; any overlap of a bought-in envelope is an interference.
- Synthetic hopper: 2 doors, 2 level indicators with covers, 82 checks pass. Reference case: the company door and level stud as confidential library items (sizes from their issued drawings; probe size and mass, door depth, clearance zones, positions and tilt assumed), 82 checks pass. **Finding:** the GA shows the end door in the lower end wall, where a 920 mm frame cannot fit an end wall that is 400 mm wide at the slot; placed in tier 2 instead, question for the engineering owner.
- Not modelled: the shield's angle-bar stiffener and its bend (two flat legs instead of one bent plate), trimmers around openings, corner plates, heating; those follow with the drawing set and fabrication details.

**2026-11-30: the hopper is an EKM record** (the last hopper-specific build code is gone):

- The hopper input set (`HopperCase`), its converter to an EKM record, the hopper plan builder and the `iaiep-hopper` command are removed. The hopper is `domains/esp/examples/hopper_synthetic.toml`, an EKM record like the casing, built by the generic `iaiep-build`.
- A record may name a design pattern (`pattern = "esp.hopper-trough"`): the loader merges the pattern's elements, components, rule packages and drawing layout and records it as `based_on`, so a written `ekm.json` reloads without the pattern. Patterns carry an ID and version.
- A domain package registers its content (rules, library, policies, patterns; entry point `iaiep.content`, selected by the record's `domain`) and its checks per pattern (entry point `iaiep.verification`). `iaiep-build` needs no content options; `--library DIR` and the others add directories on top (for example the confidential company items). The hopper's key-value checks, measured slopes and reference comparison are the ESP verifier for `esp.hopper-trough`, with the same check IDs as before.
- The input set's safeguards became data or general checks: new constraints in `esp.hopper-shell` 0.2.0 (tiers positive, slot within the top, end wall vertical part below the top) and `esp.hopper-structure` 0.2.0 (tier beam extensions per joint, bracket within the top tier); the builder names a missing or wrong section, a duplicate stiffener layout and a strut division out of range; a rule that cannot be evaluated names the constraints the given values break.

**2026-11-30, evening: instrument rod modelled** (worker template and builder 0.8.0):

- `NozzleItem.instrument` supports optional connection, housing, sensing-rod length/diameter and rod material. If rod dimensions are provided, the generic nozzle placement creates a solid Tube inside the vessel on the nozzle axis. No reference rod value is invented when the datasheet values are absent.
- The synthetic level nozzle declares explicit rod dimensions as assumptions. A general `model.instrument_rod_protected` check requires each modelled instrument rod to have a protective shield in the same vessel zone.
- The cover bend and angle bar, and the stud weld plate/blind flange/gasket/bolts/socket detail, remain unapplied and require measured reference detail or datasheet values rather than guesses.
- Profile BOM mark prefixes are now checked for collisions by the worker; equivalent role prefixes such as `R` receive the next unused mark number so assembly grouping cannot map one mark to two different parts.
- Sizing writes an EKM record (`ekm_record.json`, sizing schema 3); the workflow `esp-hopper` 0.2.0 runs the generic build. Skill `esp.hopper-design` 0.5.0 (draft) takes the EKM record.
- **Result:** the synthetic hopper's plan and drawing are identical to the old route (192 parts; only the generator text in the title block differs). The reference hopper gives identical geometry, key values and reference differences; 93 checks, 0 failed (88 before, plus the 5 new constraints, all against unapproved rules).

**2026-12-01: sizing flexibility** (analysis of 1 Dec; regression test `domains/esp/tests/test_sizing_sweep.py`):

- A plan-level sweep resizes the synthetic hopper, casing and screen field (length, width, height, tiers, rows, bays, plate count and length) and states for each variant: must build, must build and fail a named rule, or must be refused for a real design conflict. Before the changes below, 12 of 29 variants were refused or silently wrong; after them none are.
- **Relative placement:** placement expressions may use the host plate's flat size (`host.width_mm`, `host.height_mm`), so an accessory centred, or placed from an edge, follows its panel. The synthetic and reference hoppers use it. The reference accessories moved by at most 0.047 mm, which is the rounding of the hand-transcribed positions; all other parts are unchanged.
- **Column hosts:** a support column stands on the top plate whose top edge it is beside. Before, it took the plate whose outward direction gave the largest dot product with its offset from the centre, which put inner columns of long hoppers on the end walls ("gusset plate lies entirely inside the wall"). Corner columns keep the old rule; the reference hopper's geometry is unchanged. A hopper 1.5 times as long builds in FreeCAD with 0 failed checks.
- **Derived lists:** `esp.casing-shell` 0.2.0 derives the row beam extensions per row joint (`row-beam-extensions`), so the number of rows can change.
- Real conflicts stay refused, with the component and panel named: the synthetic door (1300 mm envelope) does not fit a tier panel that is lower than that.
- **Still not covered:** structural sizing. Plate thickness, profiles, stiffener spacing and bays remain inputs, so a larger hopper keeps its plates and beams and passes the checks. There are no load or strength rules yet (E-02, E-03).

**2026-12-03: part identities that survive a resize** (builder 0.12.0):

- Part names, and the part UUIDs derived from them (ADR-0008), no longer contain coordinates. `column_stubs` tags a column by its grid position: a letter per `grid_y` line and a number per `grid_x` line, both counted in ascending position (`Stub-A1`, `ColumnPlate-B3`, `Bracket-A2-05`). `spans` numbers its positions the same way (`Bracing-1`, `Strut-2-J1`, `Truss-1-web`). A grid with the same line twice is refused.
- **Result:** the geometry of every example and regression plan is unchanged; only 106 names changed, one to one (the golden plans were renamed accordingly). A synthetic hopper 1.5 times as long now shows 27 parts added and 1 removed, with 181 changed, instead of 125 added and 99 removed. The remaining additions are the extra stiffeners a longer wall needs. The one removal is a stiffener split by a door into `-1` and `-2`. Both are real changes.
- **Limits:** a part keeps its identity only while its position number does. Adding a column line or a stiffener renumbers those after it. Explicit, persistent part identities (for example kept by an approved revision) belong to the Phase 2 EKM store.
- The reference hopper's parts are renamed the same way, so its geometry signature changed once (new baseline in `doc/PROJECT_STATUS.md`); its geometry, BOM and reference differences are unchanged.
