"""Own gain per band: the floor of a raised band is stitched to the floor of
the scan gain (decision of the owner, 07.12.2026).

A band scanned at more gain has a lower floor once its levels are brought
back to the gain of the scan: the dongle's own noise rises less than the
gain. The owner wants one even floor, on the graph and in the files: the
band is moved up by the floor difference, its weak signals stay visible,
its levels read that much higher. The raw values keep the true levels."""
import numpy as np

import sim
from wwb_scanner.scanner import cleanup, gain_cal, gain_plan, main

STEP_DB = 9.0           # real gain step 33.8 -> 42.1 dB in these tests
FLOOR = {33.8: -98.5, 42.1: -95.5}      # floor of the calibrations: +3 dB
STITCH_DB = STEP_DB - (FLOOR[42.1] - FLOOR[33.8])       # 6 dB, worked out by hand


def _scan(monkeypatch, tmpdir, floors):
    def plan(self):
        return gain_plan.Plan(33.8, [gain_plan.PlanBand(470., 476., 33.8),
                                     gain_plan.PlanBand(476., 482., 42.1)])
    monkeypatch.setattr(main.Scanner, 'make_gain_plan', plan)
    monkeypatch.setattr(gain_cal, 'real_drop', lambda g_hi, g_lo, f_hz, sample_rate=None:
                        STEP_DB if g_hi > g_lo + 0.05 else (-STEP_DB if g_lo > g_hi + 0.05 else 0.))

    def find_profile(gain, sample_rate, period_bins=None, window=None):
        for g, ref in floors.items():
            if abs(gain - g) < 0.05:
                return {'floor_ref_db': ref}, ''
        return None, 'no calibration for gain %.1f dB' % gain
    monkeypatch.setattr(cleanup, 'find_profile', find_profile)
    sc, _, _ = sim.run_scan(monkeypatch, tmpdir, 470., 482., band_gain=True, sweeps=4)
    sd = sc.spectrum.sample_data
    f = np.asarray(sd['frequency'], dtype=np.float64)
    shown = np.asarray(sd['dbFS'], dtype=np.float64)
    raw = np.asarray(sc.spectrum.raw_dbFS, dtype=np.float64)
    return sc, f, shown - raw


def test_the_raised_band_is_moved_up_by_the_floor_difference(monkeypatch, tmpdir, caplog):
    caplog.set_level('INFO', logger='wwb_scanner.status')
    sc, f, moved = _scan(monkeypatch, tmpdir, FLOOR)
    up = (f > 476.2) & (f < 481.8)
    ref = (f > 470.2) & (f < 475.8)
    assert np.allclose(moved[up], STITCH_DB, atol=1e-6)
    assert np.allclose(moved[ref], 0., atol=1e-6)
    band = [b for b in sc.spectrum.cleanup_info['bands'] if b['gain'] == 42.1][0]
    assert band['floor_stitch_db'] == [STITCH_DB, STITCH_DB]
    assert band['level_shift_db'] == [STEP_DB, STEP_DB]     # the true shift, as before
    done = [r.getMessage() for r in caplog.records if 'done in' in r.getMessage()]
    assert done and 'floor stitched to the scan gain (levels there read higher): 476-482 +6.0 dB' in done[-1]


def test_without_a_calibration_of_the_scan_gain_the_levels_stay_true(monkeypatch, tmpdir):
    sc, f, moved = _scan(monkeypatch, tmpdir, {42.1: FLOOR[42.1]})
    assert np.allclose(moved, 0., atol=1e-6)
    band = [b for b in sc.spectrum.cleanup_info['bands'] if b['gain'] == 42.1][0]
    assert band['floor_stitch_db'] is None
    assert '33.8' in band['floor_not_stitched']
