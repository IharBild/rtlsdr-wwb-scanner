# -*- coding: utf-8 -*-
"""Clean scan at a point step other than 25 kHz (Window Size other than 96).

Hardware check of 06.12.2026 (V23.1.1, RTL-SDR Blog V4, 2.4 MS/s): the own
spurs and the comb of the kit were hidden only at 25 and 18.75 kHz, the tile
ripple only where 25 kHz x period is a multiple of the tile step. Here the
same is checked on synthetic scans made like the dongle's: Welch, Hann window,
50 % overlap, one tile every 0.78 MHz, noise of 40960 samples per tile.
"""
import numpy as np
import pytest

from wwb_scanner.scanner import cleanup as C
from wwb_scanner.scanner import main as scanner_main

FS = 2.4e6
WINDOWS = [96, 128, 160, 192, 240, 384, 480, 768, 960, 1280, 1536, 1920]
N_SAMPLES = 2048 * 20


def tile_psd(x, window):
    """Welch (Hann, 50 % overlap) of one tile in dB, bins from -fs/2, fft-shifted."""
    hop = window // 2
    n = (x.size - hop) // hop - 1
    w = np.hanning(window)
    segs = np.stack([x[i * hop:i * hop + window] * w for i in range(n)])
    p = (np.abs(np.fft.fft(segs, axis=1)) ** 2).mean(axis=0)
    return 10 * np.log10(np.fft.fftshift(p) / (FS * (w ** 2).sum()))


def tile_step_hz(window):
    """The step of the tiles as the scanner makes it: 0.65 x fs / 2, whole bins."""
    res = FS / window
    return int((0.65 * FS / 2) // res) * int(res) if res == int(res) else (0.65 * FS / 2) // res * res


def make_scan(window, lo, hi, tones=(), wide=(), seed=0):
    """(f_mhz, y_db, start, period_bins): tiles of 2.4 MHz, each keeps one step of bins
    around its centre. ``tones``: (MHz, dB over the floor at a 25 kHz point); the tone
    power is the same at every window. ``wide``: (centre MHz, half width kHz, dB)."""
    rng = np.random.RandomState(seed)
    res = FS / window
    period = int(round(0.78e6 / res - 0.5))          # whole bins, below 0.78 MHz
    step = period * res
    centres = np.arange(lo, hi + 1e-9, step / 1e6)
    t = np.arange(N_SAMPLES) / FS
    f_all, y_all = [], []
    for c in centres:
        x = (rng.randn(N_SAMPLES) + 1j * rng.randn(N_SAMPLES)) / np.sqrt(2)
        for mhz, db in tones:
            off = (mhz - c) * 1e6
            if abs(off) < 0.9e6:
                x += np.sqrt(25e3 * (10 ** (db / 10) - 1) / FS) * np.exp(2j * np.pi * off * t)
        for mhz, half_khz, db in wide:
            off = (mhz - c) * 1e6
            if abs(off) < 0.6e6:
                z = np.fft.fft(rng.randn(N_SAMPLES) + 1j * rng.randn(N_SAMPLES))
                fr = np.fft.fftfreq(N_SAMPLES, 1 / FS)
                z[np.abs(fr - off) > half_khz * 1e3] = 0
                z *= np.sqrt(10 ** (db / 10) * 2 * half_khz * 1e3 / FS) / np.sqrt(
                    (np.abs(z) > 0).mean()) / np.sqrt(N_SAMPLES)
                x += np.fft.ifft(z) * np.sqrt(N_SAMPLES) / np.sqrt(2)
        psd = tile_psd(x, window)
        k = np.arange(window) - window // 2
        half = period // 2
        keep = (k >= -half) & (k < period - half)
        f_all.append(c + k[keep] * res / 1e6)
        y_all.append(psd[keep])
    f = np.concatenate(f_all)
    return f, np.concatenate(y_all), float(lo), period


def level_around(f, y, mhz, half_khz=60.0):
    """Highest point within ``half_khz`` of ``mhz`` minus the median of the floor 0.3-1 MHz away."""
    m = np.abs(f - mhz) <= half_khz / 1e3
    base = np.median(y[(np.abs(f - mhz) > 0.3) & (np.abs(f - mhz) < 1.0)])
    return float(y[m].max() - base)


# ---------------------------------------------------------------- limits scale with the point width

def test_the_limits_keep_the_power_of_a_tone_not_its_height():
    assert C.scaled_db(7.0, 0.025) == pytest.approx(7.0, abs=1e-9)
    assert C.scaled_db(20.0, 0.025) == pytest.approx(20.0, abs=1e-9)
    for step, comb, spur in ((0.01, 10.4, 24.0), (0.005, 13.2, 27.0), (0.0025, 16.1, 30.0)):
        assert C.scaled_db(7.0, step) == pytest.approx(comb, abs=0.06)
        assert C.scaled_db(20.0, step) == pytest.approx(spur, abs=0.06)


def test_which_steps_the_hiding_is_made_for():
    for step in (0.0375 * 1.0, 0.05, 0.1):
        assert not C.step_supported(step)
    for step in (0.035, 0.03, 0.025, 0.01875, 0.015, 0.0125, 0.01, 0.005, 0.00125):
        assert C.step_supported(step)


# ---------------------------------------------------------------- own spurs

@pytest.mark.parametrize('window', WINDOWS)
def test_a_narrow_own_spur_is_hidden_at_every_window(window):
    f, y, _, _ = make_scan(window, 195.0, 208.0, tones=[(201.6, 9.0)], seed=1)
    before = level_around(f, y, 201.6)
    y2, gone, kept = C.hide_spurs(f, y)
    assert gone == [pytest.approx(201.6, abs=0.001)], (window, gone, kept)
    after = level_around(f, y2, 201.6)
    assert after < 2.5 and before - after > 3.0, (window, before, after)


@pytest.mark.parametrize('window', [96, 480, 1920])
def test_a_wide_signal_on_a_spur_stays_at_every_window(window):
    f, y, _, _ = make_scan(window, 195.0, 208.0, wide=[(201.6, 100.0, 10.0)], seed=2)
    y2, gone, kept = C.hide_spurs(f, y)
    assert gone == []
    assert np.array_equal(y2, y)


@pytest.mark.parametrize('window', [96, 480, 1920])
def test_a_spur_stronger_than_the_limit_is_kept_at_every_window(window):
    f, y, _, _ = make_scan(window, 195.0, 208.0, tones=[(201.6, 25.0)], seed=3)
    y2, gone, kept = C.hide_spurs(f, y)
    assert gone == []
    assert [round(k[0], 1) for k in kept] == [201.6]


@pytest.mark.parametrize('window', [96, 480, 1920])
def test_a_spur_below_the_scaled_limit_is_hidden_at_every_window(window):
    f, y, _, _ = make_scan(window, 195.0, 208.0, tones=[(201.6, 15.0)], seed=4)
    y2, gone, kept = C.hide_spurs(f, y)
    assert gone == [pytest.approx(201.6, abs=0.001)], (window, gone, kept)


def test_a_step_the_shape_test_is_not_made_for_is_told_not_hidden():
    f = np.round(np.arange(190.0, 215.0, 0.05), 4)
    y = np.full(f.size, -100.0)
    y[np.argmin(np.abs(f - 201.6))] += 10
    y2, info = C.clean(f, y, 190.0, 15, ripple=False, spurs=True, flatten=False)
    assert np.array_equal(y2, y)
    assert info['spurs_removed'] == []
    assert info['spurs_skipped'] == pytest.approx(0.05)
    text = scanner_main.skipped_note_parts(info)
    assert text and '50' in text[0] and 'not hidden' in text[0]


def test_nothing_is_said_when_the_step_is_supported():
    assert scanner_main.skipped_note_parts({'spurs': True}) == []
    assert scanner_main.skipped_note_parts({}) == []


# ---------------------------------------------------------------- the comb of the kit

@pytest.mark.parametrize('window', [96, 128, 192, 480, 960, 1920])
def test_the_comb_is_found_and_hidden_at_every_window(window):
    n = np.arange(25, 34)
    lines = [(float(round(k * C.COMB_F0_MHZ - 0.0036, 4)), 3.0) for k in n]
    f, y, _, _ = make_scan(window, 100.0, 140.0, tones=lines, seed=5)
    g, idx = C.find_comb(f, y)
    assert g == pytest.approx(C.COMB_F0_MHZ, abs=0.0006), (window, g)
    y2, info = C.hide_comb(f, y)
    assert info is not None and len(info['hidden']) >= 6, (window, info)
    worst = max(level_around(f, y2, m, 12.0) for m, _ in lines)
    assert worst < 3.5, (window, worst)


@pytest.mark.parametrize('window', [96, 480, 1920])
def test_noise_alone_is_no_comb_at_any_window(window):
    f, y, _, _ = make_scan(window, 100.0, 140.0, seed=6)
    assert C.find_comb(f, y)[0] is None


# ---------------------------------------------------------------- tile ripple at the real step

def ripple_wave(f, start, period_mhz):
    ph = 2 * np.pi * ((f - start) / period_mhz)
    return 0.2 * np.cos(ph) + 0.1 * np.sin(2 * ph)


@pytest.mark.parametrize('window', WINDOWS)
def test_the_ripple_is_measured_and_removed_at_every_window(window):
    res = FS / window
    period = int(round(0.78e6 / res - 0.5))
    step_mhz = period * res / 1e6
    f = 100.0 + np.arange(int(120.0 / (res / 1e6))) * res / 1e6
    rng = np.random.RandomState(7)
    wave = ripple_wave(f, 100.0, step_mhz)
    y = -101.0 + wave + rng.randn(f.size) * 0.3
    yc, info = C.clean(f, y, 100.0, period, ripple=True, spurs=False, flatten=False)
    assert info['ripple'] == 'scan'
    taken = y - yc
    assert np.max(np.abs((taken - taken.mean()) - (wave - wave.mean()))) < 0.12, window
    assert np.std(yc + 101.0) < np.std(y + 101.0)


def test_a_calibration_ripple_of_another_point_width_is_not_used():
    res = 0.005
    period = 155
    f = 100.0 + np.arange(int(10.0 / res)) * res          # 10 MHz: too short to measure its own
    y = np.full(f.size, -101.0)
    old = {'period_bins': period, 'ripple_db': np.full(period, 0.3)}       # no ripple_bin_mhz
    _, info = C.clean(f, y, 100.0, period, profile=old, ripple=True, spurs=False, flatten=False)
    assert info['ripple'] is None
    new = dict(old, ripple_bin_mhz=res)
    _, info = C.clean(f, y, 100.0, period, profile=new, ripple=True, spurs=False, flatten=False)
    assert info['ripple'] == 'calibration'


def test_a_calibration_of_25_khz_points_keeps_working_without_the_new_key():
    f = 100.0 + np.arange(400) * 0.025
    y = np.full(f.size, -101.0)
    old = {'period_bins': 31, 'ripple_db': np.zeros(31)}
    _, info = C.clean(f, y, 100.0, 31, profile=old, ripple=True, spurs=False, flatten=False)
    assert info['ripple'] == 'calibration'


def test_a_new_calibration_keeps_the_width_of_its_points():
    res = 0.005
    f = 31.0 + np.arange(int(30.0 / res)) * res
    y = np.full(f.size, -101.0) + np.random.RandomState(8).randn(f.size) * 0.1
    prof = C.build_profile(f, y, 31.0, 155)
    assert prof['ripple_bin_mhz'] == pytest.approx(res)
    assert prof['period_bins'] == 155
    assert prof["ripple_db"].size == min(155, C.RIPPLE_CELLS_MAX)
