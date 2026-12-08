"""V23, stage 6: what the scanner expects from every receiver, and the same
scan with the RTL-SDR and the Airspy Mini profiles.

Both receivers are simulators. ``sim_airspy`` is ``sim.SimAirspyReceiver``, a
model of what the Airspy backend has to do (stage 7 adds that backend to this
contract); nothing here was measured with an Airspy.
"""
import time

import numpy as np
import pytest

import sim
from wwb_scanner.receivers import as_receiver
from wwb_scanner.receivers.profile import AIRSPY_MINI, RTL_SDR
from wwb_scanner.scanner import sample_processing as sp

FC_A, FC_B = 475.0e6, 520.0e6
OFFSET = 0.4e6              # of the carrier from the tune frequency


def _rtl(**kw):
    dev = sim.FakeRtlSdr(**kw)
    rx = as_receiver(dev)
    rx.sample_rate = 2.4e6
    return rx, dev


def _airspy(**kw):
    dev = sim.FakeRtlSdr(profile=AIRSPY_MINI, streaming=True, **kw)
    return sim.SimAirspyReceiver(dev), dev


RECEIVERS = pytest.mark.parametrize('make', [_rtl, _airspy], ids=['sim_rtl', 'sim_airspy'])


def _level(x, offset_hz, fs):
    """Amplitude of the complex tone at ``offset_hz`` in ``x``."""
    t = np.arange(x.size) / fs
    return abs(np.mean(x * np.exp(-2j * np.pi * offset_hz * t)))


# --- the simulator ------------------------------------------------------------

def test_the_simulator_takes_a_profile():
    dev = sim.FakeRtlSdr(profile=AIRSPY_MINI, air=sim.Air(noise=0.01))
    assert [g / 10. for g in dev.get_gains()] == list(range(22))
    dev.gain = 10.4
    assert dev.gain == 10.
    assert dev.sample_rate == AIRSPY_MINI.default_sample_rate
    for fs in AIRSPY_MINI.sample_rates:
        dev.sample_rate = fs
    with pytest.raises(IOError):
        dev.sample_rate = 2.4e6
    codes = dev.read_samples(4096).real * 2048
    assert np.allclose(codes, np.round(codes)) and np.abs(codes - np.round(codes / 16) * 16).max() > 1
    assert codes.max() <= 2047 and codes.min() >= -2048


def test_the_simulator_without_a_profile_is_the_rtl_one():
    a = sim.FakeRtlSdr(air=sim.Air(noise=0.01))
    b = sim.FakeRtlSdr(air=sim.Air(noise=0.01), profile=RTL_SDR)
    for dev in (a, b):
        dev.sample_rate = 2.4e6
        dev.set_center_freq(FC_A)
    assert np.array_equal(a.read_samples(4096), b.read_samples(4096))
    assert a.get_gains() == b.get_gains() == sim.R828D_GAINS


def test_streaming_leaves_old_samples_after_a_retune():
    air = sim.Air(noise=0.001).tone(FC_A + OFFSET, 0.3)
    dev = sim.FakeRtlSdr(profile=AIRSPY_MINI, streaming=True, stale_samples=3000, air=air)
    fs = dev.sample_rate
    dev.set_center_freq(FC_A)
    dev.read_samples(3000)
    dev.set_center_freq(FC_B)
    first, second = dev.read_samples(1000), dev.read_samples(4000)
    assert _level(first, OFFSET, fs) > 0.25                  # still the old frequency
    assert _level(second[:2000], OFFSET, fs) > 0.25          # 2000 old samples left
    assert _level(second[2000:], OFFSET, fs) < 0.01
    assert dev.read_samples(1000).size == 1000


# --- the contract -------------------------------------------------------------

@RECEIVERS
def test_samples_are_normalised(make):
    rx, _ = make(air=sim.Air(noise=0.01).tone(FC_A + OFFSET, 1.5))
    rx.tune(FC_A)
    for n in (512, 16384, 100352):
        x = rx.read(n)
        assert x.size == n and np.iscomplexobj(x)
        assert np.abs(x.real).max() <= 1. and np.abs(x.imag).max() <= 1.
    rx2, _ = make(air=sim.Air(noise=0.01).tone(FC_A + OFFSET, 0.5))
    rx2.tune(FC_A)
    assert np.abs(rx2.read(4096)).max() <= 1.


@RECEIVERS
def test_no_old_samples_after_a_retune(make):
    rx, _ = make(air=sim.Air(noise=0.001).tone(FC_A + OFFSET, 0.3))
    fs = rx.sample_rate
    for _ in range(3):
        rx.tune(FC_A)
        assert _level(rx.read(4096), OFFSET, fs) > 0.25
        rx.tune(FC_B)
        x = rx.read(4096)
        assert max(_level(x[i:i + 512], OFFSET, fs) for i in range(0, 4096, 512)) < 0.01


@RECEIVERS
def test_clipping_by_the_level_of_the_profile(make):
    for amp, clipped in ((1.5, True), (0.5, False)):
        rx, _ = make()
        level = rx.profile.clip_level
        rx.close()
        # a level far under full scale (Airspy: float I/Q is half of the converter)
        scale = level if level < 0.5 else 1.0
        rx, _ = make(air=sim.Air(noise=0.001).tone(FC_A + OFFSET, amp * scale))
        rx.tune(FC_A)
        ratio = sp.clip_ratio(rx.read(16384), rx.profile.clip_level)
        assert (ratio > 0.1) if clipped else (ratio == 0.)


@RECEIVERS
def test_a_closed_receiver_fails_with_an_error(make):
    rx, dev = make()
    rx.tune(FC_A)
    assert rx.is_open
    rx.close()
    rx.close()                  # twice is fine
    assert not rx.is_open
    for call in (lambda: rx.tune(FC_B), lambda: rx.read(512),
                 lambda: setattr(rx, 'gain', rx.gain_steps()[0])):
        with pytest.raises(IOError):
            call()
    assert dev.closed_under_call == 0


@RECEIVERS
def test_a_hanging_read_ends_in_a_timeout(make):
    fault = sim.Fault('read_samples', 'hang', lambda n, f: n == 1, hang_s=1.0)
    rx, dev = make(faults=[fault])
    rx.tune(FC_A)
    t0 = time.monotonic()
    with pytest.raises(sp.SdrTimeout):
        sp.run_with_timeout(rx.read, 0.2, 4096)
    assert time.monotonic() - t0 < 0.9 and dev.hung_threads == 1
    for hung in list(sp._STUCK):
        hung.join(10)           # the hanging call ends: none is left for later tests
    assert not sp.stuck_usb_calls()
    assert sp.run_with_timeout(rx.read, 5.0, 4096).size == 4096


@RECEIVERS
def test_gain_steps_are_sorted_and_can_be_set(make):
    rx, _ = make()
    steps = rx.gain_steps()
    assert len(steps) > 1 and steps == sorted(steps) and len(set(steps)) == len(steps)
    assert steps[0] == rx.profile.gain_min and steps[-1] == rx.profile.gain_max
    assert rx.gain_unit == rx.profile.gain_unit
    for g in (steps[0], steps[-1]):
        rx.gain = g
        assert rx.gain == g


# --- a whole scan on both profiles --------------------------------------------

CARRIERS = ((473.0e6, 0.2), (481.3125e6, 0.05), (492.7e6, 0.01))
START, END = 470., 500.


def _scan(monkeypatch, tmpdir, profile):
    from wwb_scanner import dongles, scan_dll
    from wwb_scanner.scanner import main, sdrwrapper
    from wwb_scanner.utils import dbstore
    monkeypatch.setitem(scan_dll._cache, 'lib', None)
    monkeypatch.setattr(dbstore.DBStore, 'DB_PATH', str(tmpdir.join('db.json')))
    monkeypatch.setattr(dbstore.DBStore, 'SCAN_DB_PATH', str(tmpdir.join('scan_db.json')))
    monkeypatch.setattr(dbstore.db_store, '_db', None)
    monkeypatch.setattr(dbstore.db_store, '_scan_db', None)
    monkeypatch.setenv('HOME', str(tmpdir))
    monkeypatch.setenv('USERPROFILE', str(tmpdir))
    air = sim.Air(noise=0.002)
    for f, a in CARRIERS:
        air.tone(f, a)
    made = []

    def factory(serial_number=None, device_index=None):
        if profile is RTL_SDR:
            made.append(sim.FakeRtlSdr(air=air))
        else:
            made.append(sim.SimAirspyReceiver(
                sim.FakeRtlSdr(profile=profile, streaming=True, air=air)))
        return made[-1]
    monkeypatch.setattr(sdrwrapper, 'RtlSdr' if profile is RTL_SDR else 'Airspy', factory)
    dongles.reset()
    # the window is set for 2.4 MS/s (96): 240 at 6 MS/s, bins of 25 kHz on both
    conf = sim.make_config(START, END, fs=2.4e6 if profile is RTL_SDR else 6e6)
    if profile is not RTL_SDR:
        conf['device'] = {'profile': profile.key, 'gain': profile.default_gain}
    sc = main.Scanner(config=conf)
    try:
        sc.run_scan()
    finally:
        dongles.reset()
    assert sc.error is None, sc.error
    assert sc.window_size == (96 if profile is RTL_SDR else 240)
    f, y = sim.spectrum_arrays(sc)
    return f, y, made[-1]


def test_the_same_scan_with_both_profiles(monkeypatch, tmpdir):
    results = {}
    for profile in (RTL_SDR, AIRSPY_MINI):
        f, y, dev = _scan(monkeypatch, tmpdir.mkdir(profile.key), profile)
        # the 25 kHz grid: no holes, no point twice
        assert np.allclose(np.diff(f), 0.025, atol=1e-6)
        assert f[0] <= START + 0.05 and f[-1] >= END - 0.05
        assert np.all(np.isfinite(y))
        results[profile.key] = (f, y)
    assert dev.discarded and set(dev.discarded) == {AIRSPY_MINI.settle_samples}
    for carrier, _ in CARRIERS:
        peaks = {}
        for key, (f, y) in results.items():
            near = np.abs(f - carrier / 1e6) <= 0.05
            peaks[key] = y[near].max()
            assert peaks[key] - np.median(y) > 20., (key, carrier)
        assert abs(peaks['rtlsdr'] - peaks['airspy_mini']) <= 1.0, (carrier, peaks)
        # and nowhere else: old samples would show a carrier in a later tile
    for key, (f, y) in results.items():
        away = np.ones(f.size, dtype=bool)
        for carrier, _ in CARRIERS:
            away &= np.abs(f - carrier / 1e6) > 0.2
        assert y[away].max() - np.median(y) < 10., key
