# Changelog: esp.hopper-design

## 0.5.0 – 2026-11-30 (draft)

- Breaking (0.x: minor bump): the hopper input set (`esp.hopper-input-set`) is removed; the input is the hopper's EKM record composed from the design pattern `esp.hopper-trough` (input schema 0.3.0: `ekm_record` replaces `input_set`). Tool `esp.hopper.validate_input_set` renamed `esp.hopper.validate_ekm_record`; the tools now map to the general build (`iaiep-build`, `iaiep.cad.cli.plan_for`) and the hopper checks plug-in (`iaiep_esp.hopper.checks.verify`). Worker template `weldment` >=0.5.0 (fabrication sub-assemblies, ADR-0015).

## 0.4.1 – 2026-11-28 (draft)

- Text only: removed the remaining v3 phase wording and the v3 skill catalogue names; verification refers to v4 §11.1.

## 0.4.0 – 2026-11-28 (draft)

- Breaking (0.x: minor bump): adopted the v4.0 system description (ADR-0008). The design model is now an EKM record: tool `esp.hopper.build_design_model` renamed `esp.hopper.build_ekm_record`, output `candidate.design_model` renamed `candidate.ekm_record` (output schema 0.2.0). Input set schema version 2 (UUID and designations; input schema 0.2.0). Plan parts carry persistent UUIDs and reference designations; worker template `weldment` >=0.4.0.
- References point to the v4.0 system description and its appendices.

## 0.3.1 – 2026-11-28 (draft)

- Limitations: accessories are now library items placed from the input set (ADR-0007 step 4). Procedure unchanged.

## 0.3.0 – 2026-11-28 (draft)

- Breaking (0.x: minor bump): the procedure uses the design model, the rule packages and the general capabilities (ADR-0007 steps 1–3). Tools `esp.hopper.resolve_rules` and `esp.hopper.calculate` replaced by `esp.hopper.build_design_model` and `esp.hopper.key_values`; output `candidate` refers to the design model and key values instead of the resolved input set and the calculation; worker template `weldment` >=0.3.0.
- Criteria are the constraints of the rule packages, re-evaluated on values measured on the model.
- No evaluation results yet.

## 0.2.0 – 2026-11-27 (draft)

- The CAD operation plan is now a plan of general weldment operations (`iaiep.cad.plan` v1, generator `esp.hopper` 0.7.0), executed by the worker template `weldment` 0.1.0 (ADR-0005 steps 1–3). Service dependency changed accordingly.
- Procedure unchanged.

## 0.1.0 – 2026-11-23 (draft)

- First draft: records the procedure of the Phase 1 hopper pipeline (`iaiep-hopper`, template `esp.hopper` 0.6.0) with input and output schemas.
- No evaluation results yet.
