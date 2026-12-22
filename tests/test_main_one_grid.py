"""Audit 22.12.2026, A-1 and B-1. All tiles of a scan put their points on one grid of bins, also when a bin
is not a whole number of Hz (window 512 at 2.4 MS/s, 2.56 or 2.048 MS/s): the overlaps are averaged, the
Start is measured and a tile read again after a failure fills its place. A range (or one range of several)
that needs a single tile is measured at its Start too."""
import numpy as np
import pytest

import sim

#: (sample rate, window): a bin is not a whole number of Hz (hardware run of 22.12.2026, V4)
UNEVEN = [(2.4e6, 512), (2.56e6, 96), (2.048e6, 96)]


def scan(monkeypatch, tmpdir, start, end, air=None, faults=(), **cfg):
    air = air if air is not None else sim.Air(noise=0.02)
    scanner, _, _ = sim.run_scan(monkeypatch, tmpdir, start, end, sdr_kwargs={'air': air, 'faults': faults}, **cfg)
    assert scanner.error is None, scanner.error
    f, y = sim.spectrum_arrays(scanner)
    return scanner, f, y


def bins_from_first(scanner, f):
    """Each point as a number of bins from the first point, and its distance from that grid (Hz)."""
    bin_hz = scanner.sample_rate / float(scanner.window_size)
    k = (f - f[0]) * 1e6 / bin_hz
    return np.rint(k).astype(int), float(np.abs(k - np.rint(k)).max() * bin_hz)


@pytest.mark.parametrize('fs,window', UNEVEN)
def test_every_bin_of_the_range_is_one_point(monkeypatch, tmpdir, fs, window):
    scanner, f, _ = scan(monkeypatch, tmpdir, 470., 476., fs=fs, window=window)
    k, off_grid_hz = bins_from_first(scanner, f)
    assert off_grid_hz < 2.0                               # whole Hz of the tuner, not a second grid
    assert np.unique(np.diff(k)).tolist() == [1]           # no twin points, no holes


@pytest.mark.parametrize('fs,window', UNEVEN)
def test_a_carrier_at_the_start_is_measured(monkeypatch, tmpdir, fs, window):
    air = sim.Air(noise=0.02).tone(470.0e6, 0.05)
    scanner, f, y = scan(monkeypatch, tmpdir, 470., 476., air=air, fs=fs, window=window)
    half_bin_mhz = scanner.sample_rate / scanner.window_size / 2e6
    assert abs(f[0] - 470.0) <= half_bin_mhz + 1e-6, 'the scan starts at %.4f MHz' % f[0]
    assert y[np.abs(f - 470.0) <= half_bin_mhz + 1e-6].max() > np.median(y) + 15.


@pytest.mark.parametrize('fs,window', UNEVEN)
def test_the_overlaps_of_the_tiles_are_averaged(monkeypatch, tmpdir, fs, window):
    """The factory settings read a point 2.27 times on the average; with uneven bins it was 1.00."""
    scanner, f, _ = scan(monkeypatch, tmpdir, 470., 476., fs=fs, window=window)
    counts = scanner.spectrum.sample_data._get_counts()
    inner = (f > 471.5) & (f < 474.5)
    assert counts[inner].mean() > 1.8


@pytest.mark.parametrize('fs,window', [(2.4e6, 512), (2.56e6, 96)])
def test_a_tile_read_again_after_a_failure_fills_its_place(monkeypatch, tmpdir, fs, window):
    failed = []

    def first_two_reads_near_480(n, freq):
        if abs(freq - 480.0e6) < 0.42e6 and len(failed) < 2:
            failed.append(freq)
            return True
        return False

    air = sim.Air(noise=0.02).tone(480.3e6, 0.05)
    scanner, f, y = scan(monkeypatch, tmpdir, 474., 486., air=air, fs=fs, window=window,
                         faults=[sim.Fault('read_samples', 'raise', first_two_reads_near_480)])
    assert len(failed) == 2 and not scanner.sample_collection.missing_tiles
    k, _ = bins_from_first(scanner, f)
    assert np.unique(np.diff(k)).tolist() == [1]
    assert y[np.abs(f - 480.3) < 0.03].max() > np.median(y) + 15.


def test_one_of_several_ranges_that_needs_one_tile_is_measured_at_its_start(monkeypatch, tmpdir):
    """The second range starts on a tile centre (470 + 40 x 0.775) and ends inside that tile: its DC gap
    had no neighbour."""
    air = sim.Air(noise=0.01).tone(501.0e6, 0.05)
    scanner, f, y = scan(monkeypatch, tmpdir, 470., 480., air=air,
                         ranges=[(470., 480.), (501.0, 501.4)])
    near = np.abs(f - 501.0) < 0.001
    assert near.any(), 'no point at 501.000 MHz'
    assert y[near].max() > np.median(y) + 20.
    assert not ((f > 480.001) & (f < 500.999)).any()       # nothing between the ranges
