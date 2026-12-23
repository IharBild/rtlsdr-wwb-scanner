"""V23 stage 8c, item 4: a receiver ten times faster than the RTL-SDR (a test
profile, no device) needs no change of the core."""
import dataclasses
import sys
import threading
import tracemalloc

import numpy as np
import pytest

import sim
from profile_scan import home_fixture
from wwb_scanner import dongles
from wwb_scanner.receivers import profile as profiles
from wwb_scanner.scanner import dsp, main, sample_processing as sp, sdrwrapper

__all__ = ['home_fixture']
pytestmark = [pytest.mark.slow, pytest.mark.usefixtures('home')]

FS = 24.0e6
SIM_FAST = dataclasses.replace(
    profiles.AIRSPY_MINI, has_dc_spike=True, key='sim_fast', name='Fast simulator', bits=16, sample_rates=(24000000,),
    default_sample_rate=FS, settle_samples=4096, sample_format='f32')
TILE_SAMPLES = 819200           # the segments of the factory tile (1705) with a window of 960
# Peak of process_samples of one such tile with the engine reference, measured on
# 30.11.2026 (docs/reports/stage-8c.md): Linux, Python 3.13 and 3.11, numpy 2.5:
# 52.4 MB; Windows (GitHub CI, Python 3.13): 65.5 MB. NumPy on Windows does not
# reuse a temporary array in "a*a + b*b" of psd.welch, which is one more real
# array of the tile (13.1 MB); the same number on Linux with the reuse prevented.
REFERENCE_PEAK_BYTES = 65490000 if sys.platform == 'win32' else 52420000
CARRIER = 505.0e6


@pytest.fixture
def fast(monkeypatch):
    monkeypatch.setitem(profiles.PROFILES, SIM_FAST.key, SIM_FAST)
    monkeypatch.setitem(dongles.DRIVERS, SIM_FAST.key, 'airspy')
    made = []

    def factory(serial_number=None, device_index=None):
        dev = sim.FakeRtlSdr(air=sim.Air(noise=0.002).tone(CARRIER, 0.05), profile=SIM_FAST)
        made.append(sim.SimAirspyReceiver(dev))
        return made[-1]
    monkeypatch.setattr(sdrwrapper, 'Airspy', factory)
    return made


def config(start, end, pipeline=True):
    conf = sim.make_config(start, end, fs=FS)
    conf['device'] = {'profile': SIM_FAST.key, 'gain': 10}
    conf['processing']['pipeline'] = pipeline
    return conf


def scan(monkeypatch, conf):
    order = []
    real = sp.SampleCollection.on_sample_set_processed

    def insert(coll, ss):
        real(coll, ss)
        order.append((ss.center_frequency, threading.current_thread().name, ss.raw))
    monkeypatch.setattr(sp.SampleCollection, 'on_sample_set_processed', insert)
    sc = main.Scanner(config=conf, history=None)
    sc.run_scan()
    assert sc.error is None, sc.error
    return sc, order


def test_window_tiles_and_order(monkeypatch, fast):
    sc, order = scan(monkeypatch, config(470., 550.))
    assert sc.window_size == 960 == round(FS / 25e3)
    assert sc.tile_shape() == (1, TILE_SAMPLES)
    assert abs(sc.step_size - 7.8) < 1e-9                   # 0.325 x 24 MS/s
    centres = [470e6 + k * 7.8e6 for k in range(int((550 - 470) // 7.8) + 1)]
    assert len(centres) == 11
    assert [c for c, _, _ in order] == centres              # the pipeline keeps the order
    assert any(name.startswith('wwb-tile-processing') for _, name, _ in order)
    f, y = sim.spectrum_arrays(sc)
    assert np.allclose(np.diff(f), 0.025, atol=2e-6) and np.isfinite(y).all()
    assert abs(f[y.argmax()] - CARRIER / 1e6) <= 0.026
    assert sum(fast[0].discarded) == 4096 * 11


def test_the_pipeline_changes_no_number(monkeypatch, fast):
    a, _ = scan(monkeypatch, config(470., 500., pipeline=False))
    b, _ = scan(monkeypatch, config(470., 500., pipeline=True))
    for x, y in zip(sim.spectrum_arrays(a), sim.spectrum_arrays(b)):
        assert np.array_equal(x, y)


def tile_peak(engine):
    conf = config(470., 480.)
    conf['processing']['backend'] = engine
    sc = main.Scanner(config=conf, history=None)
    with sc.sdr_wrapper:
        _ = sc.step_size
        coll = sp.SampleCollection(scanner=sc)
        ss = sp.SampleSet(scanner=sc, collection=coll, center_frequency=505e6)
        coll.scanner = type('S', (), {'on_sample_set_processed': lambda self, s: None})()
        rng = np.random.RandomState(1)
        tile = ((rng.randn(TILE_SAMPLES) + 1j * rng.randn(TILE_SAMPLES)) * 0.03).reshape(1, -1)
        raw = dsp.get_backend(engine).iq_to_complex(tile)
        dsp._made.clear()
        tracemalloc.start()
        try:
            ss.raw = raw
            before = tracemalloc.get_traced_memory()[0]
            ss.process_samples()
            return tracemalloc.get_traced_memory()[1] - before
        finally:
            tracemalloc.stop()


def test_memory_of_a_tile(fast):
    # a loose limit, not a hard one (owner, 22.12.2026): whether numpy reuses a temporary array
    # depends on the build of Python (52 or 65 MB for the same code); this catches a doubling
    assert tile_peak('reference') <= 100e6
    assert tile_peak('opt64') <= REFERENCE_PEAK_BYTES
