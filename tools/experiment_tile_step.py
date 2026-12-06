"""Experiment 4.2 (plan V23.2, offline, not part of a release): can the step of the tiles grow
from 0.775 MHz if the bins near the centre of a tile weigh more when the overlaps are merged?

Runs the simulator (tests/sim.py, no dongle) for several steps and for two weightings
(none / a cosine taper over the kept bins) and prints, per case:
  tiles   number of tiles of a 6 MHz scan (time is proportional to it)
  tone    spread (max - min) of the level of one tone put at 8 places of a tile, dB   (K2: <= 0.5)
  ripple  peak-to-peak of the floor folded on the period of the step, dB                (K5: <= 0.5)
  floor   spread of the median floor over the tile centres, dB                          (K6: <= 0.3)
The simulator has no model of the tuner's IF filter, so a result here is a first answer only;
the test on recorded IQ (tools/record_iq.py) and on the dongle (P7) is still needed.

    python tools/experiment_tile_step.py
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

FS = 2.4e6
STEPS_MHZ = (0.775, 0.85, 0.9)       # the program limits the step to 0.9 MHz at 2.4 MS/s (holes above)
START = 600.0


def _taper(frequencies, center_hz, half_hz):
    x = (np.asarray(frequencies, float) * 1e6 - center_hz) / half_hz
    return 0.05 + 0.95 * np.cos(np.clip(x, -1, 1) * np.pi / 2) ** 2


def _scan(step_mhz, weighted, air, start, end):
    from wwb_scanner.scanner import main
    mp = pytest.MonkeyPatch()
    tmp = py.path.local(tempfile.mkdtemp(prefix='exp42_'))
    try:
        if weighted:
            orig = main.Scanner._tile_kwargs

            def kw(self, sample_set):
                d = orig(self, sample_set)
                half = step_mhz * 1e6 * 1.0          # the weight falls to the floor 1 step from the centre
                d['weight'] = np.asarray(d['weight'], float) * _taper(d['frequency'], d['center_frequency'], half)
                return d
            mp.setattr(main.Scanner, '_tile_kwargs', kw)
        scanner, _sdr, _t = sim.run_scan(mp, tmp, start, end, sdr_kwargs={'air': air},
                                         overlap=2 * step_mhz * 1e6 / FS)
        f, y = sim.spectrum_arrays(scanner)
        return scanner, f, y
    finally:
        mp.undo()


def measure(step_mhz, weighted):
    tiles = 0
    levels = []
    for k in range(8):                                # one tone at 8 places of a tile
        # on the 25 kHz grid (a tone between two bins loses up to ~1 dB by itself, not by the tiles)
        pos = START + 2.0 + round(k * step_mhz / 8 / 0.025) * 0.025
        air = sim.Air(noise=0.03)
        air.tone(pos * 1e6, 0.05)
        sc, f, y = _scan(step_mhz, weighted, air, START, START + 4.0)
        tiles = len(sc.sample_collection.sample_sets)
        m = np.abs(f - pos) < 0.05
        levels.append(float(y[m].max()))
    air = sim.Air(noise=0.03)
    sc, f, y = _scan(step_mhz, weighted, air, START, START + 6.0)
    y0 = y - np.median(y)
    phase = np.mod(f - START, step_mhz) / step_mhz
    bins = np.minimum((phase * 16).astype(int), 15)
    folded = np.array([np.median(y0[bins == b]) for b in range(16)])
    centres = START + step_mhz * np.arange(1, int(6.0 / step_mhz) - 1)
    meds = [float(np.median(y[np.abs(f - c) < step_mhz / 2])) for c in centres]
    return {'tiles': tiles, 'tone': max(levels) - min(levels),
            'ripple': float(folded.max() - folded.min()), 'floor': max(meds) - min(meds)}


def main():
    print('%-8s %-9s %6s %8s %8s %8s' % ('step', 'weight', 'tiles', 'tone dB', 'ripple', 'floor'))
    base = None
    for step in STEPS_MHZ:
        for weighted in (False, True):
            r = measure(step, weighted)
            base = base or r['tiles']
            print('%-8s %-9s %6d %8.2f %8.2f %8.2f   (%.0f %% of the tiles of 0.775)' % (
                step, 'taper' if weighted else 'none', r['tiles'], r['tone'], r['ripple'], r['floor'],
                100. * r['tiles'] / base))
            sys.stdout.flush()


if __name__ == '__main__':
    main()
