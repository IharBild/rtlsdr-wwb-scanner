"""V23.2, plan 4.3: a peak that one tile shows and the other tiles that cover the same frequency
do not (OVERLAP_DB lower) is marked as a probable artefact of that tile (mixer image, LO spur).
Only marks: the scan data stay as measured. Off by default (processing key ``mark_overlaps``)."""
from types import SimpleNamespace

import numpy as np
import pytest

import sim
from wwb_scanner.scanner import config as scan_config
from wwb_scanner.scanner import sample_processing as sp

BIN = 0.025


def _tile(center_mhz, level_db, bump=None, nbins=61):
    """A tile of ``nbins`` bins on the 25 kHz grid around its centre; ``bump`` = (MHz, dB)."""
    f = np.round((center_mhz + (np.arange(nbins) - nbins // 2) * BIN) / BIN) * BIN
    y = np.full(nbins, float(level_db))
    if bump is not None:
        y[int(np.argmin(np.abs(f - bump[0])))] = bump[1]
    return SimpleNamespace(center_frequency=center_mhz * 1e6, frequencies=f,
                           powers=10 ** (y / 10.), neighbour=False, powers_low=None, gain_drop=0.)


def _coll(*tiles):
    return SimpleNamespace(sample_sets={i: t for i, t in enumerate(tiles)})


def _marks(coll):
    return sp.SampleCollection.find_overlap_inconsistencies(coll)


def test_a_peak_in_one_tile_only_is_marked():
    a = _tile(600.0, -80., bump=(600.5, -50.))
    b = _tile(600.775, -80.)
    marks = _marks(_coll(a, b))
    assert len(marks) == 1
    assert marks[0]['f'] == pytest.approx(600.5, abs=1e-6)
    assert marks[0]['delta'] >= sp.OVERLAP_DB


def test_a_real_signal_in_every_tile_is_not_marked():
    a = _tile(600.0, -80., bump=(600.5, -50.))
    b = _tile(600.775, -80., bump=(600.5, -50.5))
    assert _marks(_coll(a, b)) == []


def test_a_difference_below_the_limit_is_not_marked():
    a = _tile(600.0, -80., bump=(600.5, -50.))
    b = _tile(600.775, -80., bump=(600.5, -50. - sp.OVERLAP_DB + 2))
    assert _marks(_coll(a, b)) == []


def test_a_frequency_seen_by_one_tile_only_is_never_marked():
    a = _tile(600.0, -80., bump=(599.8, -50.))      # outside the other tile
    b = _tile(600.775, -80.)
    assert _marks(_coll(a, b)) == []


def test_a_flat_floor_gives_no_marks():
    assert _marks(_coll(_tile(600.0, -80.), _tile(600.775, -80.), _tile(601.55, -79.))) == []


def test_low_gain_and_neighbour_readings_are_left_out():
    a = _tile(600.0, -80., bump=(600.5, -50.))
    a.gain_drop = 10.
    assert _marks(_coll(a, _tile(600.775, -80.))) == []


def test_the_switch_is_off_by_default():
    assert scan_config.ProcessingConfig().get('mark_overlaps') is False


def _scan(monkeypatch, tmpdir, on):
    air = sim.Air(noise=0.03)
    air.tone(600.4e6, 0.05)
    return sim.run_scan(monkeypatch, tmpdir, 599.0, 602.0, sdr_kwargs={'air': air},
                        clean={'mark_overlaps': on})


def test_a_steady_carrier_is_not_marked_in_a_simulated_scan(monkeypatch, tmpdir):
    scanner, _sdr, _t = _scan(monkeypatch, tmpdir, True)
    assert getattr(scanner.sample_collection, 'overlap_marks', None) == []


def test_off_means_no_marks_and_the_same_data(monkeypatch, tmpdir):
    s_off, _a, _b = _scan(monkeypatch, tmpdir, False)
    f0, y0 = sim.spectrum_arrays(s_off)
    s_on, _a, _b = _scan(monkeypatch, tmpdir, True)
    f1, y1 = sim.spectrum_arrays(s_on)
    assert getattr(s_off.sample_collection, 'overlap_marks', []) == []
    assert np.array_equal(f0, f1) and np.allclose(y0, y1, atol=0.5)


class _SpurAir(sim.Air):
    """An artefact tied to the tile, like an LO spur or a mixer image: a tone at a fixed offset
    from the centre the dongle is tuned to (at another RF frequency in every tile)."""
    def __init__(self, offset_hz, amp, **kw):
        sim.Air.__init__(self, **kw)
        self.offset_hz, self.amp = offset_hz, amp

    def iq(self, fc, fs, n, seed):
        x = sim.Air.iq(self, fc, fs, n, seed)
        t = np.arange(n) / fs
        return x + self.amp * np.exp(1j * 2 * np.pi * self.offset_hz * t)


def _spur_scan(monkeypatch, tmpdir, start, on=True):
    air = _SpurAir(0.3e6, 0.05, noise=0.03)
    air.tone(600.4e6, 0.05)                       # a real signal, in every tile that covers it
    return sim.run_scan(monkeypatch, tmpdir, start, start + 3.0, sdr_kwargs={'air': air},
                        clean={'mark_overlaps': on})


def test_a_spur_tied_to_the_tile_is_marked_and_the_real_signal_is_not(monkeypatch, tmpdir):
    scanner, _s, _t = _spur_scan(monkeypatch, tmpdir, 599.0)
    marks = scanner.sample_collection.overlap_marks
    assert marks, 'the spur of every tile is seen by that tile only'
    assert all(abs(m['f'] - 600.4) > 0.05 for m in marks)
    assert scanner.spectrum.overlap_marks == marks
    assert 'seen by one tile only' in scanner.sample_collection.overload_note


def test_the_marks_move_when_the_grid_of_tiles_moves(monkeypatch, tmpdir):
    a, _s, _t = _spur_scan(monkeypatch, tmpdir, 599.0)
    b, _s, _t = _spur_scan(monkeypatch, tmpdir, 599.0 + 0.3875)      # half a step
    fa = sorted(round(m['f'], 3) for m in a.sample_collection.overlap_marks)
    fb = sorted(round(m['f'], 3) for m in b.sample_collection.overlap_marks)
    assert fa and fb
    assert not set(fa) & set(fb), 'a mark that stays put is an RF line, not the artefact of a tile'


def test_marking_does_not_change_the_scan(monkeypatch, tmpdir):
    on, _s, _t = _spur_scan(monkeypatch, tmpdir, 599.0, on=True)
    off, _s, _t = _spur_scan(monkeypatch, tmpdir, 599.0, on=False)
    f1, y1 = sim.spectrum_arrays(on)
    f0, y0 = sim.spectrum_arrays(off)
    assert np.array_equal(f0, f1) and np.allclose(y0, y1, atol=0.5)
    assert getattr(off.sample_collection, 'overlap_marks', []) == []


def test_a_burst_that_one_tile_caught_is_marked_too(monkeypatch, tmpdir):
    """The known limit (why the switch is off): a packet source that was on during one tile only
    looks the same as an artefact of that tile."""
    class BurstAir(sim.Air):
        def iq(self, fc, fs, n, seed):
            x = sim.Air.iq(self, fc, fs, n, seed)
            if abs(fc - 599.775e6) < 1e3:
                t = np.arange(n) / fs
                x = x + 0.05 * np.exp(1j * 2 * np.pi * (600.2e6 - fc) * t)
            return x
    scanner, _s, _t = sim.run_scan(monkeypatch, tmpdir, 599.0, 602.0,
                                   sdr_kwargs={'air': BurstAir(noise=0.03)},
                                   clean={'mark_overlaps': True})
    assert any(abs(m['f'] - 600.2) < 0.05 for m in scanner.sample_collection.overlap_marks)
