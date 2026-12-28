"""Deep test of 27.12.2026 (mutation testing): no test noticed when a small hole inside an asked range stopped
being reported - a gap of a few points would read as measured."""
import numpy as np
import pytest

from wwb_scanner import scan_summary


@pytest.mark.parametrize('points', [1, 2, 3])
def test_a_hole_of_a_few_points_inside_the_asked_range_is_reported(points):
    f = np.round(np.arange(500, 510.0001, .025), 4)
    keep = np.ones(f.size, bool)
    keep[200:200 + points] = False                              # from 505.000 MHz
    holes = scan_summary.not_measured(f[keep], np.full(keep.sum(), -90.), [(500., 510.)])
    assert len(holes) == 1, holes
    assert holes[0][0] == pytest.approx(504.9875, abs=.001)
    assert holes[0][1] - holes[0][0] == pytest.approx(.025 * points, abs=.001)
