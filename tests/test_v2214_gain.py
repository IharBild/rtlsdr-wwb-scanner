"""V22.14 block 5: gain per band (A+) and unmeasured gain steps.

MATH-04   a gain step the calibration did not measure was taken as nominal:
          where the tuner compresses, A+ saw a gain that was not there and
          raised the gain. Such a step is now "unknown": no raise over it.
AUD23-14  the noise check: floor of up to three parts of a band, 20th
          percentile, two readings, g0 measured anew before every gain.
W3-05     Suggest gain says when its figure rests on nominal steps.
"""
import logging

import numpy as np
import pytest

import sim
from wwb_scanner.scanner import gain_cal, gain_plan as gp, gain_profile
from wwb_scanner.receivers import as_receiver

GAINS = [g / 10. for g in sim.R828D_GAINS]
NOMINAL = (lambda g_hi, g_lo, f=None: float(g_hi) - float(g_lo))


def _table(groups):
    """``groups``: {f_mhz: (lowest, highest gain with measured steps)}."""
    out = []
    for f, (lo, hi) in groups.items():
        steps = [round(b - a, 2) if a >= lo - .05 and b <= hi + .05 else None
                 for a, b in zip(GAINS[:-1], GAINS[1:])]
        out.append({'f_mhz': float(f), 'anchors_mhz': [f], 'steps': steps})
    t = {'version': gain_cal.VERSION, 'date': '2026-11-27 12:43:00', 'gains': list(GAINS),
         'groups': out, 'measured': 1, 'total': 1}
    gain_cal._prepare(t)
    return t


def _known(table):
    return lambda g_hi, g_lo, f: gain_cal.step_known(g_hi, g_lo, f, table=table)


# ---------------------------------------------------------------- MATH-04

def test_without_a_table_everything_counts_as_known(monkeypatch):
    monkeypatch.setattr(gain_cal, 'load_table', lambda sr: None)
    assert gain_cal.step_known(49.6, 33.8, 200e6, sample_rate=2.4e6)


def test_unmeasured_step_is_unknown():
    t = _table({480.: (15.7, 37.2), 580.: (19.7, 28.0)})
    assert gain_cal.step_known(37.2, 33.8, 480e6, table=t)
    assert gain_cal.step_known(33.8, 37.2, 480e6, table=t)          # either order
    assert not gain_cal.step_known(38.6, 33.8, 480e6, table=t)      # above the measured ones
    assert not gain_cal.step_known(37.2, 33.8, 580e6, table=t)
    assert gain_cal.step_known(28.0, 20.7, 580e6, table=t)
    assert gain_cal.step_known(49.6, 49.6, 580e6, table=t)          # no step at all
    assert not gain_cal.step_known(60.0, 33.8, 480e6, table=t)      # a gain not in the table


def test_a_neighbour_group_counts_by_its_weight():
    t = _table({100.: (0.0, 20.7), 500.: (15.7, 37.2)})
    assert gain_cal.step_known(37.2, 33.8, 480e6, table=t)          # 5 % from 100 MHz
    assert not gain_cal.step_known(37.2, 33.8, 420e6, table=t)      # 20 % from 100 MHz


def test_no_group_in_the_frequency_range_is_unknown():
    """The user's table has nothing between 102 and 501 MHz: two measured
    groups around 200 MHz say nothing about the compression there."""
    t = _table({95.: (0.0, 49.6), 500.: (0.0, 49.6)})
    assert not gain_cal.step_known(37.2, 33.8, 200e6, table=t)
    assert not gain_cal.step_known(37.2, 33.8, 300e6, table=t)
    assert gain_cal.step_known(37.2, 33.8, 90e6, table=t)
    assert gain_cal.step_known(37.2, 33.8, 25e6, table=t)           # below 30: the first range
    t = _table({930.: (0.0, 49.6)})
    assert gain_cal.step_known(37.2, 33.8, 1500e6, table=t)         # above 1200: the last one
    assert not gain_cal.step_known(37.2, 33.8, 800e6, table=t)


def test_real_drop_still_gives_a_number_for_unmeasured_steps():
    t = _table({480.: (15.7, 37.2)})
    assert gain_cal.real_drop(49.6, 33.8, 480e6, table=t) == pytest.approx(15.8, abs=.01)


def test_the_saved_table_has_no_working_fields_and_loads_again(monkeypatch, tmpdir):
    from wwb_scanner import paths
    paths.set_data_dir(str(tmpdir.join('data')))
    try:
        rows = []
        for g in GAINS:
            p = np.full(400, 1e-9)
            p[100:140] = 1e-9 * 10 ** ((30 + g) / 10.)
            rows.append((g, p, 0.0 if g < 33.8 else 0.5))       # the top clips
        t = gain_cal.build_table([480e6], [[rows, rows]], GAINS)
        assert set(t['groups'][0]) == {'f_mhz', 'anchors_mhz', 'steps'}
        assert None in t['groups'][0]['steps']
        # worst: only between gains with every step measured
        w = t['worst']
        assert w['g_hi'] < 33.8 and abs(w['err']) < 0.1
        gain_cal.save_table(t, 2.4e6)
        assert not gain_cal.step_known(49.6, 20.7, 480e6, sample_rate=2.4e6)
        assert gain_cal.step_known(25.4, 20.7, 480e6, sample_rate=2.4e6)
    finally:
        paths.set_data_dir(None)


# ---------------------------------------------------------------- the plan

def _rx(**kw):
    air = kw.pop('air', None) or sim.Air(noise=0.004).tone(600.0e6, 0.02)
    rx = sim.FakeRtlSdr(air=air, gain_affects=True, **kw)
    rx.sample_rate = 2.4e6
    rx.gain = 33.8
    return rx


def _plan(rx, segments=((560., 700.),), **kw):
    return gp.make_plan(rx, list(segments), 33.8, as_receiver(rx).gains(), 2.4e6, **kw)


def test_plan_stops_at_the_last_measured_gain():
    free = _plan(_rx(rx_noise=0.01))
    assert free.bands[0].gain > 40.2 and not free.unmeasured and free.unmeasured_text() == ''
    t = _table({580.: (19.7, 40.2), 660.: (19.7, 40.2)})
    rx = _rx(rx_noise=0.01)
    plan = _plan(rx, known=_known(t))
    b = plan.bands[0]
    assert 33.8 < b.gain <= 40.2, b.why
    assert all(g <= 40.25 for g, _ in b.noise)
    assert 'not measured above 40.2' in b.why
    assert plan.unmeasured == [(560., 700., 40.2)]
    assert '40.2 dB at 560-700 MHz' in plan.unmeasured_text()
    assert 'Calibrate gain steps' in plan.unmeasured_text()
    assert max(rx.gains_set) <= 40.25 and rx.gain == 33.8


def test_unmeasured_above_g0_keeps_one_gain_and_says_why():
    t = _table({580.: (19.7, 28.0), 660.: (19.7, 28.0)})
    rx = _rx(rx_noise=0.01)
    plan = _plan(rx, known=_known(t))
    assert not plan.banded and plan.bands[0].gain == 33.8
    assert plan.bands[0].noise is None                     # nothing to try
    assert '33.8 dB at 560-700 MHz' in plan.note
    assert set(rx.gains_set) == {33.8}


def test_compression_hidden_by_nominal_steps():
    """The audit's 200 MHz: the tuner compresses above the knee, the table
    has no step there. With nominal steps in the noise check the raise looked
    good; now the gain is not tried at all."""
    t = _table({580.: (19.7, 37.2), 660.: (19.7, 37.2)})
    plan = _plan(_rx(rx_noise=0.01, compress_above=40.5), known=_known(t))
    assert plan.bands[0].gain <= 37.2
    assert all(g <= 37.25 for g, _ in plan.bands[0].noise)


def test_one_unmeasured_frequency_holds_the_whole_band():
    plan = _plan(_rx(rx_noise=0.01), known=lambda g_hi, g_lo, f: f < 690e6)
    assert plan.bands[0].gain == 33.8 and plan.unmeasured


def test_neighbouring_bands_are_named_together():
    plan = gp.Plan(33.8, [], unmeasured=[(470., 560., 37.2), (560., 700., 37.2),
                                         (700., 790., 33.8)])
    assert '37.2 dB at 470-700 MHz, 33.8 dB at 700-790 MHz' in plan.unmeasured_text()


# ---------------------------------------------------------------- AUD23-14

def test_floor_is_the_lower_part_of_the_spectrum():
    """Signals over most of the tile do not move a 20th percentile."""
    rng = np.random.RandomState(1)
    n = 16384
    x = (rng.randn(n) + 1j * rng.randn(n)) * 0.01
    wide = np.fft.fft((rng.randn(n) + 1j * rng.randn(n)) * 0.1)
    f = np.fft.fftfreq(n)
    wide[(f < -0.05) | (f > 0.2)] = 0                    # a signal over 60 % of the middle half
    y = x + np.fft.ifft(wide)
    assert abs(gp.floor_db(y) - gp.floor_db(x)) < 1.0


def test_noise_steps_one_quiet_step_per_part():
    floors = [(-40., 471e6), (-55., 480e6), (-50., 510e6), (-41., 520e6), (-60., 555e6)]
    assert gp.noise_steps(floors, 470., 560.) == [480e6, 510e6, 555e6]
    assert gp.noise_steps(floors[:2], 470., 560.) == [480e6]
    assert gp.noise_steps([], 470., 560.) == []


def test_g0_is_measured_before_every_gain_and_twice(monkeypatch):
    rx = _rx(rx_noise=0.01)
    log = []
    real = sim.FakeRtlSdr._read_samples

    def rec(self, n):
        log.append((round(self._fc / 1e6, 3), self._gain, n))
        return real(self, n)
    monkeypatch.setattr(sim.FakeRtlSdr, '_read_samples', rec)
    plan = _plan(rx)
    tried = [g for g, _ in plan.bands[0].noise]
    reads = [(f, g) for f, g, n in log if n == gp.PROBE_SAMPLES]
    # the discarded read is as long as a probe read: 1 + NOISE_READS per gain
    one = 1 + gp.NOISE_READS
    assert gp.NOISE_READS == 2
    noise = reads[len(reads) - len(tried) * 3 * 2 * one:]
    for k, gg in enumerate(tried):
        freqs = []
        for part in range(3):
            six = noise[(k * 3 + part) * 6:(k * 3 + part) * 6 + 6]
            assert len({f for f, _ in six}) == 1                       # one frequency
            assert [g for _, g in six] == [33.8] * 3 + [gg] * 3        # g0 anew each time
            freqs.append(six[0][0])
        assert freqs[0] < 606.7 <= freqs[1] < 653.3 <= freqs[2]        # a step of each third


def test_a_burst_in_one_reading_does_not_count(monkeypatch):
    """The lowest floor of the readings: a burst while g0 is read must not
    make a higher gain look good."""
    quiet = _plan(_rx(air=sim.Air(noise=0.05).tone(600.0e6, 0.02)))
    rx = _rx(air=sim.Air(noise=0.05).tone(600.0e6, 0.02))
    real = sim.FakeRtlSdr._read_samples
    seen = {}
    rng = np.random.RandomState(7)

    def burst(self, n):
        x = real(self, n)
        if n == gp.PROBE_SAMPLES and abs(self._gain - 33.8) < .05:
            k = seen[self._fc] = seen.get(self._fc, 0) + 1
            if k % 2 == 0:              # every second reading at g0 of a step
                x = x + 0.1 * (rng.randn(x.size) + 1j * rng.randn(x.size))
        return x
    monkeypatch.setattr(sim.FakeRtlSdr, '_read_samples', burst)
    plan = _plan(rx)
    assert quiet.bands[0].gain == 33.8 and plan.bands[0].gain == 33.8, plan.bands[0].why


def test_usb_error_in_the_noise_check_leaves_the_dongle_usable():
    rx = _rx(rx_noise=0.01)
    steps = len(gp.probe_steps(560., 700., 2.4e6))
    seen = {'n': 0}

    def in_the_noise_check(n, f):
        seen['n'] += 1
        return seen['n'] == 2 * steps + 6           # after the probe and the check
    rx.faults = [sim.Fault('read_samples', 'raise', in_the_noise_check)]
    with pytest.raises(IOError):
        _plan(rx)
    assert rx.faults[0].hits == 1 and rx.gain == 33.8 and rx.closed_calls == 0


# ---------------------------------------------------------------- the scan

def test_scan_says_that_unmeasured_steps_held_the_gain(monkeypatch, tmpdir, caplog):
    from wwb_scanner import paths
    paths.set_data_dir(str(tmpdir.join('data')))
    try:
        t = _table({480.: (19.7, 28.0), 580.: (19.7, 28.0)})
        gain_cal.save_table({k: v for k, v in t.items() if not k.startswith('_')} |
                            {'groups': [{k: v for k, v in g.items() if not k.startswith('_')}
                                        for g in t['groups']]}, 2.4e6)
        with caplog.at_level(logging.INFO, logger='wwb_scanner.status'):
            sc, sdr, _ = sim.run_scan(monkeypatch, tmpdir, 470., 480., band_gain=True,
                                      sdr_kwargs={'gain_affects': True, 'rx_noise': 0.01})
        assert sc.error is None, sc.error
        assert not sc.gain_plan.banded
        assert 'one gain for the whole scan (gain steps not measured above' in caplog.text
        assert max(sdr.gains_set) <= 33.85
    finally:
        paths.set_data_dir(None)


# ---------------------------------------------------------------- W3-05

def test_suggest_says_when_steps_are_nominal():
    band = {'loss': [0.] * len(GAINS), 'clip': [0.] * len(GAINS)}
    prof = {'gains': GAINS, 'bands': [
        dict(band, lo=30, hi=88, steps_measured=0),
        dict(band, lo=470, hi=560, steps_measured=14),
        dict(band, lo=560, hi=700, steps_measured=len(GAINS) - 1)]}
    _, text = gain_profile.suggest([(40., 60.)], False, profile=prof)
    assert 'not reliable: no gain step measured at 30-88 MHz' in text
    _, text = gain_profile.suggest([(480., 500.)], False, profile=prof)
    assert 'some gain steps at 470-560 MHz are nominal' in text and 'not reliable' not in text
    _, text = gain_profile.suggest([(600., 650.)], False, profile=prof)
    assert 'nominal' not in text
    for b in prof['bands']:
        del b['steps_measured']                    # an older profile of the user
    _, text = gain_profile.suggest([(40., 60.)], False, profile=prof)
    assert 'nominal' not in text
