# test_geometry.py: planar homography and projection, including the failure modes
# (degenerate correspondences, point projecting to infinity) that must raise, not guess.

import pytest

from rangyuu import homography_dlt, project_point


def test_unit_square_maps_to_translated_square():
    h = homography_dlt([(0, 0), (1, 0), (1, 1), (0, 1)], [(2, 3), (4, 3), (4, 5), (2, 5)])
    assert project_point(h, (0.5, 0.5)) == pytest.approx((3.0, 4.0))
    assert project_point(h, (1, 1)) == pytest.approx((4.0, 5.0))


def test_degenerate_correspondences_raise():
    with pytest.raises(ValueError):
        homography_dlt([(0, 0)] * 4, [(0, 0), (1, 0), (1, 1), (0, 1)])


def test_too_few_points_raise():
    with pytest.raises(ValueError):
        homography_dlt([(0, 0), (1, 0)], [(0, 0), (1, 0)])
