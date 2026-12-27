"""PRO-13: the free ranges as a list of frequencies for a WWB inclusion group
(25.12.2026). A listed frequency has all of its channel (+-100 kHz) inside a
free range."""
import numpy as np

from wwb_scanner import coordination as co


def ranges(*spans):
    return dict(free=[dict(lo=a, hi=b, status='') for a, b in spans])


def test_frequencies_keep_their_channel_inside_the_range():
    got = co.free_list(ranges((500.0, 501.0)))
    assert got[0] == 500.1 and got[-1] == 500.9 and len(got) == 33
    assert all(round(b - a, 4) == 0.025 for a, b in zip(got, got[1:]))


def test_frequencies_are_on_the_25_khz_grid_whatever_the_edges_are():
    got = co.free_list(ranges((500.013, 500.513)))
    assert got[0] == 500.125 and got[-1] == 500.4


def test_a_range_narrower_than_a_channel_gives_nothing():
    assert co.free_list(ranges((500.0, 500.175))) == []


def test_a_range_of_exactly_one_channel_gives_its_centre():
    assert co.free_list(ranges((500.0, 500.2))) == [500.1]


def test_nothing_unmeasured_or_occupied_is_listed():
    f = np.arange(500.0, 503.0001, 0.025)
    y = np.full(f.size, -100.0)
    y[(f > 500.99) & (f < 501.51)] = np.nan          # a gap of the scan
    y[(f > 501.99) & (f < 502.21)] = -40.0           # a transmitter
    got = co.free_list(co.free_ranges(f, y, -80.0, 0.2))
    assert got
    for mhz in got:
        near = (f >= mhz - 0.1 + 1e-6) & (f <= mhz + 0.1 - 1e-6)
        assert np.isfinite(y[near]).all() and (y[near] < -80.0).all(), mhz


def test_text_has_one_frequency_in_mhz_per_line():
    assert co.free_list_text([470.1, 470.125]) == '470.100\n470.125\n'
