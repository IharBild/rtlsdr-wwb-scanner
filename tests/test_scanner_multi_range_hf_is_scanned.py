"""A scan of several ranges must not drop what is below 24 MHz (07.12.2026).

The owner's V4 scans of 0.5-1766 MHz with "Own gain per band" started at
24 MHz: a gain with several ranges is scanned as a multi-range scan, and
that cut every range at the lower limit of the tuner chip (24 MHz), not of
the dongle (0.5 MHz, through the upconverter)."""
import numpy as np

import sim
from wwb_scanner import bands
from wwb_scanner.scanner import gain_plan, main


def _covered(scanner, lo, hi):
    """Is lo..hi MHz measured without a hole wider than 0.1 MHz?"""
    f = np.asarray(scanner.spectrum.sample_data['frequency'], dtype=np.float64)
    f = f[(f >= lo - 1e-6) & (f <= hi + 1e-6)]
    return f.size > 0 and f[0] - lo < 0.1 and hi - f[-1] < 0.1 and np.diff(f).max() < 0.1


def test_gain_per_band_keeps_the_range_below_24_mhz(monkeypatch, tmpdir):
    def plan(self):
        # the middle band gets more gain: the other gain has two ranges
        return gain_plan.Plan(33.8, [gain_plan.PlanBand(0.5, 28., 33.8),
                                     gain_plan.PlanBand(28., 34., 40.2),
                                     gain_plan.PlanBand(34., 40., 33.8)])
    monkeypatch.setattr(main.Scanner, 'make_gain_plan', plan)
    sc, _, _ = sim.run_scan(monkeypatch, tmpdir, 0.5, 40., band_gain=True, sweeps=4)
    assert sc.gain_plan.banded
    assert _covered(sc, 0.5, 40.)


def test_scan_of_several_ranges_keeps_the_one_below_24_mhz(monkeypatch, tmpdir):
    sc, _, _ = sim.run_scan(monkeypatch, tmpdir, 0.5, 40., sweeps=4,
                            ranges=[(0.5, 5.), (30., 33.), (37., 40.)])
    assert _covered(sc, 0.5, 5.) and _covered(sc, 30., 33.) and _covered(sc, 37., 40.)
    f = np.asarray(sc.spectrum.sample_data['frequency'], dtype=np.float64)
    assert not ((f > 5.1) & (f < 29.9)).any()      # the gap is still not measured


def test_bands_reach_the_lower_limit_of_the_dongle():
    segs, outside = bands.scan_segments([(0.5, 5.), (30., 40.)])
    assert segs == [(0.5, 5.), (30., 40.)] and outside == []


def test_another_receiver_keeps_its_own_lower_limit():
    class Profile(object):
        freq_min_hz = 24000000

    class Config(dict):
        scan_range = [0.5, 40.]

        def other_profile(self):
            return Profile()

    class Bare(object):
        config = Config(scan_ranges=[[0.5, 30.], [35., 40.]])

    assert main.Scanner.segments.fget(Bare()) == [(24., 30.), (35., 40.)]
