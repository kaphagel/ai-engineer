"""Structural check of wall stiffeners on the built plan (ADR-0021): every profile with role ``stiffener`` on its panel
plate (``zone``), with the tributary width and span measured on the plan, checked by the calculation service
``iaiep.stiffener-bending`` against the record's design pressure or vacuum. No equipment knowledge.

The load is per project (``design_pressure_kpa``, ``design_vacuum_kpa`` in the record, or driven by its system); a
record without one is reported NOT CHECKED, never passed. The method's values (yield strength by material,
elastic modulus, partial factor, effective plate width) come from the design basis.
"""

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from iaiep.cad.plan import Plan, Plate, Profile
from iaiep.calc import OutsideValidity
from iaiep.calc.stiffener import SERVICE
from iaiep.checks import CheckResult, CheckStatus
from iaiep.ekm import design_basis
from iaiep.ekm.design_basis import DesignBasis
from iaiep.ekm.model import EkmRecord
from iaiep.rules.expressions import ExpressionError, evaluate

CHECK = "structure.stiffeners"
LOADS = ("design_pressure_kpa", "design_vacuum_kpa")
BASIS = (
    "steel_yield_strength_mpa",
    "steel_elastic_modulus_mpa",
    "steel_partial_factor",
    "stiffener_effective_width_factor",
)
SAME_LINE_MM = 5.0
Vec = tuple[float, float, float]


@dataclass(frozen=True)
class Stiffener:
    profile: Profile
    plate: Plate
    outline: list[tuple[float, float]]  # (u, h) with h >= 0 from the plate face the stiffener stands on
    tributary_mm: float


def stiffener_checks(
    ekm: EkmRecord, plan: Plan, bases: Mapping[str, DesignBasis]
) -> tuple[CheckResult, dict[str, Any]]:
    """The check and a report section (inputs and one row per stiffener)."""
    src = SERVICE.ref
    stiffeners = wall_stiffeners(plan)
    report: dict[str, Any] = {"service": SERVICE.ref, "method": SERVICE.method, "validity": SERVICE.validity}
    if not stiffeners:
        return CheckResult(id=CHECK, status=CheckStatus.NOT_APPLICABLE, detail="no wall stiffeners", source=src), report
    loads = {n: ekm.parameters[n] for n in LOADS if n in ekm.parameters and ekm.parameters[n].value is not None}
    if not loads:
        detail = (
            f"NOT CHECKED: {len(stiffeners)} stiffeners, but the record gives no design_pressure_kpa or "
            "design_vacuum_kpa (a project load, E-02)"
        )
        return CheckResult(id=CHECK, status=CheckStatus.INCONCLUSIVE, detail=detail, source=src), report
    name, load = max(loads.items(), key=lambda kv: abs(float(kv[1].value)))  # type: ignore[arg-type]
    pressure = abs(float(load.value))  # type: ignore[arg-type]
    resolved = design_basis.resolve(design_basis.in_effect(bases, ekm.project_basis))
    missing = [n for n in BASIS if n not in resolved]
    if missing:
        return _fail(f"cannot check: the design basis has no {', '.join(missing)}"), report
    values = {n: resolved[n][0].value for n in BASIS}
    report |= {
        "load": {"name": name, "pressure_kpa": pressure, "status": load.status.value, "source": load.source or ""},
        "design_basis": {
            n: {"value": resolved[n][0].value, "file": resolved[n][1].ref, "status": resolved[n][0].status.value}
            for n in BASIS
        },
    }

    rows, failed, outside = [], [], []
    for s in stiffeners:
        row: dict[str, Any] = {
            "panel": s.plate.name,
            "stiffener": s.profile.name,
            "section": s.profile.section.name,
            "span_mm": s.profile.length_mm,
            "tributary_width_mm": s.tributary_mm,
        }
        try:
            fy = evaluate(
                "lookup(t, m, h)",
                {"t": values["steel_yield_strength_mpa"], "m": s.profile.section.material, "h": _element_mm(s)},
            )
        except ExpressionError:
            return _fail(
                f"cannot check {s.profile.name}: no yield strength for {s.profile.section.material} in the design "
                "basis (steel_yield_strength_mpa)"
            ), report
        try:
            out = SERVICE(
                pressure_kpa=pressure,
                span_mm=s.profile.length_mm,
                tributary_width_mm=s.tributary_mm,
                section_outline_mm=s.outline,
                plate_thickness_mm=s.plate.thickness_mm,
                effective_width_mm=float(values["stiffener_effective_width_factor"]) * s.plate.thickness_mm,  # type: ignore[arg-type]
                yield_strength_mpa=float(fy),  # type: ignore[arg-type]
                partial_factor=float(values["steel_partial_factor"]),  # type: ignore[arg-type]
                elastic_modulus_mpa=float(values["steel_elastic_modulus_mpa"]),  # type: ignore[arg-type]
            )
        except OutsideValidity as exc:
            outside.append(f"{s.profile.name}: {exc}")
            rows.append(row | {"status": "not checked", "note": str(exc)})
            continue
        status = "fail" if out["utilisation"] > 1 else "ok"
        rows.append(row | {"yield_strength_mpa": fy, **out, "status": status})
        if status == "fail":
            failed.append(rows[-1])
    report["stiffeners"] = rows

    checked = [r for r in rows if "utilisation" in r]
    governing = max(checked, key=lambda r: r["utilisation"]) if checked else None
    summary = f"{len(checked)} of {len(rows)} stiffeners checked at {pressure:g} kPa ({name}, {load.status.value})" + (
        f"; governing {governing['stiffener']} on {governing['panel']}: {governing['stress_mpa']:.0f} MPa, "
        f"utilisation {governing['utilisation']:.2f} ({governing['section']}, span {governing['span_mm']:.0f} "
        f"mm, tributary {governing['tributary_width_mm']:.0f} mm)"
        if governing
        else ""
    )
    if outside:
        summary += f"; NOT CHECKED (outside the method's validity): {'; '.join(outside[:3])}"
    if failed:
        worst = sorted(failed, key=lambda r: -r["utilisation"])[:5]
        listed = ", ".join(f"{r['stiffener']} {r['utilisation']:.2f}" for r in worst)
        return _fail(f"utilisation above 1: {listed}; {summary}"), report
    detail = f"{summary}; method and factors NOT APPROVED (E-02, E-03)"
    # A stiffener outside the method's validity is unchecked, so the check as a whole cannot pass (ADR-0028).
    status = CheckStatus.INCONCLUSIVE if outside else CheckStatus.PASS
    return CheckResult(id=CHECK, status=status, detail=detail, source=src, criterion_approved=False), report


def wall_stiffeners(plan: Plan) -> list[Stiffener]:
    """Every stiffener standing on the plate its zone names, with its section in the plate's frame and its tributary
    width: half the clear distance to the neighbouring stiffener line or plate edge on each side."""
    plates = {p.name: p for p in plan.parts if isinstance(p, Plate)}
    by_plate: dict[str, list[Profile]] = {}
    for p in plan.parts:
        if isinstance(p, Profile) and p.role == "stiffener" and p.zone in plates:
            by_plate.setdefault(p.zone, []).append(p)
    found = []
    for zone, profiles in by_plate.items():
        plate = plates[zone]
        n = _unit(plate.extrude)
        e = _unit(_cross(n, _unit(profiles[0].direction)))
        base = plate.outline[0]
        extent = [_dot(_sub(v, base), e) for v in plate.outline]
        placed = []
        for p in profiles:
            corners = [_add(p.origin, _add(_scale(p.x_axis, x), _scale(p.y_axis, y))) for x, y in p.outline]
            u = [_dot(_sub(c, base), e) for c in corners]
            h = [_dot(_sub(c, base), n) for c in corners]
            if min(h) >= plate.thickness_mm - 1e-6:  # on the face the plate is extruded to
                h = [x - plate.thickness_mm for x in h]
            elif max(h) <= 1e-6:  # on the outline face
                h = [-x for x in h]
            else:
                continue  # passes through the plate: not a wall stiffener
            placed.append((p, sum(u) / len(u), list(zip(u, h, strict=True))))
        lines: list[float] = []
        for _, c, _ in sorted(placed, key=lambda x: x[1]):
            if not lines or c - lines[-1] > SAME_LINE_MM:
                lines.append(c)
        bounds = [min(extent), *lines, max(extent)]
        for p, c, outline in placed:
            i = min(range(len(lines)), key=lambda k: abs(lines[k] - c)) + 1
            found.append(Stiffener(p, plate, outline, (bounds[i + 1] - bounds[i - 1]) / 2))
    return found


def _element_mm(s: Stiffener) -> float:
    """The section's element thickness, estimated for a thin-walled outline as 2 x area / perimeter."""
    pts = s.outline
    area = abs(sum(u0 * h1 - u1 * h0 for (u0, h0), (u1, h1) in zip(pts, [*pts[1:], pts[0]], strict=True))) / 2
    perimeter = sum(math.dist(a, b) for a, b in zip(pts, [*pts[1:], pts[0]], strict=True))
    return 2 * area / perimeter


def _fail(detail: str) -> CheckResult:
    return CheckResult(id=CHECK, status=CheckStatus.FAIL, detail=detail, source=SERVICE.ref)


def _unit(v: Vec) -> Vec:
    length = math.sqrt(_dot(v, v))
    return (v[0] / length, v[1] / length, v[2] / length)


def _dot(a: Vec, b: Vec) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a: Vec, b: Vec) -> Vec:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _sub(a: Vec, b: Vec) -> Vec:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a: Vec, b: Vec) -> Vec:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _scale(a: Vec, k: float) -> Vec:
    return (a[0] * k, a[1] * k, a[2] * k)
