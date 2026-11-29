# ADR-0013: Designation policy for the concept prototype (spike P0-2)

- **Status:** Accepted for the concept prototype; E-06 stays open for production use
- **Date:** 2026-11-29
- **Related:** v4 §6.2, §10.1, AD-05, AD-08, Appendix C.6 (E-05, E-06); ADR-0008, ADR-0011; gap G-6

## Context

v4 adopts IEC 81346 principles for identification and structuring (AD-05), but says the exact rules, classification tables and "national/industry conventions" are set by an IAIEP designation policy (§6.2). P0-2 was to settle that policy with the engineering owner (E-06).

The product owner's answers (29 Nov):

1. The company uses **KKS** (the power-plant identification system of the VGB guidelines).
2. No licensed copy of IEC 81346 is available yet.
3. Licences for the other standards are probably available. IAIEP is a **concept prototype** to show the concept.

Evidence from the confidential reference drawings, read locally and not committed: the company's parts-list template has a column titled "Drawing / Specification / KKS". In the reference delivery that column holds drawing and specification numbers; no KKS-shaped codes were found in 300 drawings. KKS is part of the company's drawing practice, but for these components it was not used.

## Decision

1. **Two kinds of designation, kept apart.**
   - IAIEP's own **internal structure** (record → element/component → part) follows the IEC 81346 *principles*: product aspect, levels with letter code and number. It drives sub-assemblies, parts lists and the model structure.
   - **Plant designations required by a customer or the company**, KKS in particular, are recorded as additional designations of the same object, under the scheme that issued them.
   - Neither is an identity; the persistent UUID is (§10.1, AD-08).
2. **Designation policies name their scheme.** Phase 2 extends the policy format with a `scheme` (`iec81346`, `kks`, or a company scheme) and the syntax of each level as data. KKS's level structure (plant, function or system, equipment unit, component) is entered from the company's KKS guidance by the engineering owner, not written from memory into code.
3. **Proceeding without licences is acceptable for the concept prototype**, on these conditions:
   - designation codes stay **placeholders**, marked draft (as `esp.designation-draft` is today)
   - no text, code tables or classification lists from IEC 81346, the VGB KKS guidelines or other paid standards are copied into the repository
   - no output claims conformance to IEC 81346 or KKS
   - every drawing stays "DRAFT – NOT FOR FABRICATION" (Appendix C.6)
4. **Before production use** (a real project delivery), E-06 must be closed: licensed IEC 81346-1/-2 (or the edition current then) and the VGB KKS guidelines available, the engineering owner approves the policy, and the customer's designation requirements are taken from the contract (E-05).

## Consequences

- Phase 0 is complete: P0-1 to P0-5 each have an ADR (ADR-0009 to ADR-0013). Phase 1 can start (ADR-0008).
- G-6 (multi-aspect designations) now also covers KKS as a second designation scheme; Phase 2 implements both scheme support and multiple designations per object.
- The parts list can later show the KKS designation in the company template's existing "Drawing / Specification / KKS" column when a project uses KKS.
