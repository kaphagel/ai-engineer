import math

import pytest

from iaiep_worker import sheet


def _ends(segs: list[sheet.Line | sheet.Arc]) -> list[tuple[sheet.Point2, sheet.Point2]]:
    return [(s[1], s[-1]) for s in segs]


def test_the_section_is_one_closed_chain_of_lines_and_arcs() -> None:
    segs = sheet.segments([100.0, 360.0, 100.0], [90.0, 90.0], 2.0, 2.0)
    assert [s[0] for s in segs].count("arc") == 4  # two bends, on both faces
    ends = _ends(segs)
    for (_, b), (a, _) in zip(ends, ends[1:] + ends[:1], strict=True):
        assert a == pytest.approx(b, abs=1e-9)


def test_a_hole_is_placed_on_its_leg_with_the_normal_into_the_thickness() -> None:
    allowance = math.pi / 2 * (2 + 0.5 * 2)
    point, normal = sheet.hole_on_face(100 + allowance + 180, [100.0, 360.0, 100.0], [90.0, 90.0], 2.0, 2.0, 0.5)
    assert point == pytest.approx((104, 4 + 180), abs=1e-9)  # half-way up the web, on face A
    assert normal == pytest.approx((-1, 0), abs=1e-12)  # into the thickness, towards the inside of the channel
    assert sheet.developed_width([100.0, 360.0, 100.0], [90.0, 90.0], 2.0, 2.0, 0.5) == pytest.approx(
        560 + 2 * allowance
    )
    assert sheet.bend_lines([100.0, 360.0, 100.0], [90.0, 90.0], 2.0, 2.0, 0.5) == pytest.approx(
        [100 + allowance / 2, 460 + allowance * 1.5]
    )
