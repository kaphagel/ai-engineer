# Standards edition register

- **Status:** Phase 0 baseline (spike P0-5, [ADR-0011](adr/0011-standards-register.md)); update by ADR when an edition is adopted or changes
- **Date:** 2026-11-29
- **Sources:** publisher pages (OMG, ISO, IEC, MBx-IF, GitHub); ISO pages were read through archived snapshots because iso.org refused direct requests, so status fields may lag by days or weeks. EN editions from EVS (Estonian standards body, a CEN member) as a secondary source.

This register records which editions IAIEP refers to and whether they are available to the project. It is not a declaration of conformity (v4 §6.4). **"Company copy"** says whether the company holds a licensed copy; *unknown* means the product owner still has to answer (PROJECT_STATUS, product-owner actions).

## 1. Standards foundation (v4 §6)

| Standard | Edition used by IAIEP | Current edition | Status and notes | Access | Company copy |
|:---|:---|:---|:---|:---|:---|
| OMG SysML (Systems Modeling Language) | 2.0 | 2.0, formal, September 2025 | Adopted 30 June 2025; editorial update March 2026 for submission to ISO (SysML v2 release notes) | Free | n/a |
| OMG KerML (Kernel Modeling Language) | 1.0 | 1.0, formal, September 2025 | As SysML 2.0 | Free | n/a |
| OMG Systems Modeling API and Services | 1.0 | 1.0, formal, September 2025 | As SysML 2.0 | Free | n/a |
| SysML v2 pilot implementation (open source, EPL-2.0) | release 2026-09.1 (kernel 0.63.1) | 2026-09.1, 2026-10-28 | Reference implementation, monthly releases; pinned in ADR-0010 | Free | n/a |
| IEC 81346-1 Structuring principles and reference designations, Part 1: Basic rules | 2022 (Ed. 2) | Ed. 2, 2022-03 | Published; EN IEC 81346-1:2022 | Purchase | unknown |
| IEC 81346-2 Part 2: Classification of objects and codes for classes | 2019 (Ed. 2) | Ed. 2, 2019-06 | Marked "to be revised"; Ed. 3 at final draft (IEC/FDIS 81346-2), date unknown | Purchase | unknown |
| ISO 81346-10 Part 10: Power plants | 2022 (Ed. 1), if the company or customers use RDS-PP | Ed. 1, 2022-08 | Published; replaces ISO/TS 81346-10:2015. RDS-PP (VGB guidelines) applies 81346 to power plants and succeeds KKS (not verified from VGB) | Purchase | unknown |
| ISO 81346-12 Part 12: Construction works and building services | not used | Ed. 1, 2018-05 | Confirmed | Purchase | – |
| ISO 10303-242 STEP AP242 Managed model-based 3D engineering | **Ed. 1 (2014) written today** (schema identifier `{1 0 10303 442 1 1 4}`, ADR-0009); target: newest edition the toolchain can write | Ed. 4, 2025-08 | Ed. 2 identifier `{… 442 3 1 4}` (2019/2020), Ed. 3 `{… 442 4 1 4}` (2022, withdrawn), Ed. 4 identifier not yet published by MBx-IF; Ed. 4 marked "to be revised", successor project registered | Purchase | unknown |
| ISO 10303-21 Part 21 clear-text encoding (STEP file format) | Ed. 3 (2016) | Ed. 3, 2016-03 | Confirmed | Purchase | unknown |
| CAx-IF Recommended Practices for User Defined Attributes | 1.8 | 1.8, 2021-02-18 | Structure for `iaiep_uuid` and `iaiep_reference_designation` in AP242 (ADR-0009) | Free | n/a |
| CAx-IF Recommended Practices for Persistent IDs | to evaluate (Phase 4) | 1.8, 2026-03 | Candidate for carrying persistent identities in AP242 | Free | n/a |

## 2. Complementary standards (v4 §6.4, to evaluate)

| Standard | Current edition | Notes |
|:---|:---|:---|
| IEC 62424 Process control engineering requests in P&IDs, data exchange | 2016 (EN 62424:2016) | No newer edition found; IEC page not read |
| ISO 15926 Lifecycle data integration for process plants | Parts in force include 15926-2:2003 (to be revised), ISO/TS 15926-4 (new edition in publication), 15926-10:2019, ISO/TS 15926-11:2023, ISO/TS 15926-12:2018, 15926-13:2018; ISO/DIS 15926-100 in development | Which parts apply is open |
| ISO 8000 Data quality | 8000-8:2015, 8000-110:2021 (Ed. 2), 8000-115:2024 (Ed. 2) | Reference for data-quality governance |
| ISO 16739-1 IFC | Ed. 2, 2024-03 | Optional (buildings, structures) |

## 3. Engineering standards referenced in the domain package (E-03 decides applicability)

| Standard | Current edition | Where IAIEP refers to it |
|:---|:---|:---|
| EN 1090-1 Execution of steel and aluminium structures, conformity assessment | EN 1090-1:2009+A1:2011 | E-03 |
| EN 1090-2 Technical requirements for steel structures | EN 1090-2:2018+A1:2024 | E-03 |
| EN ISO 3834-1 to -6 Quality requirements for fusion welding | parts 1–5: 2021; part 6: 2024 | E-03 |
| EN ISO 5817 Welding, quality levels for imperfections | 2023 (ISO Ed. 4) | E-03 |
| EN 10204 Inspection documents for metallic products | 2004 | E-03 |
| EN 10025-2 Hot-rolled structural steels, non-alloy | 2019 | Material designations in input sets and examples |
| EN 10279 Hot-rolled steel channels, tolerances | 2000 | Section catalogue (examples) |
| EN 10056-1 Equal and unequal leg angles, dimensions | 2017 | Section catalogue (examples) |

## 4. Drawing standards (v4 Appendix C.7, ADR-0016)

Conventions used as the basis of IAIEP's own drawing profile; no conformance is claimed.

| Standard | Edition referred to | Used for | Access | Company copy |
|:---|:---|:---|:---|:---|
| ISO 5457 Technical product documentation, sizes and layout of drawing sheets | 1999 + A1:2010 | Sheets, borders, grid zones (FreeCAD template) | Purchase | unknown |
| ISO 7200 Data fields in title blocks and document headers | 2004 | Title block | Purchase | unknown |
| ISO 5456-2 Projection methods, orthographic representations | 1996 | First-angle projection | Purchase | unknown |
| ISO 5455 Scales | 1979 | Preferred scales | Purchase | unknown |
| ISO 128 series Technical product documentation, general principles of representation (parts 1, 2, 3) | 2020 | Lines, views, sections, details | Purchase | unknown |
| ISO 3098 series Lettering | parts as in FreeCAD's ISO font | Lettering | Purchase | unknown |
| ISO 129-1 Presentation of dimensions and tolerances | 2018 | Dimensions | Purchase | unknown |
| ISO 2553 Welding and allied processes, symbolic representation on drawings, welded joints | 2019 (system A) | Weld symbols | Purchase | unknown |
| EN ISO 13920 General tolerances for welded constructions | 2023 (replaced the 1996 edition) | General tolerances, classes B and F assumed (E-03) | Purchase | unknown |
| ISO 2768-1 General tolerances, linear and angular | 1989 | Machined features only, if any | Purchase | unknown |
| ISO 7573 Parts lists | 2008 | Parts list | Purchase | unknown |
| ISO 6433 Part references | 2012 | Item balloons | Purchase | unknown |
| ISO 16016 Protection notices for restricting the use of documents and products | 2016 | Rights notice | Purchase | unknown |
| ISO 16792 Technical product documentation, digital product definition data practices | 2021 | 3D model as master; drawings derived from it (US equivalent ASME Y14.41) | Purchase | unknown |
| ISO 29845 Technical product documentation, document types | 2011 | General arrangement, assembly, part drawings, parts lists | Purchase | unknown |
| IEC 61355-1 Classification and designation of documents for plants, systems and equipment | 2008 (Ed. 2) | Document kinds in the drawing register | Purchase | unknown |

EN ISO 5817 (weld quality level, level C assumed) is in section 3.

## 5. Not verified

- The editions in section 4: taken from general knowledge on 29 Nov 2026, because iso.org refused direct requests and no publisher page was read. Check before any formal statement, in particular EN ISO 13920 (2023) and the ISO 128 parts.

- OMG formal document numbers and the exact finalization dates.
- ISO publication dates of AP242 Ed. 1 and Ed. 2, and the schema identifier of Ed. 4.
- The date of IEC 81346-2 Ed. 3, and whether IEC 81346-14 is published.
- The relation between RDS-PP and KKS and the access terms of the VGB guidelines.
- CEN's own catalogue (EN years are from EVS).
