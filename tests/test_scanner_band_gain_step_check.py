"""K-4 stage 2 (21.12.2026): the real gain step is measured at the border of two bands of different gain
("Own gain per band"), by reading one tile at the border at both gains, and the levels of the bands are
corrected when the measurement differs from the calibration table by 2 dB or more.

Simulated dongle: the table says the step 33.8 -> 42.1 dB is 9 dB, the dongle really gives 4.98 dB (40 %
less than the nominal 8.3). Equal tones sit just under and just over the border (476 MHz). Setting
``sampling.band_gain_step_check``: 'off' (default: nothing is read, nothing changes), 'log' (measured and
logged, levels unchanged), 'on' (measured, logged and corrected).
"""
import numpy as np
import pytest

import sim
from wwb_scanner.scanner import gain_cal, gain_plan, main

TABLE_STEP = 9.0
REAL_STEP = 8.3 * 0.6        # the simulated dongle: 40 % less than the nominal step
FA, FB = 33.8, 42.1


def _scan(monkeypatch, tmpdir, mode, wide=False):
    def plan(self):
        return gain_plan.Plan(FA, [gain_plan.PlanBand(470., 476., FA), gain_plan.PlanBand(476., 482., FB)])
    monkeypatch.setattr(main.Scanner, 'make_gain_plan', plan)
    monkeypatch.setattr(gain_cal, 'real_drop', lambda g_hi, g_lo, f_hz, sample_rate=None:
                        TABLE_STEP if g_hi > g_lo + 0.05 else (-TABLE_STEP if g_lo > g_hi + 0.05 else 0.))
    air = sim.Air(noise=.0005)
    if wide:                                        # a TV multiplex: fills the whole tile read at the border
        air.band(472.5e6, 479.5e6, .02)
    else:
        for f in (475.2, 475.5, 476.5, 476.8):      # equal strong carriers on both sides of the border
            air.tone(f * 1e6, .02)
    err = lambda fc, g: -0.4 * (g - FA) if g > FA else 0.
    sc, sdr, _ = sim.run_scan(monkeypatch, tmpdir, 470., 482., band_gain=True, sweeps=4,
                              sdr_kwargs=dict(air=air, gain_affects=True, gain_error=err),
                              band_gain_step_check=mode)
    sd = sc.spectrum.sample_data
    f = np.asarray(sd['frequency'], float)
    raw = np.asarray(sc.spectrum.raw_dbFS, float)

    def peak(f0):
        m = np.abs(f - f0) < .03
        return float(raw[m].max()) if not wide else float(np.median(raw[m]))
    return sc, sdr, [peak(x) for x in (475.2, 475.5, 476.5, 476.8)]


def test_off_by_default_reads_nothing_and_keeps_the_table(monkeypatch, tmpdir):
    sc, sdr, p = _scan(monkeypatch, tmpdir, None)
    # table step 9 dB against real 4.98: the band above the border reads 4 dB too LOW after the table shift
    assert (np.mean(p[:2]) - np.mean(p[2:])) == pytest.approx(TABLE_STEP - REAL_STEP, abs=.6)


def test_log_measures_and_says_but_keeps_the_levels(monkeypatch, tmpdir, caplog):
    caplog.set_level('INFO', logger='wwb_scanner.status')
    sc, sdr, p = _scan(monkeypatch, tmpdir, 'log')
    assert (np.mean(p[:2]) - np.mean(p[2:])) == pytest.approx(TABLE_STEP - REAL_STEP, abs=.6)
    msgs = [r.getMessage() for r in caplog.records if 'Gain step at' in r.getMessage()]
    assert msgs and '476' in msgs[0] and 'table' in msgs[0] and 'not corrected' in msgs[0]


def test_on_corrects_the_band_by_the_measured_step(monkeypatch, tmpdir, caplog):
    caplog.set_level('INFO', logger='wwb_scanner.status')
    sc, sdr, p = _scan(monkeypatch, tmpdir, 'on')
    assert (np.mean(p[:2]) - np.mean(p[2:])) == pytest.approx(0., abs=.8)
    msgs = [r.getMessage() for r in caplog.records if 'Gain step at' in r.getMessage()]
    assert msgs and 'corrected' in msgs[0] and 'not corrected' not in msgs[0]
    info = sc.spectrum.cleanup_info['bands']
    assert any(abs(b.get('step_check_offset_db', 0.)) > 3. for b in info)


def test_a_small_difference_is_not_corrected(monkeypatch, tmpdir, caplog):
    caplog.set_level('INFO', logger='wwb_scanner.status')
    monkeypatch.setattr(gain_plan, 'THRESHOLD_DB', 50.)
    sc, sdr, p = _scan(monkeypatch, tmpdir, 'on')
    assert (np.mean(p[:2]) - np.mean(p[2:])) == pytest.approx(TABLE_STEP - REAL_STEP, abs=.6)


def test_a_signal_wider_than_the_tile_is_measured(monkeypatch, tmpdir, caplog):
    """Found on the owner's PC 21.12.2026: at the centre of a 7.8 MHz TV multiplex the floor taken from the tile
    itself was the signal, no bin stood 15 dB over it and the border stayed 'not measured'. The floor now also comes
    from tiles beside the border."""
    caplog.set_level('INFO', logger='wwb_scanner.status')
    sc, sdr, p = _scan(monkeypatch, tmpdir, 'on', wide=True)
    msgs = [r.getMessage() for r in caplog.records if 'Gain step at' in r.getMessage()]
    assert msgs and 'not measured' not in msgs[0], msgs
    assert 'measured %.1f dB' % REAL_STEP in msgs[0] or 'measured 5.0 dB' in msgs[0]
