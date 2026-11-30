"""V23: a gain is written with its unit - dB for the RTL-SDR (texts as before),
a gain index for the Airspy Mini (no device used)."""
import numpy as np
import pytest

from profile_scan import home_fixture
from wwb_scanner import dongles, service
from wwb_scanner.receivers.profile import AIRSPY_MINI, RTL_SDR
from wwb_scanner.scanner import cleanup, config

__all__ = ['home_fixture']
pytestmark = pytest.mark.usefixtures('home')


def test_the_profile_writes_its_gain():
    assert RTL_SDR.gain_text(33.8) == '33.8 dB'
    assert AIRSPY_MINI.gain_text(10.0) == 'index 10'


def base(profile=None, gain=33.8):
    conf = config.ScanConfig()
    conf.device.gain = gain
    if profile:
        conf.device.profile = profile
        conf.sampling.sample_rate = 6e6
    return conf


def test_name_of_a_floor_calibration():
    name = service.prepare(service.FLOOR_CALIBRATION, base())[1]
    assert name == 'Calibration without antenna, gain 33.8 dB'
    name = service.prepare(service.FLOOR_CALIBRATION, base('airspy_mini', 10.0))[1]
    assert name == 'Calibration without antenna, gain index 10'


def test_texts_about_a_missing_calibration():
    why = cleanup.find_profile(33.8, 2.4e6)[1]
    assert why == 'no calibration for gain 33.8 dB (Scan settings > Calibrate dongle)'
    assert cleanup.status_text(33.8, 2.4e6).startswith('Not calibrated for gain 33.8 dB:')
    dongles.use('35AC63DC2B1A5A9F', profile='airspy_mini')
    why = cleanup.find_profile(10, 6e6)[1]
    assert why == 'no calibration for gain index 10 (Scan settings > Calibrate dongle)'
    assert cleanup.status_text(10, 6e6).startswith('Not calibrated for gain index 10:')


def test_texts_of_a_saved_calibration():
    dongles.use('35AC63DC2B1A5A9F', profile='airspy_mini')
    f = 24. + 0.025 * np.arange(20000)
    y = -100. + 0.3 * np.random.RandomState(3).randn(f.size)
    meta = {'gain': 10., 'sample_rate': 6e6, 'created': '2026-11-30 09:00:00'}
    ok, text = cleanup.calibrate(f, y, 24., 1.95, meta, receiver=AIRSPY_MINI)
    assert ok, text
    assert text.startswith('Calibration saved (gain index 10): floor -'), text
    text = cleanup.status_text(10, 6e6)
    assert 'at gain index 10: floor -' in text and ' dB, ' in text, text
    prof = cleanup.find_profile(10, 6e6)[0]
    why = cleanup.profile_matches(prof, gain=12, sample_rate=6e6)
    assert why == 'calibration was made at gain index 10, the scan uses index 12'
    why = cleanup.profile_matches({'meta': {'gain': 20.7}}, gain=33.8)
    assert why == 'calibration was made at gain 20.7 dB, the scan uses 33.8 dB'
