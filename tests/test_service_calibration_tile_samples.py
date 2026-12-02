"""V23.1: the floor calibration reads the same number of samples per tile
whatever Sweeps Per Scan the user has set.

Owner's request (02.12.2026): make the calibration faster without losing the
accuracy it needs. The time of a tile is about 43 ms + 0.85 ms per sweep, so
80 sweeps took 4.2 min and 40 sweeps take 2.9 min (-30 %, estimate from the logs
of the user's PC). Measured on the user's three terminated scans at 49.6 dB:
the noise of 40 sweeps changes 1-4 of the 89 own spurs, all of them at the
0.5 dB threshold, while two real calibrations at 80 sweeps differ by 8-17
spurs (the state of the dongle, not noise)."""
import pytest

from wwb_scanner import service
from wwb_scanner.scanner import cleanup
from wwb_scanner.scanner.config import ScanConfig


def _prepared(**sampling):
    base = ScanConfig({'device': {'gain': 49.6}, 'sampling': sampling})
    return service.prepare(service.FLOOR_CALIBRATION, base)[0], base


@pytest.mark.parametrize('sweeps', [1, 20, 40, 80, 320])
def test_calibration_tile_has_the_same_samples_whatever_the_sweeps_of_the_scan(sweeps):
    c, base = _prepared(sweeps_per_scan=sweeps)
    assert c.sampling.samples_per_sweep * c.sampling.sweeps_per_scan == cleanup.CALIBRATION_TILE_SAMPLES
    assert base.sampling.sweeps_per_scan == sweeps            # the user's settings are not changed


@pytest.mark.parametrize('per_sweep', [512, 2048, 4096, 8192])
def test_calibration_follows_the_size_of_a_sweep(per_sweep):
    c, _ = _prepared(samples_per_sweep=per_sweep)
    assert c.sampling.samples_per_sweep == per_sweep
    assert abs(c.sampling.samples_per_sweep * c.sampling.sweeps_per_scan
               - cleanup.CALIBRATION_TILE_SAMPLES) < per_sweep


def test_calibration_keeps_window_overlap_and_rate_of_the_scan():
    c, base = _prepared(window_size=96, sweep_overlap_ratio=0.65, sample_rate=2.4e6)
    for key in ('window_size', 'sweep_overlap_ratio', 'sample_rate', 'window_type'):
        assert c.sampling[key] == base.sampling[key], key


def test_the_value_is_the_tested_one():
    assert cleanup.CALIBRATION_TILE_SAMPLES == 2048 * 40
