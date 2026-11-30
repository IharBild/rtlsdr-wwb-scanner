"""V23, stage 4: the cleaning of the RTL-SDR runs for the RTL-SDR only, and
each receiver has its calibration folder. Airspy scans run on the RTL-SDR
simulator: nothing here was measured with an Airspy.
"""
import os

import numpy as np
import pytest

import sim
from profile_scan import home_fixture, make, scan
from wwb_scanner import dongles, paths, service
from wwb_scanner.scanner import cleanup
from wwb_scanner.scanner import config as cfgmod

__all__ = ['home_fixture']          # the fixture 'home' of profile_scan
pytestmark = pytest.mark.usefixtures('home')


def test_floor_calibration_range_of_the_receiver():
    rtl, _ = service.prepare(service.FLOOR_CALIBRATION, cfgmod.ScanConfig())
    assert list(rtl.scan_range) == [0.5, 1766.]
    air, _ = service.prepare(service.FLOOR_CALIBRATION, cfgmod.ScanConfig.for_profile('airspy_mini'))
    assert list(air.scan_range) == [24., 1700.] and air.check() is None


# --- RTL cleaning only on the RTL ---------------------------------------------

CLEAN = {'clean_ripple': True, 'clean_spurs': True}
GRID_HZ = 33 * 14.4e6            # 475.2 MHz: on the spur grid of the RTL-SDR


@pytest.mark.parametrize('profile,hidden', [('rtlsdr', True), ('airspy_mini', False)])
def test_spurs_are_hidden_only_on_the_rtl(monkeypatch, profile, hidden):
    air = sim.Air(noise=0.002).tone(GRID_HZ, 0.0025)
    sc, _ = scan(monkeypatch, make(profile, processing=CLEAN), air)
    info = getattr(sc.spectrum, 'cleanup_info', None) or {}
    assert bool(info.get('spurs')) == hidden
    d = sc.spectrum.sample_data
    f, y = np.asarray(d['frequency']), np.asarray(d['dbFS'])
    peak = y[np.abs(f - GRID_HZ / 1e6) < 0.02].max() - np.median(y)
    assert (peak < 6.) == hidden, peak
    if not hidden:
        assert not info.get('ripple') and not info.get('spurs_removed')


def _noise_scan():
    f = np.arange(24., 1000., 0.025)
    rng = np.random.RandomState(1)
    y = -100. + rng.normal(0., 0.3, f.size)
    y[np.argmin(np.abs(f - 28.8))] += 15.      # a real carrier below 31 MHz
    y[np.argmin(np.abs(f - 475.2))] += 15.
    return f, y


def test_floor_calibration_without_rtl_artifacts(tmpdir):
    from wwb_scanner.receivers.profile import AIRSPY_MINI
    f, y = _noise_scan()
    meta = dict(gain=10., sample_rate=6e6)
    dongles.use('A1', profile='airspy_mini')
    ok, text = cleanup.calibrate(f, y, 24., 1.95, meta, receiver=AIRSPY_MINI)
    assert ok, text
    prof = cleanup.load_profile(cleanup.profile_path(10., 6e6))
    assert 'hf_lines' not in prof and not prof['spurs']
    assert np.all(np.asarray(prof['ripple_db']) == 0.)
    assert prof['freq'][0] == pytest.approx(24.)        # nothing cut off below 31 MHz


# --- calibration folders ------------------------------------------------------

def test_each_other_receiver_has_its_own_folder():
    root = paths.calibration_root()
    dongles.use('00000001')
    rtl_dir = paths.calibration_dir()
    assert rtl_dir == str(os.path.join(root, 'sn-00000001'))
    known = [s for s, _ in dongles.known()]
    dongles.use('A1B2', profile='airspy_mini')
    assert paths.calibration_dir() == os.path.join(root, 'airspy_mini', 'sn-A1B2')
    assert [s for s, _ in dongles.known()] == known      # not in the RTL list
    assert dongles.active() == '00000001'
    dongles.use(None, profile='airspy_mini')
    assert paths.calibration_dir() == os.path.join(root, 'airspy_mini', 'no-serial')
    dongles.use('00000001', profile='rtlsdr')
    assert paths.calibration_dir() == rtl_dir


@pytest.mark.parametrize('serial,folder', [('A1B2', 'sn-A1B2'), (None, 'no-serial')])
def test_scan_selects_the_folder_of_its_receiver(monkeypatch, serial, folder):
    scan(monkeypatch, make('airspy_mini'), sim.Air(), serial=serial)
    assert paths.calibration_dir() == os.path.join(paths.calibration_root(), 'airspy_mini', folder)
    scan(monkeypatch, make('rtlsdr'), sim.Air(), serial=serial)
    assert 'airspy_mini' not in paths.calibration_dir()
