"""V22.14, block 2: an export must never show "free" what is occupied or was
not measured (audits AUD23-01, AUD23-02, AUD23-03, FMT-04, qp-01, RF-01)."""
import logging

import numpy as np
import pytest

import sim
from wwb_scanner.file_handlers import exporters as E
from wwb_scanner.scan_objects.spectrum import Spectrum
from wwb_scanner.scanner import sample_processing as SP


def _spectrum(f_mhz, db):
    sp = Spectrum()
    sp.name = 'scan'
    sp.add_sample_set(frequency=np.asarray(f_mhz, float), dbFS=np.asarray(db, float),
                      force_lower_freq=True)
    return sp


@pytest.mark.parametrize('fs,window', [(2.4e6, 96), (2.56e6, 102), (2.4e6, 192), (2.4e6, 256),
                                       (2.4e6, 512), (2.4e6, 1024), (2.56e6, 96)])
def test_narrow_carrier_keeps_its_level_in_every_export_grid(fs, window):
    step = fs / window / 1e6
    f = 500 + np.arange(int(6 / step)) * step
    for pos in (101, 102, 103, 150):
        y = np.full(f.size, -110.)
        y[pos] = -50.
        for grid, values in (E.wwb_grid(_spectrum(f, y)), E.wwb_points(_spectrum(f, y))[:2]):
            assert values.max() == -50., (window, pos)
            near = grid[np.argmax(values)] / 1000.
            assert abs(near - f[pos]) <= 0.0126 + 0.0005


def test_a_regular_2560_scan_has_no_false_gaps():
    step = 2.56e6 / 102 / 1e6                    # 25.098 kHz: some cells hold no point
    f = 500 + np.arange(3000) * step
    grid, values = E.wwb_grid(_spectrum(f, np.full(f.size, -105.)))
    assert np.all(values == -105.) and np.all(np.diff(grid) == 25)
    g2, v2 = E.wwb_grid(_spectrum(f, np.full(f.size, -105.)), gaps='drop')
    assert g2.size == grid.size


@pytest.mark.parametrize('gap_khz', [100, 175, 200, 225, 1000])
def test_a_hole_is_no_data_not_interpolated(gap_khz):
    f1 = np.arange(500000, 500500 + 1, 25)
    f2 = np.arange(500500 + gap_khz, 501500 + gap_khz, 25)
    f = np.r_[f1, f2] / 1000.
    grid, values = E.wwb_grid(_spectrum(f, np.full(f.size, -80.)))
    inside = (grid > 500500) & (grid < 500500 + gap_khz)
    assert inside.sum() == gap_khz // 25 - 1
    assert np.all(values[inside] == E.NO_DATA_DB)
    assert np.all(values[~inside] == -80.)
    kept = E.wwb_grid(_spectrum(f, np.full(f.size, -80.)), gaps='drop')[0]
    assert not np.intersect1d(kept, grid[inside]).size


def test_gap_edges_are_not_measured():
    f = np.r_[np.arange(499000, 500001, 25), np.arange(600000, 601001, 25)] / 1000.
    grid, values = E.wwb_grid(_spectrum(f, np.full(f.size, -80.)))
    for khz in (500025, 599975):
        assert values[grid == khz][0] == E.NO_DATA_DB
    for khz in (500000, 600000):
        assert values[grid == khz][0] == -80.


def test_dense_scan_with_a_hole():
    step = 2.4 / 1024
    f = 500 + np.arange(2000) * step
    f = f[(f < 501.5) | (f > 501.7)]
    grid, values = E.wwb_grid(_spectrum(f, np.full(f.size, -90.)))
    hole = (grid > 501520) & (grid < 501680)
    assert hole.any() and np.all(values[hole] == E.NO_DATA_DB)


def test_points_without_data_are_not_a_level():
    f = np.arange(500000, 502001, 25) / 1000.
    y = np.full(f.size, -80.)
    y[20:23] = np.nan
    grid, values = E.wwb_grid(_spectrum(f, y))
    assert np.all(values[20:23] == E.NO_DATA_DB) and np.all(values[23:] == -80.)


def test_wsm_writes_a_gap_as_occupied_and_says_so(caplog):
    f = np.r_[np.arange(626000, 627001, 25), np.arange(627200, 628001, 25)] / 1000.
    sp = _spectrum(f, np.full(f.size, -100.))
    grid, lv, floor = E.wsm_levels(sp)
    gap = (grid > 627000) & (grid < 627200)
    assert gap.sum() == 7 and np.all(lv[gap] == 48) and np.all(lv[~gap] == 0)
    with caplog.at_level(logging.WARNING, logger='wwb_scanner.status'):
        text = E.wsm_csv(sp)
    assert '627100;100;48;' in text
    assert 'OCCUPIED' in caplog.text and '627.025-627.175' in caplog.text


@pytest.mark.parametrize('byte', [127, 0, 255])
def test_dead_buffer(byte):
    v = byte / 127.5 - 1
    assert SP.dead_buffer(np.full(1000, v + 1j * v))
    x = np.full(1000, v + 1j * v)
    x[5] += 2 / 127.5
    assert not SP.dead_buffer(x)


@pytest.mark.parametrize('byte', [127, 0])
def test_a_dead_tile_is_a_gap_not_a_level(monkeypatch, tmpdir, byte):
    real = sim.FakeRtlSdr._read_samples

    def read(self, n):
        x = real(self, n)
        if abs(self._fc - 475e6) < 0.8e6:
            v = byte / 127.5 - 1
            return np.full(x.size, v + 1j * v)
        return x
    monkeypatch.setattr(sim.FakeRtlSdr, '_read_samples', read)
    sc, sdr, _ = sim.run_scan(monkeypatch, tmpdir, 470, 480, auto_gain=True)
    assert sc.error is None
    f, y = sim.spectrum_arrays(sc)
    assert y.min() > -135                       # no -140 / -420 dB "measurement"
    missing = sc.sample_collection.missing_tiles
    assert missing
    assert not any(s.low_gain is not None for s in sc.sample_collection.sample_sets.values()
                   if s.raw is None)


def test_hidden_images_stay_in_the_values_as_measured():
    class Coll(SP.SampleCollection):
        def _reference_floor_db(self):
            return -100.

        def _sample_rate(self):
            return 2.4e6
    f = 500 + np.arange(400) * 0.025
    y = np.full(f.size, -100.)
    y[100] = -40.                                      # carrier 502.5 MHz
    y[195:198] = (-75., -70., -75.)                    # its image at +2.4 MHz
    from wwb_scanner.scanner import main as M

    def run(replace):
        coll = Coll.__new__(Coll)
        coll.scanner = type('S', (), {})()
        coll.scanner.spectrum = _spectrum(f, y)
        coll.images = []
        coll._replace_images([{'carrier': 502.5e6, 'level_db': None}], replace=replace)
        sp = coll.scanner.spectrum
        sd = sp.sample_data
        return sp, np.array(sd['frequency']), np.array(sd['dbFS'])
    sp, fa, shown = run(True)
    assert shown[196] < -90, 'the image is hidden'
    assert np.array_equal(M.measured_levels(sp, fa, shown), y)
    sp2, fb, kept = run(False)
    assert np.array_equal(kept, y)
    assert np.array_equal(M.measured_levels(sp2, fb, kept), y)
