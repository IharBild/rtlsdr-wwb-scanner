# -*- coding: utf-8 -*-
"""Проверка перемера перегруженных плиток Airspy Mini на приёмнике (24.12.2026).

Без своих передатчиков: на высоких индексах усиления эфир сам перегружает участки. Антенна на входе, программа
сканера и другие SDR-программы закрыты. Из папки с исходниками, окружение wwb-py313:

    python tools\\qa_airspy_reread.py                  (около нескольких минут)
    python tools\\qa_airspy_reread.py --simulate       без приёмника (проверка самого скрипта)

Шесть сканов одних и тех же участков: индекс 15 (эталон), 19 и 21 без перемера и с перемером, снова 15
(насколько изменился сам эфир). Уровень сильных сигналов каждого скана сравнивается с эталоном с учётом разницы
усиления по таблице ступеней: 0 дБ — уровень верный, минус — приёмник сжал сигнал.

Результат: папка reread_<дата-время> (--out): report.txt, scans.npz, console_*.txt. Базу сканов и настройки
программы не меняет.
"""
from __future__ import print_function

import argparse
import datetime
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(1, HERE)

import numpy as np  # noqa: E402

import wwb_scanner  # noqa: E402
import qa_airspy_hw  # noqa: E402

# tiles that reached a peak of 0.45 and more at index 19-21 in the survey of 24.12.2026
RANGES = [[100.0, 112.0], [420.0, 434.0], [516.0, 530.0], [684.0, 696.0], [932.0, 944.0]]
REFERENCE = 15
RUNS = [('ref', 15, False), ('off19', 19, False), ('on19', 19, True),
        ('off21', 21, False), ('on21', 21, True), ('ref_again', 15, False)]
STRONG_DB = 20.0       # a point of the reference this far over the floor of its range is a strong signal


class RereadLab(qa_airspy_hw.AirspyLab):
    reread = False

    def config(self, *a, **kw):
        c = qa_airspy_hw.AirspyLab.config(self, *a, **kw)
        c['sampling']['auto_gain'] = self.reread
        c['sampling']['verify_peaks'] = self.reread
        c['scan_ranges'] = [list(r) for r in RANGES]
        return c


def strong_level_change(ref_f, ref_y, f, y, lo, hi):
    """(dB, points): power of ``y`` over the power of the reference in the strong points of the range; None when
    the range has fewer than 3 of them."""
    m = (ref_f >= lo) & (ref_f <= hi) & np.isfinite(ref_y)
    if m.sum() < 20:
        return None, 0
    strong = m & (ref_y > np.percentile(ref_y[m], 20) + STRONG_DB)
    if strong.sum() < 3:
        return None, int(strong.sum())
    other = np.interp(ref_f[strong], f[np.isfinite(y)], y[np.isfinite(y)])
    return float(10 * np.log10(np.sum(10 ** (other / 10)) / np.sum(10 ** (ref_y[strong] / 10)))), int(strong.sum())


def main():
    ap = argparse.ArgumentParser(description='Airspy Mini: check of the re-reading of clipped tiles')
    ap.add_argument('--simulate', action='store_true', help='no receiver: the stand-in of the tests')
    ap.add_argument('--out', default=os.getcwd(), help='folder for the result folder')
    args = ap.parse_args()

    outdir = os.path.join(args.out, 'reread_' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))
    os.makedirs(outdir)
    lines = []

    def say(text):
        print(text, flush=True)
        lines.append(text)
        with open(os.path.join(outdir, 'report.txt'), 'w', encoding='utf-8') as fh:
            fh.write('\n'.join(lines) + '\n')

    if not os.path.abspath(wwb_scanner.__file__).startswith(ROOT):
        say('FAIL: загружена не копия ветки, а %s' % wwb_scanner.__file__)
        return 1
    say('Код: %s' % os.path.dirname(wwb_scanner.__file__))
    try:
        from wwb_scanner.receivers import profile
        from wwb_scanner.scanner import gain_profile
        if args.simulate:
            qa_airspy_hw.install_stand_in()
        levels = gain_profile.airspy_levels()
        say('Порог перегрузки %.2f; ступени 15→19: %.2f дБ, 15→21: %.2f дБ'
            % (profile.AIRSPY_MINI.clip_level, levels[19] - levels[15], levels[21] - levels[15]))
        lab = RereadLab(outdir, simulate=False)
        scans = {}
        for name, index, reread in RUNS:
            lab.gain_index, lab.reread = index, reread
            s = lab.scan(name, RANGES[0][0], RANGES[-1][1])
            with open(os.path.join(outdir, 'console_%s.txt' % name), 'w', encoding='utf-8') as fh:
                fh.write(s['console'])
            say('%-9s индекс %2d, перемер %-4s: %.0f с, плиток %d/%d, перемерено %d, осталось перегруженных %d, '
                'ошибка %r%s' % (name, index, 'вкл' if reread else 'выкл', s['time'], s['processed'], s['tiles'],
                                 s['remeasured'], s['still_clipped'], s['error'], ', ЗАВИС' if s['hung'] else ''))
            if s['hung'] or s['error'] or s['aborted']:
                say('FAIL: скан %s не прошёл, дальше сравнивать нечего.' % name)
                return 1
            scans[name] = (index, np.asarray(s['f'], float), np.asarray(s['y'], float))
        np.savez_compressed(os.path.join(outdir, 'scans.npz'),
                            **{'%s_%s' % (n, k): v for n, (_, f, y) in scans.items() for k, v in (('f', f), ('y', y))})

        _, ref_f, ref_y = scans['ref']
        say('')
        say('Сильные сигналы, дБ относительно эталона (0 = верный уровень, минус = сжатие):')
        say('%-12s %6s ' % ('участок, МГц', 'точек') + ' '.join('%9s' % r[0] for r in RUNS[1:]))
        for lo, hi in RANGES:
            row, points = [], 0
            for name, index, _ in RUNS[1:]:
                _, f, y = scans[name]
                d, points = strong_level_change(ref_f, ref_y, f, y, lo, hi)
                row.append('%9s' % '-' if d is None else '%+9.2f' % (d - (levels[index] - levels[REFERENCE])))
            say('%5.0f-%-6.0f %6d ' % (lo, hi, points) + ' '.join(row))
        say('')
        say('Скрипт прошёл. Пришлите всю папку %s.' % outdir)
        return 0
    except Exception:
        say('FAIL:\n' + traceback.format_exc())
        return 1


if __name__ == '__main__':
    sys.exit(main())
