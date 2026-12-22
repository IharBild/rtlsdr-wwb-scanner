# -*- coding: utf-8 -*-
"""Замеры на ПК для DSP-5 и DSP-11 на Airspy Mini (V23.6, TODO-HW: на Airspy не запускался).

Вариант tools/qa_v236_pc.py для Airspy Mini. Запуск (программа сканера и другие SDR-программы закрыты;
окружение wwb-py313 активно), из папки с исходниками:

    python tools\\qa_v236_pc_airspy.py dsp5            DSP-5: сканы со сдвигом Start на 100 кГц
    python tools\\qa_v236_pc_airspy.py dsp11           DSP-11: дрейф пола и линии 480 МГц с холодного старта
    python tools\\qa_v236_pc_airspy.py --simulate dsp5  без приёмника (проверка самого скрипта)

Терминатор 50 Ом на входе Airspy. Приёмник: профиль airspy_mini, 6 МС/с, усиление --gain (индекс 0-21, по
умолчанию 15, как в программе).

DSP-5 (~5 минут): сканы 240-260 и 105-120 МГц с Start на целое МГц, повтор того же и Start со сдвигом 100 кГц.
Скрипт печатает диапазоны, где пол двух сканов со сдвигом отличается больше шума между повторами. Переключения
тракта, как у драйвера V4 (28,8 и 250 МГц, режекторы), у Airspy нет: замер проверяет, что сдвиг Start пол не меняет.

DSP-11 (перед замером приёмник должен остыть: выньте его из USB минимум на 30 минут, вставьте и сразу запустите
скрипт): раз в 3 минуты (--every) в течение 45 минут (--minutes) скан 470-490 МГц. Печатаются уровень пола и
высота собственной линии на 480 МГц (кратна и 24, и 30 МГц, 21.12.2026) над полом рядом. СМЕЩЕНИЕ ЧАСТОТЫ линии
в Гц здесь НЕ измеряется: узкого окна для Airspy в наборе нет (spur_probe.py читает только RTL-SDR); у кварца
Airspy Mini поправка мала, но числа нет (TODO-HW).

Результат: папка qa_v236_airspy_<режим>_<дата-время> рядом со скриптом (report.txt, drift.csv или scan_*.csv по точкам). Пришлите её. Ничего
не пишет в базу сканов программы и не меняет настройки.
"""
from __future__ import print_function

import argparse
import datetime
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

import qa_v236_pc as base  # noqa: E402
from qa_v236_pc import floor_db, say, shifted_differences  # noqa: E402,F401

LINE_MHZ = 480.0
SETTLE_DB = 0.2        # a row is "settled" when floor and line are within this of the last row


def line_over_floor(f, y, line_mhz, half_mhz=0.05):
    """Peak within ``half_mhz`` of the line over the median of the points 0.3-0.6 MHz away (dB); NaN when the scan
    does not cover both."""
    f, y = np.asarray(f, dtype=np.float64), np.asarray(y, dtype=np.float64)
    near = np.abs(f - line_mhz) <= half_mhz
    side = (np.abs(f - line_mhz) > 0.3) & (np.abs(f - line_mhz) <= 0.6)
    near &= np.isfinite(y)
    side &= np.isfinite(y)
    if near.sum() < 1 or side.sum() < 4:
        return float('nan')
    return float(y[near].max() - np.median(y[side]))


def summarize_levels(rows):
    """``rows``: [(minute, floor dBFS/Hz, line dB over floor), ...]. Change first -> last, the span (largest minus
    smallest) of floor and line over the whole run, and the minute after which every row is within SETTLE_DB of the
    median of the last third of the rows (not of the last row alone: one odd last row made a steady run look unsettled,
    owner's Airspy run 22.12.2026)."""
    rows = list(rows)
    first, last = rows[0], rows[-1]
    tail = rows[-max(2, len(rows) // 3):]
    ref_floor = float(np.median([r[1] for r in tail]))
    ref_line = float(np.median([r[2] for r in tail]))
    out = {'floor_change_db': last[1] - first[1], 'line_change_db': last[2] - first[2],
           'floor_span_db': max(r[1] for r in rows) - min(r[1] for r in rows),
           'line_span_db': max(r[2] for r in rows) - min(r[2] for r in rows)}
    settled = None
    for k in range(len(rows) - 1, -1, -1):
        if abs(rows[k][1] - ref_floor) <= SETTLE_DB + 1e-9 and abs(rows[k][2] - ref_line) <= SETTLE_DB + 1e-9:
            settled = rows[k][0]
        else:
            break
    out['settled_after_min'] = settled
    return out


def levels_in(f, y, lo_mhz, hi_mhz):
    """[(MHz, level), ...] of the scan points from ``lo_mhz`` to ``hi_mhz`` (for the report on a difference region)."""
    f, y = np.asarray(f, dtype=np.float64), np.asarray(y, dtype=np.float64)
    m = (f >= lo_mhz - 1e-9) & (f <= hi_mhz + 1e-9)
    return [(float(a), float(b)) for a, b in zip(f[m], y[m])]


def save_scan_csv(outdir, name, f, y):
    """Writes the scan points (MHz;dBFS_Hz) to ``<outdir>/scan_<name>.csv`` and returns the path."""
    path = os.path.join(outdir, 'scan_%s.csv' % name)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('MHz;dBFS_Hz\n')
        for a, b in zip(np.asarray(f, dtype=np.float64), np.asarray(y, dtype=np.float64)):
            fh.write('%.3f;%.3f\n' % (a, b))
    return path


def _failed(s):
    return s['hung'] or s['error'] or s['aborted']


def run_dsp5(lab, outdir):
    ok = True
    for lo, hi in [(240.0, 260.0), (105.0, 120.0)]:
        a = lab.scan('a_%g' % lo, lo, hi, clean=False)
        a2 = lab.scan('a_repeat_%g' % lo, lo, hi, clean=False)
        b = lab.scan('b_%g_shift100k' % lo, lo + 0.1, hi, clean=False)
        failed = [s for s in (a, a2, b) if _failed(s)]
        for s in failed:
            say('FAIL скан %s: ошибка=%r завис=%s прерван=%s' % (s['name'], s['error'], s['hung'], s['aborted']))
        if failed:
            ok = False
            say('DSP-5 %g-%g МГц: замер не удался, сравнивать нечего (результат не означает «разницы нет»).' % (lo, hi))
            continue
        for s in (a, a2, b):
            save_scan_csv(outdir, s['name'], s['f'], s['y'])
        r = shifted_differences(a['f'], a['y'], b['f'], b['y'], a2['f'], a2['y'])
        say('DSP-5 %g-%g МГц: общих точек %d, порог %.2f дБ (шум между повторами), областей разницы: %d'
            % (lo, hi, r['common'], r['threshold_db'], len(r['regions'])))
        for rlo, rhi, mean, worst in r['regions']:
            say('   %.3f-%.3f МГц: в среднем %+.1f дБ, наибольшая %+.1f дБ' % (rlo, rhi, mean, worst))
            for (mhz, la), (_, la2), (_, lb) in zip(levels_in(a['f'], a['y'], rlo, rhi),
                                                    levels_in(a2['f'], a2['y'], rlo, rhi),
                                                    levels_in(b['f'], b['y'], rlo, rhi)):
                say('      %.3f МГц: A %.2f, повтор A %.2f, B (Start +100 кГц) %.2f dBFS/Hz' % (mhz, la, la2, lb))
        if not r['regions']:
            say('   пол со сдвигом Start не отличается от пола без сдвига')
    say('')
    say('Итог: %s' % ('скрипт прошёл. Области разницы, если есть, пришлите папкой.' if ok
                      else 'ЕСТЬ FAIL, замер не состоялся (см. выше).'))
    return ok


def run_dsp11(lab, outdir, simulate, minutes, every):
    rows = []
    t0 = time.time()
    k = 0
    while True:
        s = lab.scan('drift_%02d' % k, 470.0, 490.0, clean=False)
        if _failed(s):
            say('FAIL скан %s: ошибка=%r. Замер не удался.' % (s['name'], s['error']))
            return False
        minute = 0. if k == 0 else (time.time() - t0) / 60.
        line = line_over_floor(s['f'], s['y'], LINE_MHZ)
        rows.append((round(minute, 1), floor_db(s['y']), line))
        say('%5.1f мин: пол %.2f dBFS/Hz, линия %g МГц над полом %s дБ'
            % (rows[-1][0], rows[-1][1], LINE_MHZ, 'нет' if not np.isfinite(line) else '%+.1f' % line))
        k += 1
        if (time.time() - t0) / 60. + every / 2. > minutes or simulate and k >= 3:
            break
        if not simulate:
            time.sleep(max(0., t0 + k * every * 60. - time.time()))
    good = [r for r in rows if np.isfinite(r[2])]
    if len(good) >= 2:
        sm = summarize_levels(good)
        say('')
        say('За %.0f мин: пол первый-последний %+.2f дБ, разброс %.2f дБ; линия %+.2f дБ, разброс %.2f дБ; устоялся '
            'после %s мин. Смещение частоты не измерялось.'
            % (good[-1][0], sm['floor_change_db'], sm['floor_span_db'], sm['line_change_db'], sm['line_span_db'],
               '?' if sm['settled_after_min'] is None else '%.0f' % sm['settled_after_min']))
    else:
        say('Линия %g МГц в сканах не найдена: дрейф линии не посчитан (пол смотрите в таблице).' % LINE_MHZ)
    with open(os.path.join(outdir, 'drift.csv'), 'w', encoding='utf-8') as f:
        f.write('minute;floor_dBFS_Hz;line_over_floor_dB\n')
        for r in rows:
            f.write('%s;%s;%s\n' % r)
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mode', choices=['dsp5', 'dsp11'])
    ap.add_argument('--simulate', action='store_true', help='без приёмника (проверка скрипта)')
    ap.add_argument('--gain', type=int, default=15)
    ap.add_argument('--minutes', type=float, default=45.)
    ap.add_argument('--every', type=float, default=3.)
    ap.add_argument('--out', default=None)
    a = ap.parse_args(argv)
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    outdir = a.out or os.path.join(HERE, 'qa_v236_airspy_%s_%s' % (a.mode, stamp))
    os.makedirs(outdir, exist_ok=True)
    import qa_airspy_hw
    if a.simulate:
        qa_airspy_hw.install_stand_in()
    lab = qa_airspy_hw.AirspyLab(outdir, simulate=False)
    lab.gain_index = a.gain
    say('V23.6 Airspy %s, %s%s' % (a.mode, stamp, ' (заглушка libairspy)' if a.simulate else ''))
    if not a.simulate:
        input('\n>>> Поставьте ТЕРМИНАТОР 50 Ом на вход Airspy Mini%s.\n    Потом нажмите Enter... '
              % (' (приёмник должен быть холодным: вынут из USB не меньше 30 минут)' if a.mode == 'dsp11' else ''))
    ok = run_dsp5(lab, outdir) if a.mode == 'dsp5' else run_dsp11(lab, outdir, a.simulate, a.minutes, a.every)
    with open(os.path.join(outdir, 'report.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(base.LINES) + '\n')
    say('Папка с результатом: %s' % outdir)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
