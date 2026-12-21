"""K-4 (21.12.2026): the real gain step estimated from a stretch that is read at both gains.

``gain_cal.overlap_step`` is a pure function: two readings (dB) of the same bins at gains A and B,
the noise floor of each reading, the share of clipped samples of each. It gives the median level change of
the bins that stand over the floor in BOTH readings (the same rule as the calibration, MIN_SNR_DB / MIN_BINS /
CLIP_LIMIT) and says how many bins it used. The floor itself says nothing about the step (it does not follow
the gain 1:1), so floor-only readings give NaN: an unmeasured step is never replaced by a guess.
"""
import numpy as np
import pytest

from wwb_scanner.scanner import gain_cal


def _readings(real_step, n=200, signals=12, seed=1, noise_a=-60., noise_b=-55.):
    """Floor that rises 5 dB (not by the step), ``signals`` bins that rise by the real step."""
    rng = np.random.RandomState(seed)
    a = noise_a + rng.randn(n) * .5
    b = noise_b + rng.randn(n) * .5
    idx = np.arange(20, 20 + 10 * signals, 10)
    a[idx] = -30. + rng.randn(signals)
    b[idx] = a[idx] + real_step + rng.randn(signals) * .1
    return a, b, noise_a, noise_b


def test_step_of_signals_is_found():
    a, b, fa, fb = _readings(6.3)
    step, n = gain_cal.overlap_step(a, b, fa, fb)
    assert n == 12
    assert step == pytest.approx(6.3, abs=.2)


def test_floor_alone_does_not_make_a_step():
    a, b, fa, fb = _readings(6.3, signals=0)
    step, n = gain_cal.overlap_step(a, b, fa, fb)
    assert n == 0 and np.isnan(step)


def test_too_few_signal_bins_give_nan():
    a, b, fa, fb = _readings(6.3, signals=gain_cal.MIN_BINS - 1)
    step, n = gain_cal.overlap_step(a, b, fa, fb)
    assert n == gain_cal.MIN_BINS - 1 and np.isnan(step)


def test_bins_weak_at_one_gain_are_left_out():
    a, b, fa, fb = _readings(6.3)
    a2 = a.copy()
    a2[20:80:10] = fa + gain_cal.MIN_SNR_DB - 3.      # 6 bins just under the limit at gain A
    step, n = gain_cal.overlap_step(a2, b, fa, fb)
    assert n == 6


def test_clipped_reading_is_not_used():
    a, b, fa, fb = _readings(6.3)
    assert np.isnan(gain_cal.overlap_step(a, b, fa, fb, clipped_b=gain_cal.CLIP_LIMIT * 2)[0])
    assert np.isnan(gain_cal.overlap_step(a, b, fa, fb, clipped_a=gain_cal.CLIP_LIMIT * 2)[0])


def test_one_outlier_does_not_move_the_median():
    a, b, fa, fb = _readings(6.3)
    b[20] += 25.                                          # a signal that changed during the scan
    step, n = gain_cal.overlap_step(a, b, fa, fb)
    assert step == pytest.approx(6.3, abs=.2)


def test_shapes_must_match():
    with pytest.raises(ValueError):
        gain_cal.overlap_step(np.zeros(5), np.zeros(6), -60., -60.)


def _scan(monkeypatch, tmpdir, gain, air, **sdr):
    import sim
    kw = dict(air=air, gain_affects=True)
    kw.update(sdr)
    scanner, _s, _t = sim.run_scan(monkeypatch, tmpdir, 600., 603., sdr_kwargs=kw, gain=gain)
    return sim.spectrum_arrays(scanner)[1]


@pytest.mark.parametrize('error_per_db', [0., -.4])
def test_simulated_dongle_real_step_is_found(monkeypatch, tmpdir, error_per_db):
    """Dongle whose real step is 0 % / 40 % smaller than the nominal 10.5 dB; floor of its own after the gain."""
    import sim
    air = sim.Air(noise=.003)
    for k, amp in enumerate((.004, .008, .016, .03)):
        air.tone((600. + .4 + .6 * k) * 1e6, amp)
    ga, gb = 29.7, 40.2
    sdr = dict(gain_error=lambda fc, g: error_per_db * (g - ga) if g > ga else 0., rx_noise=.01)
    ya = _scan(monkeypatch, tmpdir, ga, air, **sdr)
    yb = _scan(monkeypatch, tmpdir, gb, air, **sdr)
    n = min(ya.size, yb.size)
    ya, yb = ya[:n], yb[:n]
    step, bins = gain_cal.overlap_step(ya, yb, np.percentile(ya, 20), np.percentile(yb, 20))
    assert bins >= gain_cal.MIN_BINS
    assert step == pytest.approx((gb - ga) * (1 + error_per_db), abs=.3)
    # the floor alone is far from it: this is why only signals are used
    assert abs(np.median(yb - ya) - (gb - ga) * (1 + error_per_db)) > 2.
