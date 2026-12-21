"""Experiment K-4 (21.12.2026, offline, not part of a release): can the real step between two gains be
estimated from the scan itself, from a stretch that is read at both gains (the edge of two bands of the
"Own gain per band" scan)?

Runs the simulator (tests/sim.py, no dongle): the same stretch is scanned at gain A and at gain B; the dongle
model gives a real step that differs from the nominal one (``gain_error``) and a floor of its own (``rx_noise``).
Two estimates of the step B - A, both from the levels of the two scans:
  floor   median difference of ALL points (what the noise floor gives)
  signal  median difference of the points that stand more than MARGIN_DB over the floor in BOTH scans,
          and are not strong enough to compress (below the top of the tuner's range)
and prints them next to the nominal step and the real one. The simulator has no tuner filter, no spurs and no
real compression curve: a first answer only (needs recorded IQ or the dongle, TODO-HW).

    python tools/experiment_gain_overlap.py
"""
import os
import sys
import tempfile

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(HERE, '..', 'tests'))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import sim                                    # noqa: E402
import py                                     # noqa: E402

START, END = 600.0, 603.0
MARGIN_DB = 10.0              # a point counts as a signal when it is this far over the floor in both scans
G_A, G_B = 29.7, 40.2         # nominal step 10.5 dB


def scan(gain, air, **sdr):
    mp = pytest.MonkeyPatch()
    tmp = py.path.local(tempfile.mkdtemp(prefix='expk4_'))
    try:
        kw = dict(air=air, gain_affects=True)
        kw.update(sdr)
        scanner, _s, _t = sim.run_scan(mp, tmp, START, END, sdr_kwargs=kw, gain=gain)
        return sim.spectrum_arrays(scanner)
    finally:
        mp.undo()


def estimates(air, **sdr):
    f, ya = scan(G_A, air, **sdr)
    f2, yb = scan(G_B, air, **sdr)
    n = min(f.size, f2.size)
    f, ya, yb = f[:n], ya[:n], yb[:n]
    d = yb - ya
    floor_a, floor_b = np.percentile(ya, 20), np.percentile(yb, 20)
    sig = (ya > floor_a + MARGIN_DB) & (yb > floor_b + MARGIN_DB)
    return {'floor': float(np.median(d)),
            'signal': float(np.median(d[sig])) if sig.any() else float('nan'),
            'points': int(sig.sum())}


def air_with_carriers(noise=0.003):
    air = sim.Air(noise=noise)
    for k, amp in enumerate((0.004, 0.008, 0.016, 0.03)):
        air.tone((START + 0.4 + 0.6 * k) * 1e6, amp)
    return air


def per_carrier(air, **sdr):
    """Apparent step of every carrier (peak of the two scans) and how far it stands over the floor at gain B."""
    f, ya = scan(G_A, air, **sdr)
    _f2, yb = scan(G_B, air, **sdr)
    n = min(f.size, _f2.size)
    f, ya, yb = f[:n], ya[:n], yb[:n]
    floor_b = np.percentile(yb, 20)
    rows = []
    for tone_hz, amp in air.tones:
        m = np.abs(f - tone_hz / 1e6) < 0.05
        rows.append((amp, float(yb[m].max() - floor_b), float(yb[m].max() - ya[m].max())))
    return rows


def main():
    nominal = G_B - G_A
    cases = [
        ('ideal dongle, real step = nominal', {}, 0.0),
        ('real step 4 dB below nominal (V4 below 300 MHz, VHF-like)',
         {'gain_error': lambda fc, g: -0.4 * (g - G_A) if g > G_A else 0.0}, -0.4 * nominal),
        ('same, plus noise of the dongle after the gain (rx_noise 0.01)',
         {'gain_error': lambda fc, g: -0.4 * (g - G_A) if g > G_A else 0.0, 'rx_noise': 0.01}, -0.4 * nominal),
        ('ideal step, noise of the dongle after the gain (rx_noise 0.01)', {'rx_noise': 0.01}, 0.0),
    ]
    print('nominal step %.1f dB; MARGIN %.0f dB' % (nominal, MARGIN_DB))
    print('%-64s %8s %8s %8s %8s %6s' % ('case', 'real', 'floor', 'signal', 'err sig', 'points'))
    for name, sdr, delta in cases:
        e = estimates(air_with_carriers(), **sdr)
        real = nominal + delta
        print('%-64s %8.2f %8.2f %8.2f %8.2f %6d' % (name, real, e['floor'], e['signal'],
                                                     e['signal'] - real, e['points']))


    print()
    print('tuner compression (sim.Lna, k3 = 2): apparent step of each carrier, ideal step %.1f dB' % nominal)
    print('%10s %18s %14s' % ('amplitude', 'over floor at B, dB', 'apparent, dB'))
    for amp, over, app in per_carrier(air_with_carriers(), lna=sim.Lna(k3=2.0)):
        print('%10.3f %18.1f %14.2f' % (amp, over, app))


if __name__ == '__main__':
    main()
