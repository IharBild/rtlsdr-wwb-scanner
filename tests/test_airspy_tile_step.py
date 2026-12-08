"""Airspy Mini: tiles of 3.9 MHz at 6 MS/s instead of 1.95. It has no spike at
the tuning frequency, so a tile does not need its neighbours to cover its
centre (measured 08.12.2026: flat in noise within +-2 MHz, no centre line)."""
import numpy as np

import sim
from fake_airspy import FakeAirspyLib
from test_sdrwrapper_airspy_scan import run
from wwb_scanner.receivers.profile import AIRSPY_MINI, RTL_SDR
from wwb_scanner.scanner import sample_processing as sp


def scan(monkeypatch, *tones):
    air = sim.Air(noise=0.002)
    for mhz in tones:
        air = air.tone(mhz * 1e6, 0.03)
    sc, _ = run(monkeypatch, FakeAirspyLib(air=air), hi=490.)
    assert sc.error is None, sc.error
    return sc, sim.spectrum_arrays(sc)


def test_the_step_is_3900_khz_and_nothing_is_missing(monkeypatch):
    sc, (f, y) = scan(monkeypatch)
    centres = sorted(sc.sample_collection.sample_sets)
    assert np.allclose(np.diff(centres), 3.9e6)
    assert np.allclose(np.diff(f), 0.025, atol=2e-6) and np.isfinite(y).all()
    assert f[0] <= 470.0001 and f[-1] >= 489.9999
    assert len(sc.spectrum.sample_data) == f.size


def test_a_carrier_reads_the_same_at_a_centre_and_at_a_seam(monkeypatch):
    sc, _ = scan(monkeypatch)
    c = sorted(sc.sample_collection.sample_sets)[2] / 1e6
    tones = (c, c + 1.95, c + 5.4)          # centre, seam, inside a tile
    sc, (f, y) = scan(monkeypatch, *tones)
    peaks = [y[np.abs(f - t) <= 0.03].max() for t in tones]
    assert min(peaks) - np.median(y) > 20.
    assert max(peaks) - min(peaks) < 0.7


def test_the_rtl_sdr_tiles_stay_as_they_were():
    assert RTL_SDR.has_dc_spike and not AIRSPY_MINI.has_dc_spike
    assert sp.tile_keep(None) == (0.39, 30000.)
    assert sp.tile_keep(None, AIRSPY_MINI) == (0.34, -1.0)


def test_the_end_of_a_range_is_covered_by_one_more_tile(monkeypatch):
    """With tiles further apart than half their kept width, the last centre
    below End does not reach End."""
    sc, _ = run(monkeypatch, FakeAirspyLib(air=sim.Air(noise=0.002)), hi=500.)
    f, _y = sim.spectrum_arrays(sc)
    assert f[-1] >= 499.95


def test_several_ranges_are_covered_to_their_ends(monkeypatch):
    sc, _ = run(monkeypatch, FakeAirspyLib(air=sim.Air(noise=0.002)), hi=500.)
    sc.config['scan_ranges'] = '470-477, 486-500'
    sc.run_scan()
    assert sc.error is None, sc.error
    f, _y = sim.spectrum_arrays(sc)
    for lo, hi in ((470., 477.), (486., 500.)):
        part = f[(f >= lo - 1e-3) & (f <= hi + 1e-3)]
        assert part[0] <= lo + 0.05 and part[-1] >= hi - 0.05
        assert np.allclose(np.diff(part), 0.025, atol=2e-6)
