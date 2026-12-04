"""Calculation service ``iaiep.stiffener-bending`` (ADR-0021): a wall stiffener with its attached plate under a uniform
pressure on the wall, as a simply supported beam. First-principles beam theory; no design code is copied, and the
load, the effective plate width and the partial factor are inputs (design basis and record, Appendix C.6 E-02/E-03).
"""

from collections.abc import Sequence
from typing import Any

from iaiep.calc import OutsideValidity, Service
from iaiep.calc.sections import polygon, rectangle

MIN_SPAN_TO_DEPTH = 5.0


def stiffener_bending(
    pressure_kpa: float,
    span_mm: float,
    tributary_width_mm: float,
    section_outline_mm: Sequence[tuple[float, float]],
    plate_thickness_mm: float,
    effective_width_mm: float,
    yield_strength_mpa: float,
    partial_factor: float,
    elastic_modulus_mpa: float,
) -> dict[str, Any]:
    positive = {
        "span_mm": span_mm,
        "tributary_width_mm": tributary_width_mm,
        "plate_thickness_mm": plate_thickness_mm,
        "effective_width_mm": effective_width_mm,
        "yield_strength_mpa": yield_strength_mpa,
        "partial_factor": partial_factor,
        "elastic_modulus_mpa": elastic_modulus_mpa,
    }
    bad = [name for name, value in positive.items() if not value > 0]
    if bad or pressure_kpa < 0:
        raise OutsideValidity(f"inputs must be positive: {', '.join(bad or ['pressure_kpa'])}")
    heights = [h for _, h in section_outline_mm]
    if min(heights) < -1e-6:
        raise OutsideValidity("the section outline must stand on the plate (h >= 0)")
    depth = max(heights) + plate_thickness_mm
    if span_mm < MIN_SPAN_TO_DEPTH * depth:
        raise OutsideValidity(f"span {span_mm:g} mm is below {MIN_SPAN_TO_DEPTH:g} x depth {depth:g} mm: not a beam")

    plate = rectangle(min(effective_width_mm, tributary_width_mm), plate_thickness_mm, -plate_thickness_mm)
    section = polygon(section_outline_mm).combined(plate)
    far = max(max(heights) - section.centroid_h_mm, section.centroid_h_mm + plate_thickness_mm)
    w = section.i_mm4 / far
    q = pressure_kpa / 1000 * tributary_width_mm  # N/mm
    moment = q * span_mm**2 / 8  # N mm
    stress = moment / w
    deflection = 5 * q * span_mm**4 / (384 * elastic_modulus_mpa * section.i_mm4)
    return {
        "moment_knm": moment / 1e6,
        "second_moment_cm4": section.i_mm4 / 1e4,
        "section_modulus_cm3": w / 1e3,
        "neutral_axis_mm": section.centroid_h_mm,
        "stress_mpa": stress,
        "utilisation": stress * partial_factor / yield_strength_mpa,
        "deflection_mm": deflection,
        "span_to_deflection": span_mm / deflection if deflection > 0 else float("inf"),
    }


SERVICE = Service(
    id="iaiep.stiffener-bending",
    version="0.1.0",
    title="Wall stiffener with attached plate under uniform pressure",
    method=(
        "Simply supported beam over the stiffener's length; line load = pressure x tributary width (half the clear "
        "distance to the neighbouring stiffener or panel edge on each side); M = q L^2 / 8. Section: the stiffener's "
        "own outline plus an attached plate strip of the effective width (not wider than the tributary width), "
        "second moment of area from the outline; stress = M / W at the extreme fibre; utilisation = stress x "
        "partial factor / yield strength; deflection = 5 q L^4 / (384 E I)."
    ),
    validity=(
        f"Elastic, small deflections; span at least {MIN_SPAN_TO_DEPTH:g} x depth; the free flange laterally stable "
        "(lateral-torsional buckling not checked); end supports rigid; openings next to a stiffener ignored (their "
        "frames would carry part of the load, so this is conservative). The plate between stiffeners is not checked."
    ),
    inputs={
        "pressure_kpa": "kPa",
        "span_mm": "mm",
        "tributary_width_mm": "mm",
        "section_outline_mm": "mm",
        "plate_thickness_mm": "mm",
        "effective_width_mm": "mm",
        "yield_strength_mpa": "MPa",
        "partial_factor": "",
        "elastic_modulus_mpa": "MPa",
    },
    outputs={
        "moment_knm": "kN m",
        "second_moment_cm4": "cm4",
        "section_modulus_cm3": "cm3",
        "neutral_axis_mm": "mm",
        "stress_mpa": "MPa",
        "utilisation": "",
        "deflection_mm": "mm",
        "span_to_deflection": "",
    },
    function=stiffener_bending,
)
