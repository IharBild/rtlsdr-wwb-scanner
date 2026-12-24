"""V23, stage 4: IQ scale, clipping and gain by the receiver profile.

A receiver without ``supports_gain_remeasure`` (Airspy Mini) with "Overload:
re-measure" off keeps a clipped tile as measured and flags it; with it on only the
tile itself is read again (test_airspy_reread_clipped.py), nothing else of the
RTL-SDR reading with a second gain. Its scans here run on the RTL-SDR simulator: only what the
program does is tested, not an Airspy, and whether its overload can be
detected this way is not known (TODO-HW).
"""
import numpy as np
import pytest

import sim
from profile_scan import STRONG_HZ, home_fixture, make, scan
from wwb_scanner import service
from wwb_scanner.receivers import Receiver, as_receiver
from wwb_scanner.scanner import config as cfgmod
from wwb_scanner.scanner import sample_processing as sp

__all__ = ['home_fixture']          # the fixture 'home' of profile_scan
pytestmark = pytest.mark.usefixtures('home')


def strong_air():
    return sim.Air(noise=0.01).tone(STRONG_HZ, 1.5)      # clips the ADC


# --- IQ scale, clipping, gain interface --------------------------------------

def test_clip_ratio_levels():
    codes8 = np.array([255, 254, 0, 128]) / 127.5 - 1            # pyrtlsdr scaling
    assert sp.clip_ratio(codes8 + 0j) == 0.5
    codes12 = np.array([2047, 2045, -2048, 0]) / 2048.
    assert sp.clip_ratio(codes12 + 0j, 0.999) == 0.5
    near = np.array([0.997, 0.5j])
    assert sp.clip_ratio(near) == 0.5 and sp.clip_ratio(near, 0.999) == 0.
    assert sp.clip_ratio(1j * near, level=None) == 0.5
    assert sp.clip_ratio(np.zeros(0, complex), 0.999) == 0.


def test_read_gives_n_samples_with_full_scale_one():
    rx = as_receiver(sim.FakeRtlSdr(air=strong_air()))
    rx.tune(STRONG_HZ - 0.2e6)
    for n in (512, 16384, 81920):
        x = rx.read(n)
        assert x.size == n and np.iscomplexobj(x)
        assert np.abs(x.real).max() <= 1. and np.abs(x.imag).max() <= 1.


def test_gain_interface():
    rx = as_receiver(sim.FakeRtlSdr())
    assert rx.gain_unit == 'dB'
    assert rx.gain_steps() == sorted(rx.gains()) and rx.gain_steps()[0] == 0.
    assert Receiver().gain_unit == 'dB'

    class Rx(Receiver):
        def gains(self):
            return [3., 1., 2.]
    assert Rx().gain_steps() == [1., 2., 3.]


# --- no second gain -----------------------------------------------------------

ALL_ON = dict(auto_gain=True, verify_peaks=True, band_gain=True)


def test_clipped_tiles_are_kept_and_flagged(monkeypatch, caplog):
    conf = make('airspy_mini', sampling=dict(ALL_ON, auto_gain=False, verify_peaks=False), processing={'clean_images': True})
    sc, dev = scan(monkeypatch, conf, strong_air())
    coll = sc.sample_collection
    flagged = [s for s in coll.sample_sets.values() if s.overload]
    assert flagged and all(s.clip_ratio >= sp.OVERLOAD_RATIO for s in flagged)
    assert all(s.powers_low is None and s.gain_drop == 0. and not s.neighbour
               for s in coll.sample_sets.values())
    assert set(dev.gains_set) <= {10.}                  # the gain is never lowered
    assert sc.gain_plan is None                         # no gain per band
    assert not getattr(coll, 'neighbours', None) and not coll.images
    assert not getattr(coll, 'peak_checks', None)
    assert coll.overload_warn is True
    assert '%d tile(s) overloaded' % len(flagged) in coll.overload_note
    assert 'kept as measured' in coll.overload_note
    lo, hi, ratio = coll.overload[0]
    assert lo <= STRONG_HZ / 1e6 <= hi and ratio >= sp.OVERLOAD_RATIO
    done = [r.getMessage() for r in caplog.records if r.getMessage().startswith('Scan ')
            and ' done in ' in r.getMessage()]
    assert done and 'tile(s) overloaded' in done[-1]


def test_a_quiet_scan_says_nothing(monkeypatch):
    sc, _ = scan(monkeypatch, make('airspy_mini', sampling=ALL_ON), sim.Air(noise=0.01))
    coll = sc.sample_collection
    assert not any(s.overload for s in coll.sample_sets.values())
    assert coll.overload_note == '' and coll.overload_warn is False


def test_rtl_still_reads_a_clipped_tile_again(monkeypatch):
    sc, dev = scan(monkeypatch, make('rtlsdr', sampling=dict(auto_gain=True)), strong_air())
    coll = sc.sample_collection
    assert min(dev.gains_set) < 33.8
    assert not any(s.overload for s in coll.sample_sets.values())


def test_gain_step_calibration_is_refused():
    conf = cfgmod.ScanConfig.for_profile('airspy_mini')
    conf.gain_calibration = True
    why = conf.check()
    assert why and 'gain step calibration' in why and 'Airspy Mini' in why
    rtl = cfgmod.ScanConfig()
    rtl.gain_calibration = True
    assert rtl.check() is None
    why = service.start_problem(cfgmod.ScanConfig.for_profile('airspy_mini'),
                                service.GAIN_CALIBRATION)
    assert 'gain step calibration' in why
    assert service.start_problem(cfgmod.ScanConfig(), service.GAIN_CALIBRATION) == ''
