"""Calculation services (ADR-0021): section properties from an outline and the stiffener-bending service, against
values worked out by hand."""

import pytest

from iaiep.calc import OutsideValidity
from iaiep.calc.sections import polygon, rectangle
from iaiep.calc.stiffener import SERVICE


def test_section_properties_of_an_outline_match_the_rectangles_it_is_made_of() -> None:
    assert polygon([(0, 0), (10, 0), (10, 100), (0, 100)]).i_mm4 == pytest.approx(10 * 100**3 / 12)
    # An angle 75x50x6 drawn as one outline equals its two legs combined.
    angle = polygon([(0, 0), (6, 0), (6, 69), (50, 69), (50, 75), (0, 75)])
    legs = rectangle(6, 69, 0).combined(rectangle(50, 6, 69))
    assert (angle.area_mm2, angle.centroid_h_mm, angle.i_mm4) == pytest.approx(
        (legs.area_mm2, legs.centroid_h_mm, legs.i_mm4)
    )


def test_a_flat_bar_stiffener_on_its_plate_by_hand() -> None:
    """Flat bar 10 x 100 on a 10 mm plate, 100 mm acting: T-section with neutral axis 22.5 mm above the plate face,
    I = 2 354 167 mm4, W = I / 77.5 mm; 10 kPa on 500 mm over 2000 mm: M = 2.5 kNm, stress 82.30 MPa."""
    out = SERVICE(
        pressure_kpa=10,
        span_mm=2000,
        tributary_width_mm=500,
        section_outline_mm=[(0, 0), (10, 0), (10, 100), (0, 100)],
        plate_thickness_mm=10,
        effective_width_mm=100,
        yield_strength_mpa=235,
        partial_factor=1.0,
        elastic_modulus_mpa=210000,
    )
    assert out["neutral_axis_mm"] == pytest.approx(22.5)
    assert out["second_moment_cm4"] == pytest.approx(235.41667, rel=1e-6)
    assert out["moment_knm"] == pytest.approx(2.5)
    assert out["stress_mpa"] == pytest.approx(82.30, abs=0.01)
    assert out["utilisation"] == pytest.approx(82.30 / 235, abs=1e-4)
    assert out["deflection_mm"] == pytest.approx(2.107, abs=0.001)


def test_a_stub_is_outside_the_method_and_inputs_must_be_complete() -> None:
    inputs = {
        "pressure_kpa": 3,
        "span_mm": 250,
        "tributary_width_mm": 500,
        "section_outline_mm": [(0, 0), (6, 0), (6, 75), (0, 75)],
        "plate_thickness_mm": 5,
        "effective_width_mm": 150,
        "yield_strength_mpa": 235,
        "partial_factor": 1.0,
        "elastic_modulus_mpa": 210000,
    }
    with pytest.raises(OutsideValidity, match="not a beam"):
        SERVICE(**inputs)
    with pytest.raises(TypeError, match="missing inputs"):
        SERVICE(pressure_kpa=3)


def test_a_build_frame_is_a_proper_rotation() -> None:
    from iaiep.cad.transform import Rigid

    m = Rigid.from_axes((0, 1, 0), (0, 0, 1), (10, 0, 0))  # local z becomes +x
    assert m.vector((0, 0, 1)) == pytest.approx((1, 0, 0))
    assert m.point((1, 2, 3)) == pytest.approx((13, 1, 2))
    with pytest.raises(ValueError, match="perpendicular"):
        Rigid.from_axes((1, 0, 0), (1, 1, 0))
