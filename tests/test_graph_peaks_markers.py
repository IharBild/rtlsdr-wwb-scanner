"""V23.6 (expert review UX-2): the peak table, "next peak" and the delta of two markers are computed from the points
the cursor reads. The data of the scan are not changed."""
import numpy as np
import pytest

from wwb_scanner.ui.pyside import graph as g


def _scan():
    x = np.arange(500.0, 510.0, 0.025)
    y = np.full(x.size, -100.0)
    for f, lvl in ((501.0, -60.0), (503.5, -70.0), (503.55, -75.0), (507.0, -50.0), (509.0, -90.0)):
        y[int(round((f - 500.0) / 0.025))] = lvl
    return x, y


def test_floor_is_the_median():
    x, y = _scan()
    assert g.floor_of(y) == pytest.approx(-100.0)
    assert g.floor_of(np.array([np.nan, np.nan])) is None


def test_find_peaks_strongest_first_and_neighbours_merged():
    x, y = _scan()
    p = g.find_peaks(x, y, count=10, min_sep=0.2)
    assert [round(f, 3) for f, _ in p] == [507.0, 501.0, 503.5, 509.0]        # 503.55 is the shoulder of 503.5
    assert [lvl for _, lvl in p] == [-50.0, -60.0, -70.0, -90.0]
    assert [round(f, 3) for f, _ in g.find_peaks(x, y, count=2, min_sep=0.2)] == [507.0, 501.0]


def test_find_peaks_ignores_the_noise_floor():
    x = np.arange(500.0, 510.0, 0.025)
    assert g.find_peaks(x, np.full(x.size, -100.0), count=5, min_sep=0.2) == []
    assert g.find_peaks(x[:0], x[:0], count=5, min_sep=0.2) == []


def test_next_peak_goes_both_ways_and_none_at_the_end():
    x, y = _scan()
    assert g.next_peak(x, y, 501.0, +1) == (pytest.approx(503.5), -70.0)
    assert g.next_peak(x, y, 503.5, +1)[0] == pytest.approx(507.0)
    assert g.next_peak(x, y, 507.0, -1)[0] == pytest.approx(503.5)           # the shoulder 503.55 is not a peak
    assert g.next_peak(x, y, 509.0, +1) is None
    assert g.next_peak(x, y, 501.0, -1) is None


def test_peaks_csv_has_a_header_and_dot_decimals():
    text = g.peaks_csv([(507.0, -50.0), (501.0, -60.0)], -100.0)
    lines = text.strip().splitlines()
    assert lines[0] == 'f_MHz;level_dBFS_Hz;over_floor_dB'
    assert lines[1] == '507.000;-50.0;50.0'
    assert lines[2] == '501.000;-60.0;40.0'


def test_marker_delta():
    assert g.marker_delta((501.0, -60.0), (503.5, -70.0)) == pytest.approx((2.5, -10.0))


def test_step_point_moves_by_at_least_one_point_and_one_pixel():
    x = np.arange(500.0, 501.0, 0.025)
    assert g.step_point(x, 500.5, +1, 0.0) == int(round(0.5 / 0.025)) + 1            # one point on
    assert g.step_point(x, 500.5, -1, 0.0) == int(round(0.5 / 0.025)) - 1
    assert g.step_point(x, 500.5, +1, 0.1) in (24, 25)                # a pixel of 0.1 MHz: 4 points on
    assert g.step_point(x, 500.0, -1, 0.0) == 0 and g.step_point(x, 500.975, +1, 0.0) == x.size - 1
    assert g.step_point(x[:0], 500.0, +1, 0.0) is None
