"""Hopper verification for ``iaiep-build`` (ADR-0007 step 3; v4 §11.1), registered for the pattern
``esp.hopper-trough``: the key values, calculated independently (``key_values``), against the values the rules derived
and against what was measured on the model; the measured wall slopes and valley angle for the rule constraints; and,
with ``--reference``, the comparison with an issued reference design (``reference``).

Everything else is checked by the general checks of ``iaiep.cad.checks`` (model against plan, BOM, DXF, PDF,
native model, rule constraints).
"""

import math
from dataclasses import asdict
from pathlib import Path
from typing import Any

from iaiep.cad.verification import DomainVerification
from iaiep.checks import CheckResult, CheckStatus
from iaiep.ekm.model import EkmRecord
from iaiep_esp.hopper.key_values import KeyValues, key_values
from iaiep_esp.hopper.reference import Difference, Reference, compare

LENGTH_TOL_MM = 0.01
ANGLE_TOL_DEG = 0.001
CAPACITY_RELATIVE_TOL = 1e-9


def verify(ekm: EkmRecord, result: dict[str, Any], reference: Path | None) -> DomainVerification:
    values = ekm.values()
    key = key_values(values)
    ok = bool(result.get("ok"))
    measured = measured_values(result["measurements"]) if ok else {}
    ref = Reference.load(reference) if reference else None
    differences = (
        compare(ref, result, float(values["material_density_kg_m3"]), float(values["plate_thickness_mm"]))  # type: ignore[arg-type]
        if ref and ok
        else []
    )
    return DomainVerification(
        measured=measured,
        checks=key_value_checks(key, ekm, measured or None),
        report={
            "key_values": {k: round(v, 6) for k, v in asdict(key).items()},
            "reference": ref.name if ref else None,
            "differences": [d.model_dump() for d in differences],
        },
        markdown=_markdown(key, result, ref, differences),
    )


def _markdown(
    key: KeyValues, result: dict[str, Any], reference: Reference | None, differences: list[Difference]
) -> list[str]:
    masses: dict[str, float] = {}
    for item in result.get("bom", []):
        names = {"plate": "plates", "fitting": "other plates", "bought_in": "bought-in items"}
        kind = names.get(item["kind"], "members")
        masses[kind] = masses.get(kind, 0.0) + item["total_mass_kg"]
    lines = [
        "## Key values (independent formulas)",
        "",
        f"- Inside top opening: {key.inner_top_length_mm:.1f} x {key.inner_top_width_mm:.1f} mm",
        f"- Wall slopes: side {key.side_wall_slope_deg:.2f}°, end {key.end_wall_slope_deg:.2f}°; "
        f"valley angle {key.valley_angle_deg:.2f}°",
        f"- Capacity: {key.capacity_m3:.2f} m³",
        "- Mass (BOM): " + ", ".join(f"{k} {v:.0f} kg" for k, v in masses.items()),
        "",
    ]
    if reference:
        lines += [
            f"## Comparison with reference: {reference.name} ({reference.drawing})",
            "",
            "Informational; the engineering owner decides whether differences matter.",
            "",
            "| Item | Reference | Generated | Difference |",
            "|:---|:---|:---|:---|",
            *[f"| {d.item} | {d.reference} | {d.generated} | {d.difference} |" for d in differences],
            "",
        ]
    return lines


def measured_values(m: dict[str, Any]) -> dict[str, float]:
    """Wall slopes and valley angle measured on the model's plates. The sloped end wall is the end plate with the
    smallest slope (end plates may also be vertical); the valley line is the intersection of a side plate and the
    sloped end plate, so its direction is the cross product of their measured normals."""
    panels = m["panels"]
    side = min((p for n, p in panels.items() if n.startswith("Side")), key=lambda p: p["slope_to_horizontal_deg"])
    end = min((p for n, p in panels.items() if n.startswith("End")), key=lambda p: p["slope_to_horizontal_deg"])
    a, b = side["normal"], end["normal"]
    line = (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
    valley = math.degrees(math.asin(min(1.0, abs(line[2]) / math.sqrt(sum(c * c for c in line)))))
    return {
        "side_wall_slope_deg": side["slope_to_horizontal_deg"],
        "end_wall_slope_deg": end["slope_to_horizontal_deg"],
        "valley_angle_deg": valley,
    }


def key_value_checks(key: KeyValues, ekm: EkmRecord, measured: dict[str, float] | None) -> list[CheckResult]:
    derived = ekm.values()
    checks = []
    for name, tol, unit in (
        ("inner_top_length_mm", LENGTH_TOL_MM, "mm"),
        ("inner_top_width_mm", LENGTH_TOL_MM, "mm"),
        ("side_wall_slope_deg", ANGLE_TOL_DEG, "°"),
        ("end_wall_slope_deg", ANGLE_TOL_DEG, "°"),
        ("valley_angle_deg", ANGLE_TOL_DEG, "°"),
        ("capacity_m3", CAPACITY_RELATIVE_TOL * key.capacity_m3, " m³"),
    ):
        expected = getattr(key, name)
        value = derived[name]
        assert isinstance(value, int | float)
        compared = [("rules", float(value))]
        if measured is not None and name in measured:
            compared.append(("model", measured[name]))
        ok = all(abs(v - expected) <= tol for _, v in compared)
        detail = f"independent {expected:.4f}{unit}; " + ", ".join(f"{s} {v:.4f}{unit}" for s, v in compared)
        status = CheckStatus.PASS if ok else CheckStatus.FAIL
        checks.append(CheckResult(id=f"key.{name}", status=status, detail=detail, source="independent formula"))
    return checks
