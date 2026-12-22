# -*- coding: utf-8 -*-
"""Замеры на ПК для DSP-5 и DSP-11 (V23.6, TODO-HW: на донгле не запускался).

Запуск (программа сканера закрыта; окружение wwb-py313 активно), из папки с исходниками:

    python tools\\qa_v236_pc.py dsp5            DSP-5: перекрёстное переключение входа и режекторов V4 внутри плитки
    python tools\\qa_v236_pc.py dsp11           DSP-11: дрейф пола и частоты спура с холодного старта донгла
    python tools\\qa_v236_pc.py --simulate dsp5  без донгла (проверка самого скрипта)

DSP-5 (терминатор 50 Ом на входе, ~5 минут): сканы 240-260 и 105-120 МГц с Start на целое МГц, повтор того же и
Start со сдвигом 100 кГц. Если драйвер V4 переключает тракт внутри плитки, на частотах переключения (28,8 и 250 МГц,
2,2; 85-112; 172-242 МГц) пол двух сканов со сдвигом отличается. Скрипт печатает диапазоны, где разница больше шума.

DSP-11 (терминатор; перед замером донгл должен остыть: выньте его из USB минимум на 30 минут, вставьте и сразу
запустите скрипт): раз в 3 минуты (--every) в течение 45 минут (--minutes) скан 470-480 МГц и узкое окно на
489,6 МГц (spur_probe): уровень пола и смещение спура в Гц (кварц греется -> частота уходит). Итог: сколько дБ и ppm
ушло и через сколько минут донгл «устоялся».

Результат: папка qa_v236_<режим>_<дата-время> рядом со скриптом (report.txt + данные). Пришлите её. Ничего не пишет
в базу сканов программы и не меняет настройки.
"""
from __future__ import print_function

import argparse
import datetime
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

LINES = []
MIN_REGION_POINTS = 4        # a region is this many neighbouring points that differ
MIN_THRESHOLD_DB = 1.0
LIB_HINT = (' Библиотека librtlsdr не загрузилась: запустите скрипт в той же консоли и тем же python, '
            'что и qa_v235_pc.py (окружение wwb-py313 активно), донгл вставлен, программа сканера закрыта.')


def say(text=''):
    print(text, flush=True)
    LINES.append(text)


def _khz(f):
    return np.rint(np.asarray(f, dtype=np.float64) * 1000.).astype(np.int64)


def shifted_differences(fa, ya, fb, yb, fa2, ya2):
    """Compare scan A with scan B (Start shifted) on the frequencies both have, against the noise between A and
    its repeat A2. Returns {'common': points compared, 'threshold_db', 'regions': [(MHz from, MHz to, mean dB,
    worst dB), ...]} - regions of MIN_REGION_POINTS or more neighbouring points where |B - A| is above the
    threshold, which is the larger of 1 dB and twice the 95th percentile of |A2 - A|."""
    ka, kb, ka2 = _khz(fa), _khz(fb), _khz(fa2)
    ya, yb, ya2 = (np.asarray(v, dtype=np.float64) for v in (ya, yb, ya2))
    both, ia, ib = np.intersect1d(ka, kb, return_indices=True)
    out = {'common': int(both.size), 'threshold_db': MIN_THRESHOLD_DB, 'regions': []}
    c2, j1, j2 = np.intersect1d(ka, ka2, return_indices=True)
    if c2.size:
        noise = np.abs(ya2[j2] - ya[j1])
        noise = noise[np.isfinite(noise)]
        if noise.size:
            out['threshold_db'] = max(MIN_THRESHOLD_DB, 2. * float(np.percentile(noise, 95)))
    if both.size < MIN_REGION_POINTS:
        return out
    d = yb[ib] - ya[ia]
    bad = np.isfinite(d) & (np.abs(d) > out['threshold_db'])
    step = max(int(np.median(np.diff(both))), 1) if both.size > 1 else 25
    i = 0
    while i < both.size:
        if not bad[i]:
            i += 1
            continue
        j = i
        while j + 1 < both.size and bad[j + 1] and both[j + 1] - both[j] <= 2 * step:
            j += 1
        if j - i + 1 >= MIN_REGION_POINTS:
            seg = d[i:j + 1]
            out['regions'].append((both[i] / 1000., both[j] / 1000., float(np.mean(seg)),
                                   float(seg[np.argmax(np.abs(seg))])))
        i = j + 1
    return out


def summarize_drift(rows, f_mhz):
    """``rows``: [(minute, floor dBFS/Hz, spur offset Hz), ...]. Change first -> last, in dB, Hz and ppm, and the
    minute after which every row is within 0.2 dB and 20 Hz of the last one."""
    rows = list(rows)
    first, last = rows[0], rows[-1]
    out = {'floor_change_db': last[1] - first[1], 'offset_change_hz': last[2] - first[2]}
    out['offset_change_ppm'] = out['offset_change_hz'] / float(f_mhz)         # Hz per MHz = ppm
    settled = None
    for k in range(len(rows) - 1, -1, -1):
        if abs(rows[k][1] - last[1]) <= 0.2 and abs(rows[k][2] - last[2]) <= 20.:
            settled = rows[k][0]
        else:
            break
    out['settled_after_min'] = settled
    return out


def floor_db(y):
    y = np.asarray(y, dtype=np.float64)
    y = y[np.isfinite(y)]
    return float(np.median(y)) if y.size else float('nan')


def probe_offset_hz(f_mhz, simulate):
    """Offset of the peak near ``f_mhz`` from nominal (Hz) with tools/spur_probe.py, None when it gave none."""
    if simulate:
        return -100.
    r = subprocess.run([sys.executable, os.path.join(HERE, 'spur_probe.py'), '%.1f' % f_mhz, '--gain', '29.7',
                        '--seconds', '2'], capture_output=True, text=True)
    m = re.search(r'^\s*%.3f\s+([+-]?\d+)\s*Hz' % f_mhz, r.stdout, re.M)
    return float(m.group(1)) if m else None


def run_dsp5(lab, outdir, simulate):
    ranges = [(240.0, 260.0), (105.0, 120.0)]
    ok = True
    for lo, hi in ranges:
        a = lab.scan('a_%g' % lo, lo, hi, clean=False)
        a2 = lab.scan('a_repeat_%g' % lo, lo, hi, clean=False)
        b = lab.scan('b_%g_shift100k' % lo, lo + 0.1, hi, clean=False)
        failed = [s for s in (a, a2, b) if s['hung'] or s['error'] or s['aborted']]
        for s in failed:
            say('FAIL скан %s: ошибка=%r завис=%s прерван=%s' % (s['name'], s['error'], s['hung'], s['aborted']))
        if failed:
            ok = False
            say('DSP-5 %g-%g МГц: замер не удался, сравнивать нечего (результат не означает «разницы нет»).%s'
                % (lo, hi, LIB_HINT if any('librtlsdr' in str(s['error']) for s in failed) else ''))
            continue
        r = shifted_differences(a['f'], a['y'], b['f'], b['y'], a2['f'], a2['y'])
        say('DSP-5 %g-%g МГц: общих точек %d, порог %.2f дБ (шум между повторами), областей разницы: %d'
            % (lo, hi, r['common'], r['threshold_db'], len(r['regions'])))
        for rlo, rhi, mean, worst in r['regions']:
            say('   %.3f-%.3f МГц: в среднем %+.1f дБ, наибольшая %+.1f дБ' % (rlo, rhi, mean, worst))
        if not r['regions']:
            say('   пол со сдвигом Start не отличается от пола без сдвига: переключения внутри плитки не видно')
    say('')
    if not ok:
        say('Итог: ЕСТЬ FAIL, замер не состоялся (см. выше).')
        return ok
    say('Итог: %s. Области разницы означают, что при другом Start плитки режутся иначе и тракт внутри плитки'
        ' меняется: пришлите папку, решим, нужен ли вес 0 за границей тракта.' % ('скрипт прошёл' if ok else 'ЕСТЬ FAIL'))
    return ok


def run_dsp11(lab, outdir, simulate, minutes, every):
    rows = []
    t0 = time.time()
    k = 0
    while True:
        s = lab.scan('drift_%02d' % k, 470.0, 480.0, clean=False)
        if s['hung'] or s['error'] or s['aborted']:
            say('FAIL скан %s: ошибка=%r. Замер не удался.%s' % (s['name'], s['error'],
                                                               LIB_HINT if 'librtlsdr' in str(s['error']) else ''))
            return False
        off = probe_offset_hz(489.6, simulate)
        minute = 0. if k == 0 else (time.time() - t0) / 60.
        rows.append((round(minute, 1), floor_db(s['y']), off if off is not None else float('nan')))
        say('%5.1f мин: пол %.2f dBFS/Hz, смещение спура 489,6 МГц %s Гц'
            % (rows[-1][0], rows[-1][1], 'нет' if off is None else '%+.0f' % off))
        k += 1
        if (time.time() - t0) / 60. + every / 2. > minutes or simulate and k >= 3:
            break
        if not simulate:
            time.sleep(max(0., t0 + k * every * 60. - time.time()))
    good = [r for r in rows if np.isfinite(r[2])]
    if len(good) >= 2:
        sm = summarize_drift(good, 489.6)
        say('')
        say('За %.0f мин: пол %+.2f дБ; спур %+.0f Гц (%+.2f ppm); устоялся после %s мин.'
            % (good[-1][0], sm['floor_change_db'], sm['offset_change_hz'], sm['offset_change_ppm'],
               '?' if sm['settled_after_min'] is None else '%.0f' % sm['settled_after_min']))
    with open(os.path.join(outdir, 'drift.csv'), 'w', encoding='utf-8') as f:
        f.write('minute;floor_dBFS_Hz;spur_offset_Hz\n')
        for r in rows:
            f.write('%s;%s;%s\n' % r)
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mode', choices=['dsp5', 'dsp11'])
    ap.add_argument('--simulate', action='store_true', help='без донгла (проверка скрипта)')
    ap.add_argument('--minutes', type=float, default=45.)
    ap.add_argument('--every', type=float, default=3.)
    ap.add_argument('--out', default=None)
    a = ap.parse_args(argv)
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    outdir = a.out or os.path.join(HERE, 'qa_v236_%s_%s' % (a.mode, stamp))
    os.makedirs(outdir, exist_ok=True)
    import qa_hw
    lab = qa_hw.Lab(outdir, simulate=a.simulate)
    say('V23.6 %s, %s%s' % (a.mode, stamp, ' (имитатор)' if a.simulate else ''))
    if not a.simulate:
        input('\n>>> Поставьте ТЕРМИНАТОР 50 Ом на вход донгла%s.\n    Потом нажмите Enter... '
              % (' (донгл должен быть холодным: вынут из USB не меньше 30 минут)' if a.mode == 'dsp11' else ''))
    ok = run_dsp5(lab, outdir, a.simulate) if a.mode == 'dsp5' else run_dsp11(lab, outdir, a.simulate, a.minutes, a.every)
    with open(os.path.join(outdir, 'report.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(LINES) + '\n')
    say('Папка с результатом: %s' % outdir)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
