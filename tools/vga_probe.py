# -*- coding: utf-8 -*-
"""Замер: что даёт перенос усиления из LNA и микшера в VGA (владелец 22.12.2026).

Нужна пробная DLL scanner-v9: папка drivers/rtlsdr-scanner-v9 из архива тега v23.6 (30.12.2026 убрана);
программа сканера закрыта, антенна на обычном месте.

    python tools/vga_probe.py                        частоты по умолчанию
    python tools/vga_probe.py --freqs 482,522,602    свои центры плиток, МГц
    python tools/vga_probe.py --vga 10,11 --rounds 6
    python tools/vga_probe.py --simulate             без донгла (проверка скрипта)

Базовый вариант - обычная ступень сканера (33,8 дБ, VGA код 8). Остальные:
VGA выше, а LNA и микшер ниже, так что сумма номинально та же. Варианты
чередуются (по кругу вперёд и назад), чтобы изменения эфира делились поровну.

Столбцы (все против базового):
    уровень  - на сколько изменились общие пики: реальное изменение усиления
    пол      - на сколько изменился шумовой пол (медиана плитки)
    С/Ш      - на сколько изменилось превышение общих пиков над полом (+ лучше)
    пропали  - пики базового, которых здесь нет (ложные продукты или потерянные слабые)
    новые    - пики, которых не было в базовом
    клип     - доля отсчётов на краю АЦП

Таблица дБ для VGA снята на 928 МГц на другом тюнере (S. Markgraf): на вашем
донгле настоящие значения другие, поэтому смотрите столбец "уровень".
Скрипт ничего не настраивает в сканере; в конце донгл возвращается к обычной
ступени (VGA код 8).
"""
from __future__ import print_function

import argparse
import datetime
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = HERE if os.path.isdir(os.path.join(HERE, 'tests')) else os.path.dirname(HERE)

FS = 2.4e6
DISCARD = 16384
READ = 262144               # 109 ms at 2.4 MS/s, per combination and round
NPERSEG = 1024              # 2.3 kHz bins
KEEP_HZ = (50e3, 0.9e6)     # away from DC, inside the flat part of the tile
PEAK_DB = 10.0              # a peak is this much over the floor of the tile ...
GONE_DB = 7.0               # ... and is missing only below this (no flicker at the threshold)
NEAR = 2                    # bins: the same peak
DEFAULT_FREQS = '474,546,602,666,800,950'
DEFAULT_VGA = '9,10,11,12'
CSV_COLUMNS = ('fc_mhz', 'step_db', 'lna', 'mix', 'vga', 'floor_db', 'peaks', 'd_level_db', 'd_floor_db',
               'd_snr_db', 'gone', 'new', 'clip')

# cumulative VGA gain of the codes 0..15, dB (table of tuner_r82xx.c)
VGA_DB = (-4.7, -2.1, 0.5, 3.5, 7.7, 11.2, 13.6, 14.9, 16.3, 19.5, 23.1, 26.5, 30.0, 33.7, 37.2, 40.8)
VGA_BASE = 8                # the code of the 29 gain steps


class NoControl(RuntimeError):
    """The loaded library has no separate LNA / mixer / VGA control."""


class Tuner(object):
    """The scanner-v9 control."""

    def get(self, sdr):
        from wwb_scanner import scan_dll
        return scan_dll.get_gain_ext(sdr)

    def set(self, sdr, lna, mix, vga):
        from wwb_scanner import scan_dll
        return scan_dll.set_gain_ext(sdr, lna, mix, vga)


class SimTuner(object):
    """--simulate: the VGA adds to the gain of the simulated dongle."""

    def __init__(self):
        self.step = None

    def get(self, sdr):
        self.step = sdr.gain
        return (10, 9, VGA_BASE)

    def set(self, sdr, lna, mix, vga):
        sdr._gain = self.step + VGA_DB[vga] - VGA_DB[VGA_BASE]
        return True


def combinations(gains, gain, vgas):
    """[(gain step, VGA code)], the scanner's own setting first: for a higher
    VGA code the step (LNA + mixer) that keeps the sum closest to ``gain``."""
    combos = [(min(gains, key=lambda g: abs(g - gain)), VGA_BASE)]
    base = combos[0][0]
    for vga in vgas:
        extra = VGA_DB[vga] - VGA_DB[VGA_BASE]
        step = min(gains, key=lambda g: abs(g - (base - extra)))
        if vga != VGA_BASE and abs(step + extra - base) <= 2.0:
            combos.append((step, vga))
        elif vga != VGA_BASE:
            print('VGA %d left out: no gain step near %.1f dB' % (vga, base - extra))
    return combos


def peaks(db, floor):
    """Bins of the narrow peaks over floor + PEAK_DB, the strongest first."""
    import numpy as np
    found = []
    for i in np.argsort(db)[::-1]:
        if db[i] <= floor + PEAK_DB:
            break
        i = int(i)
        # a top of its own, not a bin on the side of a stronger signal
        if db[i] >= db[max(0, i - 2 * NEAR):i + 2 * NEAR + 1].max() and all(abs(i - j) > 2 * NEAR for j in found):
            found.append(i)
    return found


def compare(base, other):
    """``other`` against ``base`` (PSD in dB on the same bins)."""
    import numpy as np
    floor_b, floor_o = float(np.median(base)), float(np.median(other))

    def top(db, i):
        return float(db[max(0, i - NEAR):i + NEAR + 1].max())
    levels, snrs, gone = [], [], 0
    for i in peaks(base, floor_b):
        level = top(other, i)
        if level <= floor_o + GONE_DB:
            gone += 1
            continue
        levels.append(level - float(base[i]))
        snrs.append((level - floor_o) - (float(base[i]) - floor_b))
    new = sum(1 for i in peaks(other, floor_o) if top(base, i) <= floor_b + GONE_DB)
    return {'d_floor_db': floor_o - floor_b,
            'd_level_db': float(np.median(levels)) if levels else None,
            'd_snr_db': float(np.median(snrs)) if snrs else None,
            'gone': gone, 'new': new}


def _spectrum(samples):
    """Linear PSD of the kept bins, in order of frequency."""
    import numpy as np
    from wwb_scanner.scanner import psd
    from wwb_scanner.scanner.windows import get_window
    f, p = psd.welch(np.asarray(samples), FS, get_window('hann', NPERSEG), NPERSEG)
    keep = (np.abs(f) >= KEEP_HZ[0]) & (np.abs(f) <= KEEP_HZ[1])
    order = np.argsort(f[keep])
    return p[keep][order]


def measure(sdr, freqs, gain, vgas, rounds, tuner=None):
    """One row per centre frequency and combination. The dongle is left at
    the scanner's own gain step (VGA code 8)."""
    import numpy as np
    from wwb_scanner.scanner.sample_processing import clip_ratio, run_with_timeout, READ_TIMEOUT
    tuner = tuner or Tuner()

    def call(fn, *a):
        return run_with_timeout(fn, READ_TIMEOUT, *a)
    gains = sorted(g / 10. for g in sdr.get_gains())
    combos = combinations(gains, gain, vgas)
    base_step = combos[0][0]
    call(setattr, sdr, 'gain', base_step)
    if tuner.get(sdr) is None:
        raise NoControl('this dongle library has no separate LNA / mixer / VGA control: install the trial '
                        'DLL scanner-v9 first - its folder with install_dll.py is in the archive of the tag v23.6')
    rows = []
    try:
        for fc in freqs:
            call(sdr.set_center_freq, fc * 1e6)
            power = [None] * len(combos)
            clip = [0.0] * len(combos)
            codes = [None] * len(combos)
            for n in range(rounds):
                order = range(len(combos))
                for k in (order if n % 2 == 0 else reversed(order)):
                    step, vga = combos[k]
                    call(setattr, sdr, 'gain', step)          # LNA and mixer of this step, VGA 8
                    lna, mix, _ = tuner.get(sdr)
                    if tuner.set(sdr, lna, mix, vga) is not True:
                        raise RuntimeError('the dongle refused LNA %d, mixer %d, VGA %d' % (lna, mix, vga))
                    codes[k] = (lna, mix)
                    call(sdr.read_samples, DISCARD)
                    x = np.asarray(call(sdr.read_samples, READ))
                    p = _spectrum(x)
                    power[k] = p if power[k] is None else power[k] + p
                    clip[k] = max(clip[k], float(clip_ratio(x)))
            db = [10. * np.log10(np.maximum(p / rounds, 1e-30)) for p in power]
            for k, (step, vga) in enumerate(combos):
                floor = float(np.median(db[k]))
                row = {'fc_mhz': fc, 'step_db': step, 'lna': codes[k][0], 'mix': codes[k][1], 'vga': vga,
                       'floor_db': floor, 'peaks': len(peaks(db[k], floor)), 'clip': clip[k]}
                row.update(compare(db[0], db[k]))
                rows.append(row)
            print_tile(rows[-len(combos):])
    finally:
        call(setattr, sdr, 'gain', base_step)                 # VGA code 8 again
    return rows


def _num(v, form='%+6.1f'):
    return '     -' if v is None else form % v


def print_tile(rows):
    base = rows[0]
    print('\n%.3f MHz: base %.1f dB (LNA %d, mixer %d, VGA 8), floor %.1f dBFS per bin, %d peak(s)'
          % (base['fc_mhz'], base['step_db'], base['lna'], base['mix'], base['floor_db'], base['peaks']))
    print('  VGA  step  LNA mix | уровень    пол    С/Ш | пики пропали новые |  клип')
    for r in rows:
        print('  %3d %5.1f  %3d %3d |  %s %s %s |  %3d    %4d  %4d | %.3f%%'
              % (r['vga'], r['step_db'], r['lna'], r['mix'], _num(r['d_level_db']), _num(r['d_floor_db']),
                 _num(r['d_snr_db']), r['peaks'], r['gone'], r['new'], 100 * r['clip']), flush=True)


def write_csv(path, rows):
    with io.open(path, 'w', encoding='utf-8') as fh:
        fh.write(','.join(CSV_COLUMNS) + '\n')
        for r in rows:
            fh.write(','.join('' if r[c] is None else ('%.6g' % r[c]) for c in CSV_COLUMNS) + '\n')


def main(argv=None):
    ap = argparse.ArgumentParser(description='LNA / mixer against VGA gain (DLL scanner-v9)')
    ap.add_argument('--freqs', default=DEFAULT_FREQS, help='tile centres, MHz (default %(default)s)')
    ap.add_argument('--gain', type=float, default=33.8, help='the gain step of the scanner (default %(default)s)')
    ap.add_argument('--vga', default=DEFAULT_VGA, help='VGA codes to try (default %(default)s)')
    ap.add_argument('--rounds', type=int, default=4)
    ap.add_argument('--simulate', action='store_true')
    ap.add_argument('--out', default=HERE, help='folder of the CSV (default: next to the script)')
    args = ap.parse_args(argv)
    freqs = [float(v) for v in args.freqs.split(',') if v.strip()]
    vgas = [int(v) for v in args.vga.split(',') if v.strip()]
    if not freqs or any(v < 0 or v > 15 for v in vgas) or args.rounds < 1:
        ap.error('--freqs needs a frequency, --vga codes 0..15, --rounds 1 or more')
    import wwb_scanner  # noqa: F401  (finds the DLL)
    tuner = None
    if args.simulate:
        sys.path.insert(0, os.path.join(KIT, 'tests'))
        import conftest  # noqa: F401
        import sim
        from wwb_scanner import scan_dll
        scan_dll._cache['lib'] = None
        air = sim.Air(noise=0.003)
        air.tone(474.3e6, 0.05).tone(601.6e6, 0.3).band(665.6e6, 666.4e6, 0.05)
        sdr = sim.FakeRtlSdr(air=air, gain_affects=True)
        tuner = SimTuner()
    else:
        from wwb_scanner.receivers.librtlsdr import RtlSdr
        sdr = RtlSdr()
    try:
        sdr.sample_rate = FS
        rows = measure(sdr, freqs, args.gain, vgas, args.rounds, tuner)
    except NoControl as exc:
        print(exc)
        return 2
    finally:
        sdr.close()
    path = os.path.join(args.out, 'vga_probe_%s%s.csv' % (datetime.datetime.now().strftime('%Y%m%d-%H%M%S'),
                                                          '_SIM' if args.simulate else ''))
    write_csv(path, rows)
    print('\nsaved %s' % path)
    return 0


if __name__ == '__main__':
    sys.exit(main())
