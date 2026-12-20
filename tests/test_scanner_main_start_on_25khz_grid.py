"""V23.5 (expert review DSP-6): the points of a scan lie at the tile centre + k x bin, and the first tile
was centred on the typed Start. At Start 470.010 every point sat 10 kHz off the 25 kHz grid of WWB, and a narrow
carrier on the grid lost up to 1.4 dB (hann between two bins). The first centre is now moved down to the 25 kHz
grid when the bins of the scan are 25 kHz wide; a Start on the grid (470.000) changes nothing."""
import numpy as np
import pytest

import sim


def _freqs(monkeypatch, tmpdir, start, end, **cfg):
    scanner, _, _ = sim.run_scan(monkeypatch, tmpdir, start, end, gain=29.7, auto_gain=True,
                                 clean={'clean_ripple': True}, **cfg)
    f, y = sim.spectrum_arrays(scanner)
    return np.asarray(f, float), scanner


def _off_grid_khz(f):
    k = np.asarray(f) * 1000. / 25.
    return float(np.max(np.abs(k - np.round(k)))) * 25.


def test_a_start_off_the_grid_gives_points_on_the_grid(monkeypatch, tmpdir):
    f, _ = _freqs(monkeypatch, tmpdir, 470.010, 473.0)
    assert _off_grid_khz(f) < 0.01                      # kHz


def test_the_range_is_still_covered(monkeypatch, tmpdir):
    f, _ = _freqs(monkeypatch, tmpdir, 470.010, 473.0)
    assert f.min() <= 470.025 + 1e-9 and f.max() >= 472.99


def test_a_start_on_the_grid_is_not_moved(monkeypatch, tmpdir):
    f, _ = _freqs(monkeypatch, tmpdir, 470.0, 473.0)
    assert _off_grid_khz(f) < 0.01 and abs(f.min() - 470.0) < 0.026


def test_several_ranges_use_one_grid(monkeypatch, tmpdir):
    f, _ = _freqs(monkeypatch, tmpdir, 470.010, 480.0, ranges=[[470.010, 472.0], [476.0, 478.0]])
    assert _off_grid_khz(f) < 0.01


def test_helper_moves_down_only_for_25khz_bins():
    from wwb_scanner.scanner.main import grid_start_hz
    assert grid_start_hz(470010000, 25000.) == 470000000
    assert grid_start_hz(470000000, 25000.) == 470000000
    assert grid_start_hz(470024999, 25000.) == 470000000
    assert grid_start_hz(470010000, 25098.) == 470010000      # 2.56 MS/s with 102 points: left alone
    assert grid_start_hz(470010000, 12500.) == 470010000      # not the 25 kHz grid
