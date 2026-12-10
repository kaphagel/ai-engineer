# ADR-0021: Calculation services and the first structural check (wall stiffeners)

- **Status:** Accepted (product owner, 4 Dec 2026: step 3 of the plan); first service built
- **Date:** 2026-12-04
- **Related:** v4 §8.3 (agent prepares, service executes), §9.4 (calculation services), §11.1, §11.3, AD-09; Appendix C.4, C.6 (E-02, E-03); gaps G-1, G-3; ADR-0007 §2 (registered calculation services), ADR-0019 (design basis), ADR-0020 (system records)
- **Code:** `src/iaiep/calc/` (`Service`, `sections`, `stiffener`), `src/iaiep/cad/structure.py`, check `structure.stiffeners` in `iaiep-build`

## Context

Every build reported `design.structural_sizing` "NOT SIZED": plate thicknesses and stiffeners were inputs, and nothing checked them against a load. The plan (step 3) was to add load cases and a first calculation service, as the pattern for later disciplines (structural, CFD): the load is data, the method is versioned and tested code, and a check calls it.

Two findings shaped the decision:

- The design pressure is a **project** value (from the customer's specification and the TSD), not a company standard. A company default would claim a load nobody gave.
- The wall plates of the examples are thin (5 mm) and span up to about 1.3 m between stiffeners; at a few kPa their deflection is several times their thickness, so small-deflection plate bending does not apply. A plate check needs a large-deflection (membrane) method. A simple beam check of the stiffeners, on the other hand, is valid. Run with an assumed 5 kPa, this conservative method put a real, issued reference design slightly over the yield strength, a further reason not to assume a load.

## Decision

1. **Calculation services** (`iaiep.calc`): a `Service` has an ID and version, a method and its validity in words, inputs and outputs with units, an approval flag (none approved yet, E-02/E-03) and a function. It checks its inputs by name and never extrapolates: inputs outside its validity raise `OutsideValidity`, and the caller reports that case as not checked. A method change is a new version; the check records the service's `id@version`.
2. **Section properties from the outline** (`iaiep.calc.sections`): area, centroid and second moment of area of any polygon, exact for every section the plan draws. No table of section properties is needed (G-1, partly).
3. **First service `iaiep.stiffener-bending@0.1.0`:** a wall stiffener with its attached plate as a simply supported beam over its length, loaded by pressure x tributary width; attached plate width = effective-width factor x plate thickness, at most the tributary width; stress at the extreme fibre, utilisation = stress x partial factor / yield strength; deflection 5qL^4/384EI. Valid for elastic small deflections and a span of at least 5 x depth; the free flange is assumed laterally stable; openings beside a stiffener are ignored (conservative); the plate between stiffeners is not checked.
4. **Check `structure.stiffeners`** on the built plan, for every record: each profile with role `stiffener` on the plate its zone names; the tributary width is half the clear distance to the neighbouring stiffener line or plate edge on each side; span = the stiffener's length. Results:
   - no stiffeners: pass;
   - no load in the record: `pass_unapproved_criterion`, **NOT CHECKED** (never a plain pass; since ADR-0028 `inconclusive`);
   - a material without a yield strength in the design basis: fail (cannot check);
   - any utilisation above 1: fail, with the worst stiffeners;
   - otherwise `pass_unapproved_criterion` (method and factors not approved), with the governing stiffener, and stiffeners outside the method's validity listed as NOT CHECKED (since ADR-0028: `pass` with `criterion_approved = false`, or `inconclusive` when a stiffener is outside the validity).

   `report.md` gets a section with the method, the load and the design-basis values used, and the governing stiffener per panel; `report.json` has every stiffener.
5. **Data:**
   - Loads `design_pressure_kpa` and `design_vacuum_kpa` (the larger governs) are given in the record or driven by its system (ADR-0020). The synthetic ESP gives 3 kPa for both, synthetic.
   - The method's values are in the platform design basis: `steel_yield_strength_mpa` (nominal yield by grade for elements up to 16 mm; other grades and thicker elements need a company table), `steel_elastic_modulus_mpa`, `steel_partial_factor` (1.0, assumed) and `stiffener_effective_width_factor` (30, assumed).
   - The element thickness for the yield lookup is estimated from the outline (2 x area / perimeter).

## Evidence

- Hand calculation (flat bar 10 x 100 on a 10 mm plate, `tests/unit/test_calc.py`) matches to 0.01 MPa; an angle drawn as one outline equals its two legs combined.
- Synthetic ESP at 3 kPa: hopper 54 stiffeners checked, governing utilisation 0.41; casing 42 of 43 checked, governing 0.53, one 250 mm stub beside a door NOT CHECKED (span below 5 x depth). At 8 kPa the casing fails.
- Records without a load (the standalone examples, the reference hopper) report NOT CHECKED; their geometry is unchanged.

## Not yet

- A plate check with a large-deflection method; lateral-torsional buckling of stiffeners; continuous stiffeners and the door frames as supports.
- Dust load on hopper walls and other load cases (temperature, wind, seismic): data in the design basis or project, methods as further services.
- **Sizing** (choosing a stiffener or thickness that passes) on top of the checks; `design.structural_sizing` still reports NOT SIZED.
- Services in rule packages (a `calculation` rule type), services from domain packages (entry points), and the MCP what-if returning the check.

## Consequences

- A structural statement is now evidence with its method, version, inputs and their sources, and an unchecked wall says so.
- Adding a discipline means adding services and checks of this kind; the company's design code replaces the design-basis values and, where the method differs, the service version.
