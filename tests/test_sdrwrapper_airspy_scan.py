"""V23, stage 7: a scan with the Airspy profile opens the Airspy backend
(here on a stand-in for libairspy; no Airspy was used)."""
import logging
import os

import numpy as np
import pytest

import sim
from fake_airspy import SERIAL, FakeAirspyLib
from profile_scan import home_fixture, make
from wwb_scanner import dongles
from wwb_scanner.receivers import airspy
from wwb_scanner.scanner import main, sdrwrapper

__all__ = ['home_fixture']
pytestmark = pytest.mark.usefixtures('home')

CARRIER = 475.0e6


class Backend(object):
    """Stands for the AirspyReceiver class, on the stand-in library."""
    def __init__(self, lib):
        self.lib = lib
        self.made = []

    def __call__(self, serial_number=None, device_index=None):
        self.made.append(airspy.AirspyReceiver(serial_number, device_index, lib=self.lib))
        return self.made[-1]

    def get_device_serial_addresses(self):
        return airspy.serial_numbers(self.lib)


def no_rtl(*args, **kwargs):
    raise AssertionError('an RTL-SDR was opened for the settings of an Airspy')


def run(monkeypatch, lib, hi=480., **kw):
    backend = Backend(lib)
    monkeypatch.setattr(sdrwrapper, 'Airspy', backend)
    monkeypatch.setattr(sdrwrapper, 'RtlSdr', no_rtl)
    conf = make('airspy_mini', 470., hi, sampling={'sample_rate': 6.0e6}, **kw)
    sc = main.Scanner(config=conf, history=None)
    sc.run_scan()
    return sc, backend


def air():
    return sim.Air(noise=0.002).tone(CARRIER, 0.05)


def test_a_scan_with_the_airspy_profile(monkeypatch):
    lib = FakeAirspyLib(air=air())
    sc, backend = run(monkeypatch, lib)
    assert sc.error is None, sc.error
    f, y = sim.spectrum_arrays(sc)
    assert np.allclose(np.diff(f), 0.025, atol=2e-6) and np.isfinite(y).all()
    assert abs(f[y.argmax()] - CARRIER / 1e6) <= 0.026 and y.max() - np.median(y) > 20.
    away = np.abs(f - CARRIER / 1e6) > 0.2
    assert y[away].max() - np.median(y) < 10.
    assert lib.open_handles == 0 and not lib.streaming
    assert ('airspy_set_sensitivity_gain', 15) in lib.calls
    assert dongles.calibration_dir().endswith(
        os.path.join('airspy_mini', 'sn-%016X' % SERIAL))
    assert sc.spectrum.receiver_info['device_key'] == 'airspy_mini'
    assert sc.sdr_wrapper.serial == '%016X' % SERIAL


class LosesSamples(FakeAirspyLib):
    """The first three buffers of the tile near 480 MHz report lost samples (by the frequency, not by the
    number of the buffer: the buffers go by the clock, and all three could fall between two reads - T-2)."""
    left = 3

    def push(self, samples, dropped=0):
        lose = self.left > 0 and abs(self.fc - 480e6) < 2.5e6
        self.left -= lose
        return super(LosesSamples, self).push(samples, dropped=65536 if lose else 0)


def test_lost_samples_read_the_tile_again(monkeypatch, caplog):
    lib = LosesSamples(air=air())
    with caplog.at_level(logging.WARNING):
        sc, _ = run(monkeypatch, lib, hi=500.)  # long enough to reach buffer 30
    assert sc.error is None, sc.error
    f, y = sim.spectrum_arrays(sc)
    assert np.allclose(np.diff(f), 0.025, atol=2e-6) and np.isfinite(y).all()
    lost = [r for r in caplog.records if 'samples were lost' in r.getMessage()]
    assert lost and all(r.levelno == logging.WARNING for r in lost)
    assert '65536' in lost[0].getMessage()


def test_a_tile_that_always_loses_samples_is_missing(monkeypatch):
    class Always(FakeAirspyLib):
        def push(self, samples, dropped=0):
            return super(Always, self).push(samples, dropped=7 if abs(self.fc - 474e6) < 1e6 else 0)
    sc, _ = run(monkeypatch, Always(air=air()))
    missing = sc.sample_collection.missing_tiles
    assert missing and len(missing) < len(sc.sample_collection.sample_sets)


def test_without_the_library_the_message_says_so(monkeypatch, tmpdir):
    monkeypatch.setenv('WWB_AIRSPY_LIB', str(tmpdir.join('nothing.so')))
    monkeypatch.setattr(sdrwrapper, 'Airspy', None)
    monkeypatch.setattr(sdrwrapper, 'RtlSdr', no_rtl)
    sc = main.Scanner(config=make('airspy_mini'), history=None)
    sc.run_scan()
    assert sc.error is not None and 'libairspy' in str(sc.error)


def test_the_rtl_does_not_touch_the_airspy_library(monkeypatch):
    def boom(*args, **kwargs):
        raise AssertionError('Airspy opened')
    monkeypatch.setattr(sdrwrapper, 'Airspy', boom)
    monkeypatch.setattr(airspy, 'load_library', boom)
    monkeypatch.setattr(sdrwrapper, 'RtlSdr',
                        lambda serial_number=None, device_index=None: sim.FakeRtlSdr(air=air()))
    sc = main.Scanner(config=make('rtlsdr', 470., 474.), history=None)
    sc.run_scan()
    assert sc.error is None, sc.error


def test_dongles_name_the_driver():
    assert dongles.driver_of(None) == 'rtlsdr' and dongles.driver_of('rtlsdr') == 'rtlsdr'
    assert dongles.driver_of('airspy_mini') == 'airspy'


def test_own_lines_are_marked_in_the_scan_and_not_removed(monkeypatch):
    lib = FakeAirspyLib(air=sim.Air(noise=0.002).tone(480.0e6, 0.02))
    sc, _ = run(monkeypatch, lib, hi=486.)
    assert sc.error is None, sc.error
    f, y = sim.spectrum_arrays(sc)
    i = np.abs(f - 480.0).argmin()
    assert y[i] - np.median(y) > 10.                      # still in the data
    marked = [round(m[0], 3) for m in sc.spectrum.cleanup_info['own_lines']]
    assert marked == [480.0]
