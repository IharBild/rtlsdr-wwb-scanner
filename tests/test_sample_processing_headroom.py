"""V23.5 (expert review DSP-9): the scan says when the input has little headroom. The old warning needs
clipping of the output samples; an input that sits at 70-99 % of full scale does not clip, but the ADC and
the mixer are near their limit and make products. Per tile: RMS in dBFS and the share of samples above
0.7 of full scale. Only a note (log and status line): the levels of the scan are not changed."""
from types import SimpleNamespace

import numpy as np
import pytest

import sim
from wwb_scanner.scanner import sample_processing as sp


def _iq(amp, n=20000, seed=1):
    t = np.arange(n)
    x = amp * np.exp(2j * np.pi * 0.01 * t)
    return x + 0.001 * (np.random.RandomState(seed).randn(n) + 1j * np.random.RandomState(seed + 1).randn(n))


def test_headroom_of_a_quiet_input():
    rms, high = sp.headroom(_iq(0.05))
    assert rms == pytest.approx(20 * np.log10(0.05), abs=0.1)        # RMS of a complex tone = its amplitude
    assert high == 0.


def test_headroom_of_a_loud_input_without_clipping():
    iq = _iq(0.9)
    assert sp.clip_ratio(iq) == 0.                                    # no clipping ...
    rms, high = sp.headroom(iq)
    assert high > 0.2 and rms == pytest.approx(20 * np.log10(0.9), abs=0.1)     # ... but little headroom


def test_headroom_of_nothing():
    assert sp.headroom(np.array([])) == (None, 0.)


def _coll(*tiles):
    return SimpleNamespace(sample_sets={i: t for i, t in enumerate(tiles)})


def _tile(high, clip=0., first=None, low=None, neighbour=False):
    return SimpleNamespace(high_ratio=high, rms_dbfs=-8., clip_ratio=clip, clip_ratio_first=first,
                           powers_low=low, neighbour=neighbour)


def test_note_counts_tiles_with_little_headroom_only():
    coll = _coll(_tile(0.0), _tile(sp.HEADROOM_RATIO * 2), _tile(sp.HEADROOM_RATIO * 3),
                 _tile(0.5, clip=0.5),                  # clipped: has its own warning
                 _tile(0.5, first=0.5, low=object()))   # read again with less gain: has its own note
    note = sp.SampleCollection._headroom_note(coll)
    assert note.startswith('2 tile(s)') and 'little headroom' in note


def test_no_note_when_all_have_room():
    assert sp.SampleCollection._headroom_note(_coll(_tile(0.0), _tile(sp.HEADROOM_RATIO / 2))) == ''
    assert sp.SampleCollection._headroom_note(_coll()) == ''
    assert sp.SampleCollection._headroom_note(_coll(SimpleNamespace())) == ''    # tiles of an old scan


def test_a_loud_but_not_clipping_signal_gets_the_note(monkeypatch, tmpdir, caplog):
    import logging
    caplog.set_level(logging.INFO)
    air = sim.Air(noise=0.01, seed=3)
    air.tone(530.0e6, 0.9)
    scanner, _, _ = sim.run_scan(monkeypatch, tmpdir, 520, 540, gain=29.7, auto_gain=True,
                                 clean={'clean_ripple': True}, sdr_kwargs={'air': air})
    coll = scanner.sample_collection
    loud = [s for s in coll.sample_sets.values() if s.high_ratio >= sp.HEADROOM_RATIO]
    assert loud and all(s.clip_ratio < sp.OVERLOAD_RATIO for s in loud)
    assert 'little headroom' in coll.overload_note
    assert any('little headroom' in r.getMessage() for r in caplog.records)


def test_a_quiet_scan_has_no_headroom_note(monkeypatch, tmpdir):
    air = sim.Air(noise=0.01, seed=3)
    air.tone(530.0e6, 0.05)
    scanner, _, _ = sim.run_scan(monkeypatch, tmpdir, 520, 540, gain=29.7, auto_gain=True,
                                 clean={'clean_ripple': True}, sdr_kwargs={'air': air})
    assert 'headroom' not in scanner.sample_collection.overload_note
