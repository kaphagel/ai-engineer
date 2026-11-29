# ADR-0011: Standards edition register (spike P0-5)

- **Status:** Accepted
- **Date:** 2026-11-29
- **Related:** v4 §6, §16.1, Appendix C.3, C.6 (E-03, E-06); ADR-0009, ADR-0010
- **Evidence:** [standards-register.md](../standards-register.md) (publisher pages; ISO pages through archived snapshots)

## Context

v4 §6.4 requires that editions, amendments, licensing and conformance claims are verified before standards are used or claimed. Phase 0 needed a register of the editions IAIEP refers to.

## Decision

1. `doc/standards-register.md` is the register. An edition is adopted, or changed, only by ADR, which updates the register.
2. Editions in use: SysML 2.0, KerML 1.0 and Systems Modeling API and Services 1.0 (free, formal OMG specifications); IEC 81346-1:2022 and IEC 81346-2:2019 as the basis of the designation policy, with ISO 81346-10:2022 if RDS-PP applies (E-06); ISO 10303-21 Ed. 3; the CAx-IF recommended practice for user-defined attributes 1.8.
3. **AP242:** the worker writes Ed. 1 (2014), the newest edition its toolchain can write (ADR-0009); the current edition is Ed. 4 (2025). IAIEP states the edition it writes and claims no conformance to a later one. Moving to a newer edition is tied to a FreeCAD/OCCT upgrade and to the receiving system's support (F-2).
4. Licensed standards (IEC/ISO/EN) are not stored in the repository. Whether the company holds copies is recorded per standard; the product owner answers this together with E-06.

## Consequences

- IEC 81346-2 Ed. 3 is close to publication; the designation policy (P0-2) should be written against it if it appears before E-06 is decided.
- The register lists what could not be verified; those entries are rechecked before any formal conformance statement.
