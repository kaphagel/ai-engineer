# ADR-0009: AP242 toolchain (spike P0-3)

- **Status:** Accepted (receiving-system check open)
- **Date:** 2026-11-29
- **Related:** v4 §6.3, §9.1, §10.1, AD-06, AD-08, Appendix B.2 (F-2), Appendix C.3 (D-04); ADR-0001, ADR-0008, ADR-0011
- **Evidence:** `spikes/ap242/` (synthetic hopper, 192 parts in 11 owners)

## Context

v4 makes ISO 10303-242 (AP242) the neutral product-definition and exchange format (§6.3) and requires every engineering object to keep its persistent identity (§10.1). Phase 0 must find out what the FreeCAD worker (FreeCAD 1.1.4, Open CASCADE 7.8.1) actually writes, what is lost, and whether the part UUID and reference designation (ADR-0008) can travel with the part. The product owner has no CATIA access for now, so the receiving-system test (F-2) is not part of this spike.

## Findings

Checked with an independent Part 21 parser (`inspect_step.py`, no Open CASCADE) and read back with the OCCT reader in the worker image.

1. **Schema.** The worker writes `FILE_SCHEMA(('AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF. {1 0 10303 442 1 1 4}'))` with application protocol year 2013: which is **AP242 edition 1 (2014)**; the current edition is 4 (2025) (standards register, ADR-0011). OCCT 7.8.1 accepts only `AP242DIS` for AP242 (`AP242`, `AP242IS` are rejected), so a newer AP242 edition cannot be written with this toolchain.
2. **Structure today.** One root product `Weldment` with 192 part products directly under it (192 `NEXT_ASSEMBLY_USAGE_OCCURRENCE`); product ID and name are both the part name. No sub-assemblies; the root is not named after the object.
3. **Lost today.** Persistent UUIDs and reference designations (0 of 192 UUIDs in the file), materials, masses, colours, layers, validation properties and PMI (no entities of any of these). Identical parts are separate products (no instancing). The FCStd file keeps the UUIDs (`IaiepUuid`); the STEP file does not.
4. **Nested structure works with FreeCAD alone.** Putting the parts into one `App::Part` per owner (element or placed component) under one `App::Part` for the record and exporting with `Import.export` gives record → owner → part: 204 products, 203 assembly occurrences, all 192 parts read back at the right depth, volumes identical (largest relative difference 3·10⁻¹⁵). An owner's product must not have the same name as one of its parts (a door component's single part is also called `door_end`; FreeCAD renames one of them on import). Naming owner products by their full product designation (for example `-HP1-SH1`) avoids this.
5. **Identity travels as user-defined attributes.** A pure-Python post-processor (`add_attributes.py`) adds to every product definition a `PROPERTY_DEFINITION('user defined attributes', …)` with a representation of `DESCRIPTIVE_REPRESENTATION_ITEM`s `iaiep_uuid` and `iaiep_reference_designation`, following the core of the CAx-IF recommended practice for user-defined attributes (release 1.8, 2021). The practice also asks for a `general_property` per attribute, linked to the `property_definition` by a `general_property_association`, and allows one `property_definition` per attribute; the spike wrote one property definition holding both items and no `general_property`. The Phase 4 implementation follows the practice in full. All 204 products (record, owners, parts) carry them, all 192 part UUIDs are in the file, the output is byte-identical on re-runs, and the OCCT reader loads the file without errors with unchanged structure and volumes. OCCT 7.8 does not read such attributes (it ignores them); whether a receiving system shows them is untested.
6. **Pythonocc in the worker image is unusable for XDE.** The AppImage bundles `OCC` (OCCT 7.8.1), but creating a `TDocStd_Document` aborts with `Standard_NullObject`. Writer options such as validation properties (`STEPCAFControl_Writer.SetPropsMode`) are therefore not reachable; FreeCAD does not expose them either. OCCT 7.8.1 has no metadata export (`SetMetaMode` does not exist).

## Decision

1. Keep the FreeCAD 1.1.4 / OCCT 7.8.1 writer with schema `AP242DIS` for AP242 output (Appendix C.3). Revisit when a FreeCAD release with a newer OCCT is pinned (newer AP242 schema identifiers, native metadata export).
2. The AP242 file carries the product structure **record → owner → part**. Owner products are named by their full product designation (or their ID when they have none); parts keep their part names as product ID and name.
3. Identity travels as **user-defined attributes** (CAx-IF recommended practice 1.8, in full) `iaiep_uuid` and `iaiep_reference_designation` on every product definition, added by a deterministic pure-Python post-processor after the FreeCAD export. The persistent UUID is never put into the product ID or name (those are read by people).
4. Implementation is Phase 4 work (the CAD code is frozen, ADR-0008): the plan must then carry each part's owner (ID, UUID, designation) and the record's identity, the worker builds the `App::Part` structure and runs the post-processor, and a check confirms every part UUID is in the AP242 file.
5. Not pursued now, recorded for Phase 4: instancing of identical parts (needs parts in local coordinates), materials and masses (possible through the same attribute mechanism or AP242 material properties), validation properties, colours and layers, and semantic PMI (needs a writer with XDE access; drawings remain the carrier of dimensions, D-04).

## Consequences

- AP242 output today is geometry plus part names only; it is not yet the identity-preserving exchange v4 §6.3 and §10.1 ask for. The route to it is proven and costs no new dependency.
- **Open:** a receiving-system test. F-2 (CATIA import) is still needed before the go/no-go checkpoint (Appendix B.4); it must also show whether CATIA presents the user-defined attributes and the structure as intended. Until then the attribute structure is an assumption based on the recommended practice, not a verified interoperability result.
- The spike's identity map, structure export and post-processor are throw-away; Phase 4 re-implements them in the worker and the plan.
- Phase 4 also evaluates the CAx-IF recommended practice for persistent IDs (1.8, 2026), which may be a better-recognised carrier for the UUID than a user-defined attribute.
