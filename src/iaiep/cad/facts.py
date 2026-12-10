"""Geometry facts of built parts, for acceptance rules (ADR-0028).

A fact is derived from the construction plan the CAD worker builds, never typed in: a rule input bound to a geometry
fact therefore cannot be satisfied by a value in the record. Facts are named ``Part.fact``. A fact that cannot be
established for a part (for example hole distances on a plate with slots) is left out, so a rule that needs it is
inconclusive rather than guessed.
"""

import math
from dataclasses import dataclass
from itertools import combinations

from iaiep.cad import sheet
from iaiep.cad.connectivity import PlanGeometry, gap_facts
from iaiep.cad.plan import BentPlate, Plan


@dataclass(frozen=True)
class Fact:
    value: float
    unit: str
    origin: str  # how it was established


def geometry_facts(plan: Plan, joint_gap_mm: float | None = None) -> dict[str, Fact]:
    """With the joint tolerance, also ``<part>.structure_gap_mm`` for the parts not joined to the main body
    (ADR-0033)."""
    facts: dict[str, Fact] = {}
    for part in plan.parts:
        if isinstance(part, BentPlate):
            facts |= {f"{part.name}.{name}": fact for name, fact in _bent_plate(part).items()}
    if joint_gap_mm is not None:
        geometry = PlanGeometry.of(plan, joint_gap_mm)
        origin = "least distance of the part's body to any other part, from convex hulls (a lower bound)"
        bodies = geometry.bodies(geometry.candidates, exact=False)
        facts |= {k: Fact(v, "mm", origin) for k, v in gap_facts(bodies).items()}
    return facts


def _bent_plate(p: BentPlate) -> dict[str, Fact]:
    """Thickness, inner bend radius and sizes; for round holes on the flat pattern the largest diameter, the least
    distance from a hole centre to the blank edge and the least distance between hole centres."""
    flat = "flat pattern of the construction plan"
    width = sheet.developed_width(p.legs_mm, p.bends_deg, p.inner_radius_mm, p.thickness_mm, p.k_factor)
    facts = {
        "thickness_mm": Fact(p.thickness_mm, "mm", "plate thickness of the construction plan"),
        "length_mm": Fact(p.length_mm, "mm", flat),
        "developed_width_mm": Fact(width, "mm", f"{flat}, K = {p.k_factor:g}"),
    }
    if p.bends_deg:
        facts["inner_radius_mm"] = Fact(p.inner_radius_mm, "mm", "inner bend radius of the construction plan")
    if not p.holes or any(h.diameter_mm is None for h in p.holes):
        return facts  # no holes, or slots: hole distances are not established
    centres = [(h.u_mm, h.v_mm) for h in p.holes]
    facts["hole_diameter_max_mm"] = Fact(max(h.diameter_mm or 0.0 for h in p.holes), "mm", flat)
    edge = min(min(u, p.length_mm - u, v, width - v) for u, v in centres)
    facts["hole_edge_distance_min_mm"] = Fact(edge, "mm", f"{flat}: hole centre to blank edge")
    if len(centres) > 1:
        spacing = min(math.dist(a, b) for a, b in combinations(centres, 2))
        facts["hole_spacing_min_mm"] = Fact(spacing, "mm", f"{flat}: between hole centres")
    return facts
