"""V23.6: "what changed since the reference scan" (owner, 22.12.2026): the parts that appeared and the parts that
are gone. A part that one of the two scans did not measure is never "gone" or "unchanged": it is counted apart."""
import numpy as np
import pytest

from wwb_scanner.scanner import compare

STEP = 0.025


def scan(points=None, lo=500.0, hi=510.0, level=-100.0, step=STEP, noise=0.0, seed=1):
    f = np.round(np.arange(lo, hi + step / 2, step), 4)
    y = level + np.random.RandomState(seed).randn(f.size) * noise
    for mhz, over in (points or {}).items():
        y[np.argmin(np.abs(f - mhz))] += over
    return f, y


def test_a_new_carrier_is_appeared_and_a_lost_one_is_gone():
    got = compare.changes(scan({503.0: 20}), scan({507.0: 15}), threshold_db=6)
    assert [round(r['mhz'], 3) for r in got['appeared']] == [507.0]
    assert [round(r['mhz'], 3) for r in got['gone']] == [503.0]
    assert got['appeared'][0]['delta_db'] == pytest.approx(15, abs=0.1)
    assert got['gone'][0]['delta_db'] == pytest.approx(-20, abs=0.1)


def test_the_same_scans_with_noise_have_no_changes():
    got = compare.changes(scan(noise=0.5, seed=1), scan(noise=0.5, seed=2), threshold_db=6)
    assert not got['appeared'] and not got['gone']


def test_a_shift_of_all_levels_is_removed_and_named():
    got = compare.changes(scan(), scan({505.0: 12}, level=-93.0), threshold_db=6)
    assert got['offset_db'] == pytest.approx(7, abs=0.1)
    assert [round(r['mhz'], 3) for r in got['appeared']] == [505.0] and not got['gone']


def test_points_next_to_each_other_are_one_part():
    f, y = scan()
    y[(f >= 504.0) & (f <= 506.0)] += 18
    got = compare.changes(scan(), (f, y), threshold_db=6)
    assert len(got['appeared']) == 1
    r = got['appeared'][0]
    assert r['lo'] == pytest.approx(504.0) and r['hi'] == pytest.approx(506.0)


def test_what_one_scan_did_not_measure_is_counted_apart_not_gone():
    f, y = scan({508.0: 20})
    keep = f <= 506.0                                    # the later scan ends at 506
    got = compare.changes((f, y), (f[keep], y[keep]), threshold_db=6)
    assert not got['gone'] and not got['appeared']
    assert got['compared_mhz'] == pytest.approx(6.0, abs=0.05)
    assert got['not_compared_mhz'] == pytest.approx(4.0, abs=0.05)


def test_a_gap_of_nan_is_not_compared():
    f, y = scan()
    y2 = y.copy()
    y2[(f > 502.0) & (f < 503.0)] = np.nan
    got = compare.changes((f, y), (f, y2), threshold_db=6)
    assert got['not_compared_mhz'] == pytest.approx(1.0, abs=0.05) and not got['gone']


def test_scans_with_different_point_steps():
    got = compare.changes(scan(step=0.025), scan({505.0: 15}, step=0.0125), threshold_db=6)
    assert [round(r['mhz'], 3) for r in got['appeared']] == [505.0]


def test_no_common_points():
    got = compare.changes(scan(lo=470, hi=480), scan(lo=500, hi=510), threshold_db=6)
    assert got['compared_mhz'] == 0 and got['offset_db'] is None and not got['appeared']


def test_the_largest_changes_first_and_limited():
    pts = dict((500.0 + 0.1 * i, 10 + i * 0.1) for i in range(1, 90))
    got = compare.changes(scan(), scan(pts), threshold_db=6, limit=10)
    assert len(got['appeared']) == 10 and got['more_appeared'] == 79
    assert got['appeared'][0]['delta_db'] >= got['appeared'][-1]['delta_db']


def test_the_highest_point_on_the_grid_is_the_same_as_point_by_point():
    """27.12.2026: the loop over the points held the window for 0.7 s; the fast way gives the same numbers."""
    import numpy as np
    from wwb_scanner.scanner.compare import _on_grid
    rng = np.random.default_rng(5)
    f = np.sort(rng.uniform(470, 480, 900))
    f = f[(f < 473) | (f > 474)]                    # a gap
    y = rng.normal(-100, 5, f.size)
    y[rng.integers(0, f.size, 60)] = np.nan
    y[100:140] = np.nan                             # points of the grid with nothing measured
    for grid, half in ((np.arange(469, 481, 0.0125), 0.00625), (np.arange(469, 481, 0.05), 0.025), (f, 0.02)):
        slow = np.full(grid.size, np.nan)
        for i, g in enumerate(grid):
            part = y[(f >= g - half - 1e-6) & (f <= g + half + 1e-6)]
            part = part[np.isfinite(part)]
            if part.size:
                slow[i] = part.max()
        assert np.array_equal(_on_grid(f, y, grid, half), slow, equal_nan=True)
        assert np.isnan(slow).any() and np.isfinite(slow).any()
