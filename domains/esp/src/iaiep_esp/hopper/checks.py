"""Hopper-specific checks (ADR-0007 step 3): the key values, calculated independently (``key_values``), against
the values the rules derived and against what was measured on the model.

Everything else is checked by the general checks of ``iaiep.cad.checks`` (model against plan, BOM, DXF, PDF,
native model, rule constraints).
"""

import math
from typing import Any

from iaiep.checks import CheckResult, CheckStatus
from iaiep.ekm.model import EkmRecord
from iaiep_esp.hopper.key_values import KeyValues

LENGTH_TOL_MM = 0.01
ANGLE_TOL_DEG = 0.001
CAPACITY_RELATIVE_TOL = 1e-9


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
