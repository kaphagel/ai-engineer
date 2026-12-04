"""Hopper EKM record from the requirement-analysis result (Appendix B.2 F-3 → hopper; doc/tsd-hopper-mapping.md).

    iaiep-hopper-size EXTRACTION_DIR --sizing SIZING.toml --out DIR

Joins three things into one hopper EKM record (``ekm_record.json``, naming the pattern esp.hopper-trough, for
``iaiep-build``) and a provenance report (``sizing.md``):

- the requirement-analysis output (``result.json``, ``record.json`` from ``iaiep-tsd-extract``): only values
  whose status is ``found`` are used;
- a sizing file: the ESP sizing results that customer documents do not give (top size, conveyor slot), a person's
  decisions for critical fields the extraction could not settle, and optionally the sizing rules; without them the
  rules come from the design basis (ADR-0019: ``hopper_dust_share`` and the other values of ``RULE_VALUES``);
- the base record named in the sizing file: material, sections, stiffening, supports and title block.

The sizing rules are the engineering owner's to state (E-02, questions Q1-Q5 in the mapping document). Until then
they are marked not approved, and every value they produce says so in its source. Nothing is filled in
silently: a critical field that is neither found nor decided stops the run. Exit code: 0 done, 2 refused.
"""

import argparse
import copy
import json
import math
import sys
import tomllib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from iaiep.designation import Designations
from iaiep.ekm import design_basis
from iaiep.ekm.content import Content
from iaiep.ekm.model import EkmRecord, derive
from iaiep_esp.content import esp_content

SIZING_SCHEMA_VERSION = 3
RECORD_FILE = "ekm_record.json"
CLASSIFICATIONS = ("public", "internal", "confidential", "restricted")

# Extraction fields the sizing needs (all critical in the draft target).
PLATE = "casing.hopper_plate_thickness_mm"
DENSITY = "mechanical.dust_density_hopper_t_m3"
DUST = "process.collected_dust_t_h"
CHAMBERS = "project.chambers"
STICKY = "mechanical.sticky_dust"
REQUIRED = (PLATE, DENSITY, DUST, CHAMBERS, STICKY)

# Found in the documents but not modelled by the hopper template yet (hopper step 6).
ACCESSORIES = {  # field -> (what, is it a library item that can be placed)
    "casing.hopper_heating.included": ("hopper heating", False),
    "casing.inspection_door.included": ("inspection doors", True),
    "hopper_accessories.level_indicator.included": ("level indicators", True),
}


class SizingError(Exception):
    """The record cannot be made without a person's decision; nothing is written."""


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Sourced(_Model):
    value: float = Field(gt=0)
    source: str = Field(min_length=1)


class Decision(_Model):
    """A person's decision for a critical field the extraction left ambiguous, conflicting or missing."""

    value: float | bool
    by: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class EspSizing(_Model):
    """Results of the ESP sizing (in a real project from the ESP code in the TSD and the ESP GA)."""

    top_length_outside_mm: Sourced
    top_width_outside_mm: Sourced
    slot_width_inside_mm: Sourced


class SizingRules(_Model):
    approved: bool
    source: str = Field(min_length=1)
    dust_share: float = Field(gt=0, le=1)  # share of the chamber's collected dust in this hopper
    storage_time_h: float = Field(gt=0)
    end_wall_offset_mm: float = Field(gt=0)  # slot length = top length - 2 x offset
    end_wall_vertical_height_mm: float = Field(ge=0)
    min_valley_angle_deg: float = Field(gt=0, lt=90)
    min_valley_angle_sticky_deg: float = Field(gt=0, lt=90)
    max_tier_height_mm: float = Field(gt=0)
    min_height_mm: float = Field(gt=0)
    max_height_mm: float = Field(gt=0)
    height_step_mm: float = Field(gt=0)

    @model_validator(mode="after")
    def _range(self) -> Self:
        if self.min_height_mm > self.max_height_mm:
            raise ValueError("min_height_mm is above max_height_mm")
        if self.end_wall_vertical_height_mm >= self.min_height_mm:
            raise ValueError("the end wall vertical height must be below min_height_mm")
        return self


class HopperSizing(_Model):
    schema_version: int
    uuid: UUID  # the hopper this sizing is for; the base record's identity is not reused (ADR-0008)
    designations: Designations = {}
    data_classification: str = Field(pattern="^(public|internal|confidential|restricted)$")
    base_record: str = Field(min_length=1)  # EKM record, path relative to the sizing file
    esp: EspSizing
    decisions: dict[str, Decision] = {}
    rules: SizingRules | None = None  # None: from the design basis

    @model_validator(mode="after")
    def _version(self) -> Self:
        if self.schema_version != SIZING_SCHEMA_VERSION:
            raise ValueError(f"unsupported sizing schema_version {self.schema_version}")
        return self

    @classmethod
    def load(cls, path: Path) -> "HopperSizing":
        with path.open("rb") as fh:
            return cls.model_validate(tomllib.load(fh))


# Sizing rule field -> design-basis value (ADR-0019).
RULE_VALUES = {
    "dust_share": "hopper_dust_share",
    "storage_time_h": "hopper_storage_time_h",
    "end_wall_offset_mm": "hopper_end_wall_offset_mm",
    "end_wall_vertical_height_mm": "end_wall_vertical_height_mm",
    "min_valley_angle_deg": "min_valley_angle_deg",
    "min_valley_angle_sticky_deg": "min_valley_angle_sticky_deg",
    "max_tier_height_mm": "hopper_max_tier_height_mm",
    "min_height_mm": "hopper_min_height_mm",
    "max_height_mm": "hopper_max_height_mm",
    "height_step_mm": "hopper_height_step_mm",
}


def sizing_rules(sizing: HopperSizing, content: Content) -> SizingRules:
    """The sizing file's rules, or else the design basis' values; approved only if every value is specified."""
    if sizing.rules is not None:
        return sizing.rules
    resolved = design_basis.resolve(design_basis.in_effect(content.bases))
    missing = [v for v in RULE_VALUES.values() if v not in resolved]
    if missing:
        raise SizingError(f"the design basis has no {', '.join(missing)}")
    chosen = {field: resolved[name] for field, name in RULE_VALUES.items()}
    files = sorted({basis.ref for _, basis in chosen.values()})
    return SizingRules(
        approved=all(value.status == "specified" for value, _ in chosen.values()),
        source=f"design basis {', '.join(files)}",
        **{field: value.value for field, (value, _) in chosen.items()},
    )


@dataclass
class Provenance:
    item: str
    value: str
    source: str


@dataclass
class SizingOutcome:
    record: dict[str, Any]  # the EKM record as written (it names the pattern)
    ekm: EkmRecord  # composed, with the values the rules derive
    provenance: list[Provenance] = field(default_factory=list)
    criteria: list[str] = field(default_factory=list)
    open_issues: list[str] = field(default_factory=list)


def _cite(item: dict[str, Any]) -> str:
    s = item["sources"][0]
    return f'{s["artifact_id"]} rev {s.get("revision", "?")} p. {s["page"]}: "{s["quote"]}"'


def _inputs(result: dict[str, Any], sizing: HopperSizing) -> tuple[dict[str, float | bool], dict[str, str]]:
    """The values of the required fields, and their sources. Refuses on any field without a value."""
    items = {item["field"]: item for item in result["items"]}
    values: dict[str, float | bool] = {}
    sources: dict[str, str] = {}
    problems = []
    for name in REQUIRED:
        item = items.get(name)
        decision = sizing.decisions.get(name)
        status = item["status"] if item else "not in the result"
        if item is not None and status == "found":
            if decision is not None:
                problems.append(f"{name}: found in the documents, so a decision must not override it")
                continue
            value = item["value"]
            values[name] = value == "yes" if isinstance(value, str) else float(value)
            sources[name] = f"extraction: {name} found, {_cite(item)}"
        elif decision is not None:
            values[name] = decision.value
            sources[name] = f"decision by {decision.by} ({name} was {status} in the extraction): {decision.reason}"
        else:
            problems.append(f"{name} is {status} in the extraction and has no decision in the sizing file")
    unknown = set(sizing.decisions) - set(REQUIRED)
    problems += [f"decision for {name}: the sizing does not use this field" for name in sorted(unknown)]
    if problems:
        raise SizingError("; ".join(problems))
    if values[STICKY] not in (True, False):
        raise SizingError(f"{STICKY} must be yes/no (true/false)")
    for name in (PLATE, DENSITY, DUST, CHAMBERS):
        if isinstance(values[name], bool) or values[name] <= 0:
            raise SizingError(f"{name} must be a positive number")
    return values, sources


def _tiers(height: float, max_tier: float) -> list[float]:
    """Equal upper tiers rounded down to 50 mm; the bottom tier takes the rest."""
    n = math.ceil(height / max_tier - 1e-9)
    upper = math.floor(height / n / 50) * 50
    return [height - upper * (n - 1)] + [upper] * (n - 1)


def _param(value: Any, source: str, unit: str = "mm") -> dict[str, Any]:
    return {"value": value, "unit": unit, "status": "specified", "source": source}


def size_hopper(
    result: dict[str, Any], record: dict[str, Any], sizing: HopperSizing, base: dict[str, Any], content: Content
) -> SizingOutcome:
    values, sources = _inputs(result, sizing)
    esp, rules = sizing.esp, sizing_rules(sizing, content)
    rule = f"rule ({'approved' if rules.approved else 'NOT APPROVED'}, {rules.source})"
    sticky = bool(values[STICKY])

    min_valley = rules.min_valley_angle_sticky_deg if sticky else rules.min_valley_angle_deg
    per_hopper_t_h = float(values[DUST]) / float(values[CHAMBERS]) * rules.dust_share
    required_m3 = per_hopper_t_h * rules.storage_time_h / float(values[DENSITY])
    top_length = esp.top_length_outside_mm.value
    slot_length = top_length - 2 * rules.end_wall_offset_mm

    classifications = [s["classification"] for s in record["input"]["source_artifacts"]]
    classifications += [sizing.data_classification, base["data_classification"]]
    classification = max(classifications, key=CLASSIFICATIONS.index)

    data = copy.deepcopy(base)
    data["data_classification"] = classification
    data["uuid"] = str(sizing.uuid)
    data["designations"] = {str(aspect): code for aspect, code in sizing.designations.items()}
    # The base record's accessory positions fit only its own panels; for the sized geometry they are chosen anew.
    data["components"] = []
    project = result["project_id"]
    data["drawing"] = data.get("drawing", {}) | {
        "supplementary_title_1": f"Inlet-field hopper, project {project}",
        "drawing_number": f"{project}-HOP-0001",
        "date_of_issue": datetime.now(UTC).date().isoformat(),
    }

    def parameters(height: float) -> dict[str, Any]:
        tiers = _tiers(height, rules.max_tier_height_mm)
        base_parameters: dict[str, Any] = data["parameters"]
        return base_parameters | {
            "top_length_outside_mm": _param(esp.top_length_outside_mm.value, esp.top_length_outside_mm.source),
            "top_width_outside_mm": _param(esp.top_width_outside_mm.value, esp.top_width_outside_mm.source),
            "slot_width_inside_mm": _param(esp.slot_width_inside_mm.value, esp.slot_width_inside_mm.source),
            "slot_length_inside_mm": _param(slot_length, f"{rule}: top length - 2 x {rules.end_wall_offset_mm:g} mm"),
            "plate_thickness_mm": _param(values[PLATE], sources[PLATE]),
            "end_wall_vertical_height_mm": _param(rules.end_wall_vertical_height_mm, rule),
            "height_mm": _param(
                height,
                f"{rule}: lowest height in {rules.height_step_mm:g} mm steps from {rules.min_height_mm:g} mm with "
                f"valley angle >= {min_valley:g}° and capacity >= {required_m3:.2f} m³",
            ),
            "tier_heights_mm": _param(
                tiers, f"{rule}: tiers of at most {rules.max_tier_height_mm:g} mm, equal upper tiers"
            ),
            "min_valley_angle_deg": {
                "value": min_valley,
                "unit": "deg",
                "status": "specified" if rules.approved else "assumed",
                "source": f"{rule}: minimum valley angle for {'sticky' if sticky else 'non-sticky'} dust",
            },
        }

    height = rules.min_height_mm
    tried = []
    while height <= rules.max_height_mm + 1e-9:
        candidate = data | {"parameters": parameters(height)}
        try:
            ekm, _ = derive(content.compose(candidate), content.packages)
        except (ValueError, ValidationError) as e:
            tried.append(f"{height:g} mm: {str(e).splitlines()[0][:160]}")
        else:
            derived = ekm.values()
            valley, capacity = float(derived["valley_angle_deg"]), float(derived["capacity_m3"])  # type: ignore[arg-type]
            if valley >= min_valley and capacity >= required_m3:
                break
            tried.append(f"{height:g} mm: valley {valley:.1f}°, capacity {capacity:.1f} m³")
        height += rules.height_step_mm
    else:
        raise SizingError(
            f"no height up to {rules.max_height_mm:g} mm meets valley angle >= {min_valley:g}° and capacity >= "
            f"{required_m3:.2f} m³ (last: {tried[-1] if tried else 'none'})"
        )

    p = candidate["parameters"]

    def given(name: str, unit: str = " mm") -> Provenance:
        value = p[name]["value"]
        shown = " + ".join(f"{x:g}" for x in value) if isinstance(value, list) else f"{value:g}"
        return Provenance(ITEMS[name], f"{shown}{unit}", p[name]["source"])

    outcome = SizingOutcome(record=candidate, ekm=ekm)
    outcome.provenance = [
        given("plate_thickness_mm"),
        Provenance("sticky dust", "yes" if sticky else "no", sources[STICKY]),
        Provenance("collected dust (ESP)", f"{values[DUST]:g} t/h", sources[DUST]),
        Provenance("chambers", f"{values[CHAMBERS]:g}", sources[CHAMBERS]),
        Provenance("dust bulk density (hopper)", f"{values[DENSITY]:g} t/m³", sources[DENSITY]),
        Provenance(
            "dust to this hopper",
            f"{per_hopper_t_h:.3g} t/h",
            f"{rule}: {rules.dust_share:g} of the chamber's dust (inlet field)",
        ),
        Provenance(
            "required storage volume",
            f"{required_m3:.2f} m³",
            f"{rule}: {rules.storage_time_h:g} h of dust at the hopper bulk density",
        ),
        given("min_valley_angle_deg", "°"),
        given("top_length_outside_mm"),
        given("top_width_outside_mm"),
        given("slot_width_inside_mm"),
        given("slot_length_inside_mm"),
        given("height_mm"),
        given("tier_heights_mm"),
        given("end_wall_vertical_height_mm"),
        Provenance(
            "material, sections, stiffening, supports",
            str(ekm.parameters["material"].value),
            f"base record {sizing.base_record} and the design basis: {ekm.parameters['material'].source}",
        ),
    ]
    approval = "approved" if rules.approved else "not approved"
    outcome.criteria = [
        f"valley angle {valley:.2f}° >= {min_valley:g}° ({approval})",
        f"capacity {capacity:.2f} m³ >= {required_m3:.2f} m³ required ({approval})",
    ]
    if tried:
        outcome.criteria.append("lower heights rejected: " + "; ".join(tried))

    items = {item["field"]: item for item in result["items"]}
    issues = outcome.open_issues
    if not rules.approved:
        issues.append(
            "The sizing rules are not approved (E-02): dust share, storage time, end wall offset and vertical part, "
            "valley angles, tier height (doc/tsd-hopper-mapping.md Q1-Q5)."
        )
    issues += [f"Decision used for {name}: confirm it is recorded in the design basis." for name in sizing.decisions]
    issues.append(
        "The steel grade is not an extraction target: the base record's material is used. Check the customer "
        "documents for a required grade."
    )
    issues.append(
        "No strength check: the plate thickness comes from the documents and the stiffening from the base record; "
        "design pressure and temperature are not used."
    )
    for name, (what, placeable) in ACCESSORIES.items():
        item = items.get(name)
        if item and item["status"] == "found" and item["value"] == "yes":
            if placeable:
                issues.append(
                    f"The documents require {what} ({_cite(item)}); their positions are not chosen for this geometry: "
                    "add them to the record (`components`)."
                )
            else:
                issues.append(f"The documents require {what} ({_cite(item)}); not modelled yet.")
    issues += [f"From the extraction: {i['description']}" for i in result.get("open_issues", [])]
    return outcome


ITEMS = {
    "plate_thickness_mm": "plate thickness",
    "min_valley_angle_deg": "minimum valley angle",
    "top_length_outside_mm": "top length (outside)",
    "top_width_outside_mm": "top width (outside)",
    "slot_width_inside_mm": "slot width (inside)",
    "slot_length_inside_mm": "slot length (inside)",
    "height_mm": "height",
    "tier_heights_mm": "tiers",
    "end_wall_vertical_height_mm": "end wall vertical part",
}


def report(outcome: SizingOutcome, extraction: Path, sizing_path: Path) -> str:
    record = outcome.record
    lines = [
        f"# Hopper sizing: {record['drawing']['drawing_number']}",
        "",
        "- Status: **DRAFT - NOT FOR FABRICATION**; exploratory, the record is not validated by the engineering owner",
        f"- Data classification: {record['data_classification']}",
        f"- Extraction: `{extraction}`; sizing: `{sizing_path}`",
        "",
        "## Where each value comes from",
        "",
        "| Item | Value | Source |",
        "|:---|:---|:---|",
        *[f"| {p.item} | {p.value} | {p.source.replace('|', '/')} |" for p in outcome.provenance],
        "",
        "## Sizing criteria",
        "",
        *[f"- {c}" for c in outcome.criteria],
        "",
        "## Open issues",
        "",
        *[f"- {i}" for i in outcome.open_issues],
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="iaiep-hopper-size", description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "extraction", type=Path, help="output directory of iaiep-tsd-extract (result.json, record.json)"
    )
    parser.add_argument("--sizing", type=Path, required=True, help="sizing file (TOML)")
    parser.add_argument("--out", type=Path, required=True, help=f"output directory: {RECORD_FILE} and sizing.md")
    args = parser.parse_args(argv)
    try:
        result = json.loads((args.extraction / "result.json").read_text(encoding="utf-8"))
        record = json.loads((args.extraction / "record.json").read_text(encoding="utf-8"))
        sizing = HopperSizing.load(args.sizing)
        with (args.sizing.parent / sizing.base_record).open("rb") as fh:
            base = tomllib.load(fh)
        outcome = size_hopper(result, record, sizing, base, esp_content())
    except (OSError, KeyError, ValueError, ValidationError, SizingError) as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / RECORD_FILE).write_text(json.dumps(outcome.record, indent=2) + "\n", encoding="utf-8")
    (args.out / "sizing.md").write_text(report(outcome, args.extraction, args.sizing), encoding="utf-8")
    v = outcome.ekm.values()
    print(
        f"hopper {v['top_length_outside_mm']:g} x {v['top_width_outside_mm']:g} x {v['height_mm']:g} mm, "
        f"tiers {v['tier_heights_mm']}, plate {v['plate_thickness_mm']:g} mm"
    )
    for c in outcome.criteria[:2]:
        print(f"  {c}")
    print(f"{len(outcome.open_issues)} open issues. Record: {args.out / RECORD_FILE}; report: {args.out / 'sizing.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
