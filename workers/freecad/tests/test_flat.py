import pytest

from iaiep_worker import flat


def test_sloped_plate_unfolds_with_v_up_the_plate() -> None:
    # 1000 wide, rising 300 over 400 horizontally: 500 along the slope.
    points = [(0.0, 0.0, 0.0), (1000.0, 0.0, 0.0), (1000.0, 400.0, 300.0), (0.0, 400.0, 300.0)]
    contour = flat.flat_contour(points, (0.0, -0.6, 0.8))
    assert flat.flat_size(contour) == pytest.approx((1000.0, 500.0))
    assert flat.polygon_area(contour) == pytest.approx(500_000.0)


def test_horizontal_plate_unfolds_along_x() -> None:
    points = [(10.0, 20.0, 5.0), (230.0, 20.0, 5.0), (230.0, 210.0, 5.0), (10.0, 210.0, 5.0)]
    contour = flat.flat_contour(points, (0.0, 0.0, 1.0))
    assert flat.flat_size(contour) == pytest.approx((220.0, 190.0))
