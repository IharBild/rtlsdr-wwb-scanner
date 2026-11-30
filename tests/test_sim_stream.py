"""V23 stage 8c, item 3: the simulator hands out samples in blocks, at rates up
to 240 MS/s, and the level of a tone in the power density is known.

A tone of amplitude A at the centre of a bin, Welch with window w (psd.welch,
density): the segment FFT there is A * sum(w), the density
|X|^2 / (fs * sum(w^2)), so

    level = 20 log10 A + 10 log10(sum(w)^2 / sum(w^2)) - 10 log10 fs   [dBFS/Hz]

White complex noise of total power s^2 has the density s^2 / fs.
"""
import itertools
import tracemalloc

import numpy as np
import pytest

import sim
from wwb_scanner.scanner import psd, windows
from wwb_scanner.scanner.config import window_size_for

RATES = (2.4e6, 24e6, 61.44e6, 240e6)
FC = 500e6


def tone_level_db(amp, window, fs):
    return (20 * np.log10(amp) + 10 * np.log10(window.sum() ** 2 / (window * window).sum())
            - 10 * np.log10(fs))


@pytest.mark.parametrize('fs', RATES)
@pytest.mark.parametrize('name', ['hann', 'blackmanharris', 'flattop'])
def test_level_of_a_tone(fs, name):
    n = window_size_for(fs)
    w = np.asarray(windows.get_window(name, n))
    k = n // 5                                       # the centre of a bin
    air = sim.Air(noise=0.).tone(FC + k * fs / n, 0.05)
    x = np.concatenate(list(air.stream(FC, fs, block=4096, total=64 * n, seed=3)))
    p = psd.welch(x, fs, w)[1]
    assert int(np.argmax(p)) == k
    assert abs(10 * np.log10(p[k]) - tone_level_db(0.05, w, fs)) < 1e-6


@pytest.mark.parametrize('fs', (2.4e6, 240e6))
def test_level_of_the_noise(fs):
    n = window_size_for(fs)
    x = np.concatenate(list(sim.Air(noise=0.01).stream(FC, fs, block=65536, total=256 * n, seed=1)))
    p = psd.welch(x, fs, windows.get_window('hann', n))[1]
    assert abs(10 * np.log10(p.mean() / (0.01 ** 2 / fs))) < 0.05


def test_blocks_join_into_one_signal():
    air = sim.Air(noise=0.).tone(FC + 1.2345e6, 0.3).tone(FC - 77.7e3, 0.1)
    one = next(air.stream(FC, 24e6, block=10000, total=10000, seed=5))
    parts = list(air.stream(FC, 24e6, block=999, total=10000, seed=5))
    assert [p.size for p in parts] == [999] * 10 + [10]
    assert np.allclose(np.concatenate(parts), one, rtol=0, atol=1e-9)


def test_blocks_are_made_when_asked_for():
    tracemalloc.start()
    try:
        stream = sim.Air(noise=0.01).tone(FC + 1e6, 0.1).stream(FC, 240e6, block=65536)
        got = sum(b.size for b in itertools.islice(stream, 400))     # 0.11 s of signal
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert got == 400 * 65536 and peak < 20e6, peak


def test_noise_bands_are_not_streamed():
    with pytest.raises(ValueError):
        next(sim.Air().band(499e6, 501e6, 0.1).stream(FC, 24e6, block=1024))
