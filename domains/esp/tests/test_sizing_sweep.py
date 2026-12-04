"""Sizing sweep (plan level, no FreeCAD): how far the records, patterns, rules and library follow a change of size.

Each variant changes the main sizes of a synthetic record and builds its plan. It must build (and pass its rule
constraints), or build and fail the named rule ("rule:<id>"), or be refused for a real design conflict with a clear
message ("refused:<text>"). A KNOWN LIMIT, when one is found, is marked
``pytest.mark.xfail(strict=True, raises=ValueError, reason="KNOWN LIMIT: ...")``: when a change removes it, the
strict xfail fails, so the entry must be moved to "must build". The list is the measure of flexibility
(PROJECT_STATUS, sizing flexibility analysis of 1 Dec 2026).
"""

import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from iaiep.cad.build import build
from iaiep.cad.cli import build_plan
from iaiep.cad.plan import BentPlate, Plan
from iaiep.ekm.model import derive
from iaiep_esp.content import esp_content

EXAMPLES = Path(__file__).parents[1] / "examples"
CONTENT = esp_content()
Params = dict[str, Any]


def _set(**values: Any) -> Callable[[Params], None]:
    def change(p: Params) -> None:
        for name, value in values.items():  # a design-basis value is overridden in the record (ADR-0019)
            p[name] = p.get(name, {"status": "selected", "rationale": "sweep"}) | {"value": value}

    return change


def _baffle_levels(levels: list[float]) -> Callable[[Params], None]:
    def change(p: Params) -> None:
        p["plate_length_mm"]["value"] = 1500
        p["baffle_levels_mm"] = {"value": levels, "unit": "mm", "status": "specified", "source": "test"}

    return change


def _hopper_length(s: float) -> Callable[[Params], None]:
    def change(p: Params) -> None:
        top = p["top_length_outside_mm"]["value"] * s
        p["top_length_outside_mm"]["value"] = top
        p["slot_length_inside_mm"]["value"] = top - 1500  # end walls keep their offset

    return change


def _hopper_scale(length: float = 1, width: float = 1, height: float = 1) -> Callable[[Params], None]:
    def change(p: Params) -> None:
        _hopper_length(length)(p)
        p["top_width_outside_mm"]["value"] *= width
        for name in ("height_mm", "end_wall_vertical_height_mm"):
            p[name]["value"] *= height
        p["tier_heights_mm"]["value"] = [t * height for t in p["tier_heights_mm"]["value"]]

    return change


TOO_TALL = "refused:does not fit on SideRight-T2"  # the 1300 mm door is taller than the tier

HOPPER = "hopper_synthetic.toml"
CASING = "casing_wall_synthetic.toml"
SCREEN = "inlet_screen_synthetic.toml"

VARIANTS = [
    # Hopper without accessories: the shell and structure rules follow.
    pytest.param(HOPPER, False, _hopper_length(0.6), None, id="hopper-length-x0.6"),
    pytest.param(HOPPER, False, _hopper_length(1.25), None, id="hopper-length-x1.25"),
    pytest.param(HOPPER, False, _hopper_scale(width=0.7), None, id="hopper-width-x0.7"),
    pytest.param(HOPPER, False, _hopper_scale(width=1.3), None, id="hopper-width-x1.3"),
    pytest.param(HOPPER, False, _hopper_scale(width=1.6), "rule:min-valley-angle@0.1.0", id="hopper-width-x1.6"),
    pytest.param(HOPPER, False, _hopper_scale(height=0.8), None, id="hopper-height-x0.8"),
    pytest.param(HOPPER, False, _set(tier_heights_mm=[800, 800, 800, 900, 900]), None, id="hopper-5-tiers"),
    pytest.param(HOPPER, False, _set(support_column_bays=2), None, id="hopper-2-bays"),
    pytest.param(HOPPER, False, _hopper_scale(0.7, 0.7, 0.7), None, id="hopper-x0.7"),
    pytest.param(HOPPER, False, _hopper_scale(1.3, 1.3, 1.3), None, id="hopper-x1.3"),
    pytest.param(HOPPER, False, _hopper_length(1.5), None, id="hopper-length-x1.5"),
    pytest.param(HOPPER, False, _hopper_length(2), None, id="hopper-length-x2"),
    pytest.param(HOPPER, False, _set(support_column_bays=5), None, id="hopper-5-bays"),
    # Hopper with its doors and level nozzles.
    pytest.param(HOPPER, True, _hopper_length(1.25), None, id="hopper+acc-length-x1.25"),
    pytest.param(HOPPER, True, _hopper_scale(1.3, 1.3, 1.3), None, id="hopper+acc-x1.3"),
    pytest.param(HOPPER, True, _hopper_length(0.6), None, id="hopper+acc-length-x0.6"),
    pytest.param(HOPPER, True, _hopper_scale(width=0.7), None, id="hopper+acc-width-x0.7"),
    pytest.param(
        HOPPER, True, _hopper_scale(height=0.8), "refused:does not fit on EndOutlet-T2", id="hopper+acc-height-x0.8"
    ),
    pytest.param(HOPPER, True, _set(tier_heights_mm=[2000, 2200]), None, id="hopper+acc-2-tiers"),
    # A real conflict, not a limit: the synthetic door (1300 mm envelope) is taller than these tiers' panels.
    pytest.param(HOPPER, True, _set(tier_heights_mm=[1000, 1000, 1100, 1100]), TOO_TALL, id="hopper+acc-4-tiers"),
    pytest.param(HOPPER, True, _hopper_scale(0.7, 0.7, 0.7), TOO_TALL, id="hopper+acc-x0.7"),
    # Casing.
    pytest.param(CASING, True, _set(casing_length_mm=4500), None, id="casing-length-x0.5"),
    pytest.param(CASING, True, _set(casing_length_mm=18000), None, id="casing-length-x2"),
    pytest.param(CASING, True, _set(casing_width_mm=10000), None, id="casing-width-x2"),
    pytest.param(CASING, True, _set(casing_height_mm=4000, row_heights_mm=[2000, 2000]), None, id="casing-2-rows"),
    pytest.param(
        CASING,
        True,
        _set(casing_height_mm=8000, row_heights_mm=[2000] * 4),
        None,
        id="casing-4-rows",
    ),
    # Screen field.
    pytest.param(SCREEN, True, _set(plate_count=2), None, id="screen-2-plates"),
    pytest.param(SCREEN, True, _set(plate_count=8), None, id="screen-8-plates"),
    pytest.param(SCREEN, True, _set(plate_length_mm=1500), None, id="screen-plates-1500"),
    pytest.param(SCREEN, True, _set(baffle_rows=4), None, id="screen-4-baffle-rows"),
    # Baffles a plate this short cannot carry: refused by a named rule, not built past the plate's top.
    pytest.param(SCREEN, True, _set(plate_length_mm=1500, baffle_rows=1), None, id="screen-1500-1-row"),
    pytest.param(
        SCREEN, True, _baffle_levels([1000, 1400]), "rule:baffles-on-plates@0.1.0", id="screen-baffle-off-plate"
    ),
]


def _plan(record: str, components: bool, change: Callable[[Params], None]) -> tuple[Plan, list[str]]:
    data = tomllib.loads((EXAMPLES / record).read_text(encoding="utf-8"))
    if not components:
        data["components"] = []
    change(data["parameters"])
    ekm, evaluation = derive(CONTENT.compose(data), CONTENT.packages)
    return build_plan(ekm, build(ekm, CONTENT.library)), [c.rule for c in evaluation.failed_constraints]


@pytest.mark.parametrize(("record", "components", "change", "expect"), VARIANTS)
def test_a_resized_record_builds(
    record: str, components: bool, change: Callable[[Params], None], expect: str | None
) -> None:
    if expect and expect.startswith("refused:"):
        with pytest.raises(ValueError, match=expect.removeprefix("refused:")):
            _plan(record, components, change)
        return
    plan, failed = _plan(record, components, change)
    assert plan.parts
    assert failed == ([expect.removeprefix("rule:")] if expect else [])


def test_longer_screen_plates_are_perforated_over_their_length() -> None:
    plan, _ = _plan(SCREEN, True, _set(plate_length_mm=7200))
    plate = next(p for p in plan.parts if isinstance(p, BentPlate) and p.role == "screen plate")
    assert max(h.u_mm for h in plate.holes) > plate.length_mm - 300
