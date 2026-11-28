"""Key values of a trough hopper, written independently of the rule files and the capabilities (ADR-0007 step 3).

The checks compare these with the values the rules derived and with what was measured on the model. Different
methods on purpose: the inside top size in closed form (the rules solve it by bisection), the capacity by exact
integration of the section area polynomial (the rules use Simpson's rule).

Coordinates as in the hopper: z = 0 at the slot, sides at ±y, ends at ±x; inside dimensions on the inner plate
surface. The end walls are vertical up to ``end_wall_vertical_height`` and then slope to the top.
"""

import math
from dataclasses import dataclass

from iaiep_esp.hopper.inputs import HopperParameters


@dataclass(frozen=True)
class KeyValues:
    inner_top_length_mm: float
    inner_top_width_mm: float
    side_wall_slope_deg: float
    end_wall_slope_deg: float
    valley_angle_deg: float
    capacity_m3: float


def key_values(p: HopperParameters) -> KeyValues:
    h, hv, t = p.height_mm.value, p.end_wall_vertical_height_mm.value, p.plate_thickness_mm.value
    sw, sl = p.slot_width_inside_mm.value, p.slot_length_inside_mm.value
    side_run = _inner_run(p.top_width_outside_mm.value - sw, h, t)
    end_run = _inner_run(p.top_length_outside_mm.value - sl, h - hv, t)
    width, length = sw + 2 * side_run, sl + 2 * end_run
    width_hv = sw + (width - sw) * hv / h  # inside width where the end walls start to slope
    valley = math.atan2(h - hv, math.hypot(end_run, (width - width_hv) / 2))
    capacity = _band(sl, 0.0, sw, (width_hv - sw) / hv if hv > 0 else 0.0, hv)
    capacity += _band(sl, 2 * end_run / (h - hv), width_hv, (width - width_hv) / (h - hv), h - hv)
    return KeyValues(
        inner_top_length_mm=length,
        inner_top_width_mm=width,
        side_wall_slope_deg=math.degrees(math.atan2(h, side_run)),
        end_wall_slope_deg=math.degrees(math.atan2(h - hv, end_run)),
        valley_angle_deg=math.degrees(valley),
        capacity_m3=capacity / 1e9,
    )


def _inner_run(outside_minus_slot: float, rise: float, t: float) -> float:
    """Horizontal run u of a sloped wall from the slot edge to the inner top edge, from the outside top size.

    The outer face is t / sin(slope) further out horizontally: A - 2u = 2 t sqrt(rise² + u²) / rise with
    A = outside top size - slot size. Squared, a quadratic in u; the smaller root has A - 2u > 0.
    """
    a_ = outside_minus_slot
    k = (t / rise) ** 2
    qa, qb, qc = 4 * (1 - k), -4 * a_, a_ * a_ - 4 * t * t
    return (-qb - math.sqrt(qb * qb - 4 * qa * qc)) / (2 * qa)


def _band(length0: float, dlength: float, width0: float, dwidth: float, height: float) -> float:
    """Integral over a band of height ``height`` of (length0 + dlength z)(width0 + dwidth z) dz."""
    return (
        length0 * width0 * height
        + (length0 * dwidth + width0 * dlength) * height**2 / 2
        + dlength * dwidth * height**3 / 3
    )
