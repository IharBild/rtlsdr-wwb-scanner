# The own lines of two calibrations are joined in the GUI thread (status line of
# the calibration): the grid test must not run for every pair of lines
# (PC 28.12: the window stopped for 1.2 s with about 490 Airspy lines).
import numpy as np

from wwb_scanner.scanner import cleanup

STEP = 3125e-6      # MHz
GRID = 6.0          # MHz


def _lines(count, shift=0):
    return [[GRID * (i + 1) + shift * STEP, [-100.0, -99.0, -100.0]]
            for i in range(count)]


def test_grid_is_tested_only_for_lines_that_overlap(monkeypatch):
    calls = []
    real = cleanup._on_grid

    def counted(*args):
        calls.append(1)
        return real(*args)

    monkeypatch.setattr(cleanup, '_on_grid', counted)
    current, previous = _lines(200), _lines(200, shift=1)
    combined = cleanup.combine_own_lines(current, previous, STEP, GRID)
    assert len(combined) == 200
    assert all(len(levels) == 4 for _, levels in combined)
    # one call for each previous line, one for each overlapping pair
    assert len(calls) <= 2 * 200
