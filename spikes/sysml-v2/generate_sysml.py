"""Spike P0-1: generate SysML v2 textual notation from a requirement-analysis result (platform side).

    uv run python spikes/sysml-v2/generate_sysml.py RESULT.json SIZING.toml OUT.sysml

Each extracted field becomes a requirement with its source (artifact, page, quote) and status as metadata; found
values become attribute values with SysML units; ambiguous, conflicting and missing fields become open requirements
without a value. Hopper requirements are satisfied by the hopper part, which carries its IAIEP UUID and reference
designation as metadata. Throw-away code (ADR-0008, P0-1).
"""

import json
import re
import sys
import tomllib
import uuid
from pathlib import Path
from typing import Any

UNITS = {  # unit as written -> (SysML unit expression, ISQ value type)
    "°C": ("'°C_abs'", "ThermodynamicTemperatureValue"),
    "m": ("m", "LengthValue"),
    "mm": ("mm", "LengthValue"),
    "kN/m2": ("kN/m^2", "PressureValue"),
    "t/h": ("tonne/h", "MassFlowRateValue"),
    "t/m3": ("tonne/m^3", "MassDensityValue"),
    "kPa": ("kPa", "PressureValue"),
}
HOPPER_FIELDS = ("casing.hopper_", "hopper_accessories.")


def name(field: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", field).strip("_")


def text(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def value(item: dict[str, Any]) -> str | None:
    v, unit = item.get("value"), item.get("unit") or ""
    if item["status"] != "found" or v is None:
        return None
    if isinstance(v, str):
        return "true" if v.lower() in ("yes", "true") else "false" if v.lower() in ("no", "false") else f'"{text(v)}"'
    if unit:
        return f"{v} [{UNITS[unit][0]}]"
    return str(v)


def requirement(item: dict[str, Any]) -> str:
    src = (item.get("sources") or [{}])[0]
    hopper = item["field"].startswith(HOPPER_FIELDS)
    subject = "subject hopper : Hopper;" if hopper else "subject esp : ElectrostaticPrecipitator;"
    unit = item.get("unit") or ""
    v = value(item)
    typ = f" : {UNITS[unit][1]}" if unit in UNITS and v is not None else ""
    attr = f"attribute requiredValue{typ} = {v};" if v is not None else "attribute requiredValue; // open: no value"
    note = item.get("note", "")
    lines = [
        f"    requirement {name(item['field'])} {{",
        f"        @IaiepSource {{ field = \"{item['field']}\"; status = \"{item['status']}\"; "
        f"criticality = \"{item['criticality']}\"; artifact = \"{src.get('artifact_id', '')}\"; "
        f"page = {src.get('page') or 0}; quote = \"{text(src.get('quote', ''))}\"; }}",
        f"        doc /* {(src.get('quote') or note or 'not found in the sources').replace('*/', '* /')} */",
        f"        {subject}",
        f"        {attr}",
        "    }",
    ]
    return "\n".join(lines)


def main() -> None:
    result = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    with Path(sys.argv[2]).open("rb") as fh:
        sizing = tomllib.load(fh)
    project = result["project_id"]
    esp_uuid = uuid.uuid5(uuid.NAMESPACE_URL, f"iaiep:spike:{project}:esp")  # spike only: no ESP record yet
    hopper_uuid, hopper_desig = sizing["uuid"], sizing["designations"]["product"]
    chambers = next(i["value"] for i in result["items"] if i["field"] == "project.chambers")
    hopper_reqs = [name(i["field"]) for i in result["items"] if i["field"].startswith(HOPPER_FIELDS)]
    body = [
        f"package IAIEP_{re.sub(r'[^A-Za-z0-9]', '_', project)} {{",
        "    private import ScalarValues::*;",
        "    private import ISQ::*;",
        "    private import SI::*;",
        "    private import SIPrefixes::*;",
        "    private import MeasurementReferences::*;",
        "",
        "    // Units used by the documents that the SI library does not predefine.",
        "    attribute <kN> kilonewton : ForceUnit { :>> unitConversion : ConversionByPrefix "
        "{ :>> prefix = kilo; :>> referenceUnit = N; } }",
        "    attribute <kPa> kilopascal : PressureUnit { :>> unitConversion : ConversionByPrefix "
        "{ :>> prefix = kilo; :>> referenceUnit = Pa; } }",
        "",
        "    metadata def IaiepIdentity { attribute uuid : String; attribute designation : String; }",
        "    metadata def IaiepSource { attribute field : String; attribute status : String; "
        "attribute criticality : String; attribute artifact : String; attribute page : Integer; "
        "attribute quote : String; }",
        "",
        "    part def ElectrostaticPrecipitator {",
        "        attribute chambers : Natural;",
        "        part casing : Casing;",
        "        part hoppers : Hopper[1..*];",
        "    }",
        "    part def Casing;",
        "    part def Hopper {",
        "        attribute plateThickness : LengthValue;",
        "        attribute heated : Boolean;",
        "        attribute levelIndicator : Boolean;",
        "    }",
        "",
        "    part esp : ElectrostaticPrecipitator {",
        f'        @IaiepIdentity {{ uuid = "{esp_uuid}"; designation = ""; }}',
        f"        attribute :>> chambers = {chambers};",
        "        part hopper1 :> hoppers {",
        f'            @IaiepIdentity {{ uuid = "{hopper_uuid}"; designation = "{hopper_desig}"; }}',
        "        }",
        "    }",
        "",
        *[requirement(i) for i in result["items"]],
        "",
        *[f"    satisfy {r} by esp.hopper1;" for r in hopper_reqs],
        "}",
    ]
    Path(sys.argv[3]).write_text("\n".join(body) + "\n", encoding="utf-8")
    print(len(result["items"]), "requirements,", len(hopper_reqs), "satisfied by the hopper")


if __name__ == "__main__":
    main()
