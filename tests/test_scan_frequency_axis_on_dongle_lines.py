"""Audit 06.12.2026, T-1: a mutation of the frequency axis survived the tests.

The dongle's own lines stand on k x 14.4 MHz (the sampling clock), so on hardware they
are an independent ruler for the axis: on 28 lines the error was mean -0.009 kHz, max
0.050 kHz (audit H2). The simulator test below does the same without hardware: tones on
k x 14.4 MHz and half a bin beside them, scans that start at different places (so the
tile seams move across the line), and the centre of gravity of the peak must sit on the
tone. A shift of the axis by any part of a bin moves that centre."""
import numpy as np
import pytest

import sim

BIN = 0.025          # MHz, the grid of a scan (window 96 at 2.4 MS/s)
LINES = [230.4, 259.2]     # k x 14.4 MHz; visible in a 25 kHz bin (audit H3B)
SHIFTS = [0.0, 0.113, 0.331]     # start of the scan moved by an odd step: other seam positions


def _centre(f, y, f0, span=0.075):
    """Centre of gravity (linear power) of the peak around f0, MHz."""
    m = np.abs(f - f0) <= span
    p = 10 ** (y[m] / 10.)
    p = p - np.median(10 ** (y / 10.))
    p = np.clip(p, 0, None)
    return float(np.sum(f[m] * p) / np.sum(p))


@pytest.mark.parametrize('offset_khz', [0.0, 12.5])
@pytest.mark.parametrize('shift', SHIFTS)
def test_tone_on_a_dongle_line_sits_on_its_frequency(monkeypatch, tmpdir, shift, offset_khz):
    tones = [line + offset_khz / 1000. for line in LINES[:1]]
    air = sim.Air(noise=0.03)
    for t in tones:
        air.tone(t * 1e6, 0.05)
    start = 228.0 + shift
    scanner, _sdr, _dt = sim.run_scan(monkeypatch, tmpdir, start, start + 6.0, sdr_kwargs={'air': air})
    f, y = sim.spectrum_arrays(scanner)
    for t in tones:
        fc = _centre(f, y, t)
        err_khz = (fc - t) * 1000.
        print('T-1 start %.3f tone %.4f: centre error %.3f kHz' % (start, t, err_khz))
        # a bin is 25 kHz; the measured error on hardware is below 0.1 kHz
        assert abs(err_khz) < 1.5, err_khz


def test_both_lines_of_the_audit_in_one_scan(monkeypatch, tmpdir):
    """230.4 and 259.2 MHz (the lines H3B and the seam tests use) in one scan."""
    air = sim.Air(noise=0.03)
    for t in LINES:
        air.tone((t + 0.0125) * 1e6, 0.05)
    scanner, _sdr, _dt = sim.run_scan(monkeypatch, tmpdir, 228.0, 262.0, sdr_kwargs={'air': air})
    f, y = sim.spectrum_arrays(scanner)
    for t in LINES:
        err_khz = (_centre(f, y, t + 0.0125) - (t + 0.0125)) * 1000.
        print('T-1 two-line scan, line %.1f: %.3f kHz' % (t, err_khz))
        assert abs(err_khz) < 1.5, err_khz
