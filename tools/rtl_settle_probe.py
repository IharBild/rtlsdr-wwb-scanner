# -*- coding: utf-8 -*-
"""Сколько отсчётов после перестройки ещё не годятся (V23, этап 8).

Скан после перестройки выбрасывает NUM_SAMPLES_DISCARDED = 16384 отсчётов.
Этот замер показывает, сколько из них действительно содержат остатки прежней
частоты (или ещё не установившийся уровень). Он ничего не меняет: значение
меняется только по решению владельца.

Нужны две частоты с заметно разным уровнем эфира (разница от 6 дБ),
например несущая своего передатчика (--a) и пустое место (--b).

Запуск (программа сканера закрыта):
    python rtl_settle_probe.py --a 606.5 --b 500
Ключи: --gain 29.7 (дБ, фиксированное), --trials 20, --out ПАПКА,
       --simulate --sim-stale 3000 (без донгла, проверка самого скрипта).

Как считается: после перестройки читается READ отсчётов без сброса; запись
делится на блоки по BLOCK отсчётов, уровень каждого блока сравнивается с
уровнем второй половины записи. Ответ - конец последнего блока, который
отличается больше чем на порог. Точность - плюс-минус один блок (512 отсчётов).
Остатки с тем же уровнем, что и новая частота, этим способом не видны.

Python 3.11+. Код сканера берётся из установленного пакета.
"""
import argparse
import datetime
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = HERE if os.path.isdir(os.path.join(HERE, 'tests')) else os.path.dirname(HERE)

FS = 2.4e6
READ = 65536              # 27 ms at 2.4 MS/s
BLOCK = 512               # one USB packet of the dongle
SETTLE_BEFORE = 65536     # thrown away on the frequency we leave
MIN_THRESHOLD_DB = 1.0
SIGMAS = 5.0
MIN_STEP_DB = 6.0         # a smaller level difference tells nothing
DISCARDED_NOW = 16384


def block_levels(iq, block=BLOCK):
    n = iq.size // block
    x = np.asarray(iq[:n * block]).reshape(n, block)
    x = x - np.mean(x[n // 2:])                       # the DC offset of the tuner
    return 10. * np.log10(np.maximum(np.mean(np.abs(x) ** 2, axis=1), 1e-20))


def unsettled_samples(iq, block=BLOCK):
    """(samples until the level stays steady, level of the first block minus
    the steady level in dB). The first value is None when the level is not
    steady even in the first half of the record."""
    p = block_levels(iq, block)
    tail = p[p.size // 2:]
    ref = float(np.median(tail))
    half = tail.size // 2
    if abs(np.median(tail[:half]) - np.median(tail[half:])) > MIN_THRESHOLD_DB:
        return None, float(p[0] - ref)                # the level still drifts at the end
    spread = float(np.median(np.abs(tail - ref))) * 1.4826
    thr = max(MIN_THRESHOLD_DB, SIGMAS * spread)
    bad = np.flatnonzero(np.abs(p - ref) > thr)
    step = float(p[0] - ref)
    if not bad.size:
        return 0, step
    last = int(bad.max())
    if last >= p.size // 2:
        return None, step
    return (last + 1) * block, step


class SimDongle(object):
    """The simulator, with the first ``stale`` samples after a retune still
    from the frequency that was left. Loud above 550 MHz, quiet below."""

    def __init__(self, stale):
        sys.path.insert(0, os.path.join(KIT, 'tests'))
        self.stale = int(stale)
        self.sample_rate = FS
        self.gain = 29.7
        self._fc = None
        self._left = None
        self._rng = np.random.RandomState(5)

    def set_center_freq(self, f):
        if self._fc is not None and f != self._fc:
            self._left = (self._fc, self.stale)
        self._fc = f

    def _noise(self, f, n):
        rms = 0.3 if f > 550e6 else 0.02
        return (self._rng.randn(n) + 1j * self._rng.randn(n)) * (rms / np.sqrt(2))

    def read_samples(self, n):
        x = self._noise(self._fc, n)
        if self._left is not None:
            old, k = self._left
            k = min(k, n)
            x[:k] = self._noise(old, k)
            self._left = None
        return x

    def close(self):
        pass


def open_dongle(args):
    if args.simulate:
        return SimDongle(args.sim_stale)
    try:
        import wwb_scanner  # noqa: F401  (finds the dongle library)
    except ImportError:
        pass
    from wwb_scanner.receivers.librtlsdr import RtlSdr
    return RtlSdr()


def measure(sdr, a_hz, b_hz, trials):
    """{(from, to): [(samples or None, step dB), ...]}"""
    out = {(a_hz, b_hz): [], (b_hz, a_hz): []}
    for _ in range(trials):
        for src, dst in out:
            sdr.set_center_freq(src)
            sdr.read_samples(SETTLE_BEFORE)
            sdr.set_center_freq(dst)
            out[(src, dst)].append(unsettled_samples(sdr.read_samples(READ)))
    return out


def report(result, args):
    lines = ['rtl_settle_probe  %s' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M'),
             'sample rate %.1f MS/s, gain %.1f dB, %d trials, blocks of %d samples'
             % (FS / 1e6, args.gain, args.trials, BLOCK)]
    if args.simulate:
        lines.append('SIMULATOR: these numbers say nothing about a real dongle')
    worst, unsteady, steps = 0, 0, []
    for (src, dst), rows in result.items():
        got = [s for s, _ in rows if s is not None]
        unsteady += len(rows) - len(got)
        step = float(np.median([d for s, d in rows]))
        steps.append(abs(step))
        worst = max([worst] + got)
        lines += ['', '%.3f -> %.3f MHz, level of the first block %+.1f dB against the steady level'
                  % (src / 1e6, dst / 1e6, step),
                  '  samples until steady: ' + ' '.join('-' if s is None else str(s) for s, _ in rows)]
    lines.append('')
    if max(steps) < MIN_STEP_DB:
        lines.append('NOT CONCLUSIVE: the first block never differs by %.0f dB. Either the two frequencies '
                     'are about equally loud, or nothing of the old one is left after the retune. '
                     'Check the levels with a scan and choose frequencies %.0f dB or more apart.'
                     % (MIN_STEP_DB, MIN_STEP_DB))
    if unsteady:
        lines.append('%d reading(s) never became steady (a signal that changes?): marked "-"' % unsteady)
    lines.append('longest: %d samples (%.2f ms), resolution +-%d samples' % (worst, worst / FS * 1e3, BLOCK))
    lines.append('NUM_SAMPLES_DISCARDED = %d is not changed by this tool; the owner decides.' % DISCARDED_NOW)
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description='samples after a retune that are not steady yet')
    ap.add_argument('--a', type=float, required=True, help='first frequency, MHz')
    ap.add_argument('--b', type=float, required=True, help='second frequency, MHz')
    ap.add_argument('--gain', type=float, default=29.7)
    ap.add_argument('--trials', type=int, default=20)
    ap.add_argument('--out', default='.')
    ap.add_argument('--simulate', action='store_true')
    ap.add_argument('--sim-stale', type=int, default=3000)
    args = ap.parse_args(argv)
    sdr = open_dongle(args)
    try:
        sdr.sample_rate = FS
        sdr.gain = args.gain
        text = report(measure(sdr, args.a * 1e6, args.b * 1e6, args.trials), args)
    finally:
        sdr.close()
    print(text)
    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, 'rtl_settle_%s.txt' % datetime.datetime.now().strftime('%Y%m%d_%H%M%S'))
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text + '\n')
    print('written: %s' % path)
    return 0


if __name__ == '__main__':
    sys.exit(main())
