"""The floor calibration dot of Scan settings must agree with the scan: a calibration
made with another tile step (Overlap Ratio) is not used, so it is not shown green."""
import numpy as np
import pytest

from wwb_scanner.scanner import cleanup
from wwb_scanner.scanner.main import tile_period
from wwb_scanner.scanner.sample_processing import tile_keep
from wwb_scanner.ui.pyside.scanner import _floor_info

KEEP = tile_keep(None)


@pytest.mark.parametrize('overlap, period', [(0.65, 31), (0.5, 24), (0.8, 36), (0.0, 1)])
def test_period_of_the_scan_settings(overlap, period):
    assert tile_period(2400000, overlap, 96, KEEP) == period


def _calibrate(period):
    f = np.arange(30.0, 1766.0, 0.025)
    rng = np.random.default_rng(1)
    y = -96.0 + rng.normal(0, 0.3, f.size)
    prof = cleanup.build_profile(f, y, 30.0, period,
                                 meta={'gain': 33.8, 'sample_rate': 2400000, 'window_size': 96,
                                       'created': '2099-01-01 00:00'})
    cleanup.save_profile(prof, cleanup.profile_path(33.8, 2400000, 96))


def test_matching_step_is_ok(tmp_path, monkeypatch):
    monkeypatch.setenv('WWB_SCANNER_DATA', str(tmp_path))
    _calibrate(31)
    assert _floor_info(cleanup, 33.8, 2400000, 96, 31)['floorState'] == 'ok'


def test_other_step_is_not_green(tmp_path, monkeypatch):
    monkeypatch.setenv('WWB_SCANNER_DATA', str(tmp_path))
    _calibrate(24)
    info = _floor_info(cleanup, 33.8, 2400000, 96, 31)
    assert info['floorState'] == 'warn'
    assert info['floorText'] == 'made with another tile step - calibrate again'
