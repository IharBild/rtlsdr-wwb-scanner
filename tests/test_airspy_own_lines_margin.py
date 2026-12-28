"""A line on the grid of the Airspy's clocks is hidden up to 9 dB over its calibrated
level (owner's decision 27.12.2026, L-2: without antenna such a line moved by up to 8.5 dB between
scans; 6 dB before), another one up to 4 dB (17.12.2026)."""
import numpy as np
import pytest

from wwb_scanner.receivers.profile import AIRSPY_MINI, RTL_SDR
from wwb_scanner.scanner import cleanup as C

F = np.arange(470.0, 700.0001, 0.025)


def scan(mhz, top):
    y = -125. + np.random.RandomState(3).randn(F.size) * 0.3
    i = int(round((mhz - F[0]) / 0.025))
    y[i - 1:i + 2] = (top - 6., top, top - 6.)
    return y


def hidden(mhz, over):
    y = scan(mhz, -106. + over)
    out, gone, _ = C.hide_own_lines(F, y, [], C.find_own_lines(F, scan(mhz, -106.)),
                                    AIRSPY_MINI.own_line_fixed_grid_mhz)
    assert gone or np.array_equal(out, y)
    return bool(gone)


@pytest.mark.parametrize('mhz', [600., 480., 510., 630.])
@pytest.mark.parametrize('over, gone', [(-3., True), (3.5, True), (5.8, True), (8.5, True), (8.8, True), (9.3, False), (15., False)])
def test_grid_line(mhz, over, gone):
    assert hidden(mhz, over) is gone


@pytest.mark.parametrize('mhz', [539.8, 518.15, 603.])
@pytest.mark.parametrize('over, gone', [(3.5, True), (4.3, False), (5.8, False)])
def test_line_off_the_grid(mhz, over, gone):
    assert hidden(mhz, over) is gone


def test_without_a_grid_the_margin_is_the_old_one():
    _, gone, _ = C.hide_own_lines(F, scan(600., -101.), [], C.find_own_lines(F, scan(600., -106.)))
    assert gone == []


def test_only_the_airspy_has_the_grid():
    assert AIRSPY_MINI.own_line_fixed_grid_mhz == 6. and RTL_SDR.own_line_fixed_grid_mhz == 0.


def test_a_scan_passes_the_grid(monkeypatch):
    import inspect
    from wwb_scanner.scanner import main
    assert 'other.own_line_fixed_grid_mhz' in inspect.getsource(main)
