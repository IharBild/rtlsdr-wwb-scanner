# -*- coding: utf-8 -*-
"""Замер частот дискретизации RTL-SDR с точной сеткой 25 кГц (V23.6, пункт 8), с отчётом.

Запуск из папки набора, программа сканера закрыта, донгл RTL-SDR с обычной антенной:
    python tools/qa_rate_bench.py              2400 (как сейчас), 2550, 2560 и 2875 кГц, ~6 мин, без вопросов
    python tools/qa_rate_bench.py --rates 2400,2050,2550
    python tools/qa_rate_bench.py --simulate   без донгла (проверка самого скрипта)

Зачем: окно следует за скоростью (window = 96 x fs / 2,4 МС/с), и точки получаются ровно по 25 кГц только когда
fs / 25 кГц целое число: 2,05 / 2,4 / 2,55 / 2,875 МС/с. При 2,56 МС/с точка 25,098 кГц. Выше 2,4 МС/с фильтр
ПЧ RTL-SDR остаётся 2,4 МГц, а USB может терять отсчёты (выше 2,56 МС/с чаще). Скрипт сравнивает по одному и тому
же диапазону 470-560 МГц: время скана, шаг точек, пол (20-й процентиль), потерянные плитки и разброс двух
сканов одной скорости; порядок A B C D D C B A, чтобы дрейф эфира не попал на одну скорость.
Потерю отсчётов напрямую измерить нельзя: о ней говорит поднявшийся пол или потерянные плитки (косвенно).
Результат: папка qa_rate_report_<дата-время> (report.md, CSV). Только чтение эфира.
"""
from __future__ import print_function

import argparse
import datetime
import io
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import qa_hw as Q  # noqa: E402

REF_RATE_HZ = 2.4e6
REF_WINDOW = 96
DEFAULT_RATES_KHZ = (2400, 2550, 2560, 2875)
FLOOR_SHIFT_MAX_DB = 0.5       # TODO-HW: guessed, one receiver
SPREAD_EXTRA_MAX_DB = 0.3      # TODO-HW
GAIN_MIN_PCT = 3.


def window_for(fs_hz):
    """The window of the scanner at this rate (config.effective_window with the window size 96)."""
    return max(8, int(round(REF_WINDOW * fs_hz / REF_RATE_HZ)))


def exact_25(fs_hz):
    """True when the points lie exactly 25 kHz apart: the rate is a whole number of 25 kHz."""
    k = fs_hz / 25000.
    return abs(k - round(k)) < 1e-9


def bin_khz(f_mhz):
    import numpy as np
    f = np.asarray(f_mhz, float)
    return float(np.median(np.diff(f))) * 1e3


def verdict(base, row):
    """(status, text) of one rate against the first one (2400)."""
    if row['missing'] > base['missing']:
        return 'FAIL', 'потеряно плиток: %d против %d' % (row['missing'], base['missing'])
    shift = row['floor'] - base['floor']
    if shift > FLOOR_SHIFT_MAX_DB:
        return 'WARN', 'пол выше на %.2f дБ (порог %.1f): возможна потеря отсчётов' % (shift, FLOOR_SHIFT_MAX_DB)
    if row['spread'] > base['spread'] + SPREAD_EXTRA_MAX_DB:
        return 'WARN', 'разброс двух сканов %.2f дБ против %.2f дБ' % (row['spread'], base['spread'])
    gain = 100. * (base['time'] - row['time']) / base['time']
    if gain >= GAIN_MIN_PCT:
        return 'PASS', 'быстрее на %.1f %%, пол %+.2f дБ' % (gain, shift)
    return 'INFO', 'время %+.1f %%, пол %+.2f дБ: выигрыша нет' % (-gain, shift)


def run(lab, rates_khz):
    import numpy as np
    order = list(rates_khz) + list(reversed(rates_khz))
    runs = {r: [] for r in rates_khz}
    for r in order:
        s = lab.scan('rate_%d' % r, 470, 560, sweeps=20, sample_rate=r * 1e3)
        if s['hung'] or s['error']:
            Q.result('B1', 'FAIL', 'скан при %d кГц' % r, 'завис %s, ошибка %r' % (s['hung'], s['error']))
            return None
        runs[r].append(s)
    rows = {}
    for r, ss in runs.items():
        n = min(x['y'].size for x in ss)
        a, b = ss[0]['y'][:n], ss[-1]['y'][:n]
        rows[r] = dict(time=float(np.median([x['time'] for x in ss])), floor=float(np.mean([Q.floor_level(x['y']) for x in ss])),
                       spread=float(np.percentile(np.abs(a - b), 95)), missing=max(len(x['missing']) for x in ss),
                       bin=bin_khz(ss[0]['f']), tiles=ss[0]['tiles'], overload=max(len(x['overload']) for x in ss))
        lab.save(ss[0], 'rate_%d' % r)
    return rows


def report(rows, rates_khz):
    base = rows[rates_khz[0]]
    for r in rates_khz:
        row = rows[r]
        info = 'окно %d, точка %.3f кГц (%s), плиток %d, время %.1f с, пол %.2f дБFS/Гц' % (
            window_for(r * 1e3), row['bin'], 'ровно 25' if exact_25(r * 1e3) else 'не 25', row['tiles'],
            row['time'], row['floor'])
        if r == rates_khz[0]:
            Q.result('B1', 'INFO', 'базовая скорость %d кГц' % r, info)
            continue
        st, why = verdict(base, row)
        if r > 2560 and st == 'PASS':
            why += '; выше 2560 кГц потеря отсчётов вероятнее на других ПК и USB-кабелях'
        Q.result('B1', st, 'скорость %d кГц против %d кГц' % (r, rates_khz[0]), '%s; %s' % (info, why))


def main():
    ap = argparse.ArgumentParser(description='Замер частот дискретизации с сеткой 25 кГц')
    ap.add_argument('--rates', default=','.join(str(r) for r in DEFAULT_RATES_KHZ))
    ap.add_argument('--simulate', action='store_true')
    ap.add_argument('--out', default=None)
    args = ap.parse_args()
    args.no_antenna = False
    args.quick = False
    rates = [int(x) for x in args.rates.split(',')]
    started = datetime.datetime.now()
    outdir = args.out or os.path.join(Q.KIT, 'qa_rate_report_' + started.strftime('%Y%m%d-%H%M%S'))
    os.makedirs(outdir, exist_ok=True)
    log = io.open(os.path.join(outdir, 'console.txt'), 'w', encoding='utf-8')
    sys.stdout = Q.Tee(sys.__stdout__, log)
    sys.stderr = Q.Tee(sys.__stderr__, log)
    print('Отчёт: %s' % outdir)
    try:
        Q.check_environment(args)
        lab = Q.Lab(outdir, simulate=args.simulate)
        if Q.h1_dongle(lab) is None or any(r[0] == 'H1' and r[1] == 'FAIL' for r in Q.RESULTS):
            print('Донгл не работает - замер пропущен.')
        else:
            Q.h0_warmup(lab, seconds=20 if args.simulate else 90)
            rows = run(lab, rates)
            if rows:
                report(rows, rates)
    except KeyboardInterrupt:
        Q.result('X', 'WARN', 'прервано пользователем (Ctrl+C)')
    finally:
        Q.started_ts = time.time() - (datetime.datetime.now() - started).total_seconds()
        counts = Q.write_report(outdir, args, started)
        print('\nГотово: %s' % ', '.join('%s %d' % kv for kv in sorted(counts.items())))
        print('Заархивируйте папку %s и пришлите.' % outdir)
        sys.stdout = sys.__stdout__
        log.close()
    os._exit(0)


if __name__ == '__main__':
    main()
