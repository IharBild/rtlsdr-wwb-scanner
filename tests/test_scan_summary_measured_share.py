"""Stitch mockups, stage 3: how much of the asked range a stopped scan measured.
The number comes from the points and the asked ranges only; without the asked ranges it is not known."""
import numpy as np
import pytest

from wwb_scanner import scan_summary
from test_scan_summary_remarks import make, grid


def test_a_complete_scan_has_no_share():
    assert scan_summary.summarize(make(grid(470, 480)))['share'] is None


def test_a_stopped_scan_tells_the_measured_part_of_the_asked_range():
    s = scan_summary.summarize(make(grid(470, 475)))          # half of 470-480
    assert s['state'] == 'gaps'
    assert s['share'] == pytest.approx(0.5, abs=0.02)


def test_the_gap_between_two_ranges_does_not_count():
    sp = make(grid(470, 480), lo=470, hi=530, ranges='[[470, 480], [520, 530]]')
    assert scan_summary.summarize(sp)['share'] == pytest.approx(0.5, abs=0.02)


def test_a_file_without_the_asked_range_has_no_share():
    f = np.r_[grid(470, 473), grid(476, 480)]
    s = scan_summary.summarize(make(f, lo=None))
    assert s['state'] == 'gaps' and s['share'] is None


def test_the_share_never_reaches_one_while_there_are_gaps():
    s = scan_summary.summarize(make(grid(470, 479.9)))
    assert s['state'] == 'gaps' and 0. <= s['share'] < 1.


def test_no_points_has_no_share():
    assert scan_summary.summarize(make([]))['share'] is None
