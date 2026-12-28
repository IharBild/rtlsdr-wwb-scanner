"""M-4 (deep test of 27.12.2026): a block wider than 24 MHz on the air during the floor calibration (four adjacent
multiplexes, LTE 800) does not become part of the floor - the later scans would be lowered there by its level."""
import numpy as np
import pytest

from wwb_scanner.scanner import cleanup

STEP = 0.025


def floor(lo=30., hi=1100., seed=1):
    f = np.round(np.arange(lo, hi, STEP), 6)
    return f, -96. + np.random.RandomState(seed).normal(0., .05, f.size)


def raised(f, y, blocks, db):
    y = y.copy()
    for lo, hi in blocks:
        y[(f >= lo) & (f <= hi)] += db
    return y


@pytest.mark.parametrize('blocks,db', [
    ([(478.2 + 8 * i, 485.8 + 8 * i) for i in range(4)], 20.),
    ([(478.2 + 8 * i, 485.8 + 8 * i) for i in range(4)], 6.),
    ([(791., 821.)], 6.),
])
def test_a_wide_block_is_left_out_of_the_floor(blocks, db):
    f, y = floor()
    out, leaks = cleanup.ignore_leaks(f, raised(f, y, blocks, db))
    inside = (f >= blocks[0][0]) & (f <= blocks[-1][1])
    assert np.max(out[inside]) < -95.5
    assert leaks and leaks[0][0] < blocks[0][0] + 1 and leaks[-1][1] > blocks[-1][1] - 1


def test_a_wide_hump_outside_the_tv_and_mobile_bands_stays_floor():
    f, y = floor()
    y = raised(f, y, [(250., 290.)], 3.)
    out, leaks = cleanup.ignore_leaks(f, y)
    assert not leaks and np.array_equal(out, y)


def test_a_step_that_stays_up_is_not_a_block():
    f, y = floor()
    y = raised(f, y, [(600., 1100.)], 3.)
    out, leaks = cleanup.ignore_leaks(f, y)
    assert not leaks and np.array_equal(out, y)
