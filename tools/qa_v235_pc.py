# -*- coding: utf-8 -*-
"""Проверка V23.5 на ПК с донглом: терминатор и антенна, БЕЗ включённых передатчиков (V23.5, TODO-HW).

Запуск (программа сканера закрыта; окружение wwb-py313 активно), из папки с исходниками:
    python tools\\qa_v235_pc.py

Скрипт сам просит поменять терминатор на антенну (нажмите Enter). Всего около 10 минут.
  1. терминатор: 3 скана 470-480 МГц (Start 470.000 два раза и 470.010) - сетка 25 кГц и пол (DSP-6);
  2. терминатор: spur_probe 489.6 518.4 547.2 576.0 на 3 с (повторяемость спура);
  3. антенна: скан 400-700 МГц, файлы csv (WWB), csv (WSM), sdb2, sdb3 и проверка, что они читаются (DSP-1..9);
  4. антенна: spur_probe на 3 с.
Результат: папка qa_v235_report_<дата-время> рядом со скриптом: report.txt, файлы скана, spur_*.txt.
Заархивируйте папку, пришлите; файлы scan_antenna_wwb.csv / .sdb2 / .sdb3 / _wsm.csv откройте в WWB и WSM
и напишите, открылись ли они и выглядит ли скан нормально.
Ничего не пишет в базу сканов программы и не меняет настройки.
    python tools\\qa_v235_pc.py --simulate     без донгла, на имитаторе (проверка самого скрипта)
"""
from __future__ import print_function

import argparse
import datetime
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import numpy as np  # noqa: E402

LINES = []


def say(text=''):
    print(text, flush=True)
    LINES.append(text)


def verdict(tag, level, text):
    say('%-5s %-4s %s' % (tag, level, text))


def off_grid_khz(f_mhz):
    k = np.asarray(f_mhz, float) * 1000. / 25.
    return float(np.max(np.abs(k - np.round(k)))) * 25. if k.size else float('nan')


def floor_db(y):
    y = np.asarray(y, float)
    y = y[np.isfinite(y)]
    return float(np.median(y)) if y.size else float('nan')


def check_scan(tag, s):
    ok = not s['hung'] and not s['error'] and not s['aborted']
    verdict(tag, 'PASS' if ok else 'FAIL', 'скан %s: %.0f с, %d точек, ошибка=%r, завис=%s, прерван=%s'
            % (s['name'], s['time'], len(s['f']), s['error'], s['hung'], s['aborted']))
    return ok


def probe(outdir, name, simulate):
    if simulate:
        return
    path = os.path.join(HERE, 'spur_probe.py')
    out = os.path.join(outdir, 'spur_%s.txt' % name)
    r = subprocess.run([sys.executable, path, '489.6', '518.4', '547.2', '576.0', '--gain', '29.7', '--seconds', '3'],
                       capture_output=True, text=True)
    with open(out, 'w', encoding='utf-8') as f:
        f.write(r.stdout + r.stderr)
    say('spur_probe (%s):' % name)
    for line in (r.stdout or r.stderr).splitlines():
        say('   ' + line)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--simulate', action='store_true', help='без донгла (проверка скрипта)')
    ap.add_argument('--out', default=None)
    a = ap.parse_args(argv)
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    outdir = a.out or os.path.join(HERE, 'qa_v235_report_' + stamp)
    os.makedirs(outdir, exist_ok=True)
    import qa_hw
    lab = qa_hw.Lab(outdir, simulate=a.simulate)

    def wait(text):
        if a.simulate:
            return
        input('\n>>> %s\n    Потом нажмите Enter... ' % text)

    say('V23.5, проверка на ПК, %s%s' % (stamp, ' (имитатор)' if a.simulate else ''))
    try:
        import wwb_scanner
        say('программа: %s' % getattr(wwb_scanner, '__file__', '?'))
    except ImportError:
        pass

    # ---- 1-2: terminator
    wait('Поставьте ТЕРМИНАТОР 50 Ом на вход донгла.')
    t0 = lab.scan('term_470000', 470.0, 480.0, clean=True)
    t0b = lab.scan('term_470000_again', 470.0, 480.0, clean=True)
    t1 = lab.scan('term_470010', 470.01, 480.0, clean=True)
    say('')
    ok = all(check_scan('T1', s) for s in (t0, t0b, t1))
    for s in (t0, t0b, t1):
        g = off_grid_khz(s['f'])
        verdict('T2', 'PASS' if g < 0.5 else 'FAIL',
                'сетка 25 кГц, %s: максимум отхода точки от сетки %.3f кГц (ждём меньше 0,5)' % (s['name'], g))
    base, repeat, shifted = floor_db(t0['y']), floor_db(t0b['y']), floor_db(t1['y'])
    spread = abs(base - repeat)
    diff = abs(shifted - base)
    verdict('T3', 'PASS' if diff <= max(0.5, 2 * spread) else 'WARN',
            'пол (медиана, dBFS/Hz): Start 470.000 %.2f и %.2f (разброс повтора %.2f дБ), Start 470.010 %.2f, '
            'разница %.2f дБ' % (base, repeat, spread, shifted, diff))
    probe(outdir, 'terminator', a.simulate)

    # ---- 3-4: antenna
    wait('Снимите терминатор и подключите АНТЕННУ (передатчики микрофонов и ушных мониторов выключены).')
    ant = lab.scan('antenna_400_700', 400.0, 700.0, clean=True, auto_gain=True)
    say('')
    ok &= check_scan('A1', ant)
    sc = ant['scanner']
    coll = sc.sample_collection
    note = getattr(coll, 'overload_note', '') or ''
    tiles = list(coll.sample_sets.values())
    high = sum(1 for t in tiles if (getattr(t, 'high_ratio', 0.) or 0.) >= 0.01)
    say('A2   INFO примечание скана: %s' % (note or '(нет)'))
    say('A2   INFO плиток с долей отсчётов выше 0,7 FS не меньше 1 %%: %d из %d' % (high, len(tiles)))
    info = ant.get('cleanup') or {}
    say('A3   INFO очистка: спуров скрыто %s, оставлено %s, своих линий %s'
        % (len(info.get('spurs_removed') or []), len(info.get('spurs_kept') or []),
           len(info.get('own_lines_hidden') or [])))
    verdict('A4', 'PASS' if not info.get('unhidden') else 'FAIL',
            'скрытые спуры в файлы не возвращаются (ключ export_spurs_raw выключен): точек возврата %d'
            % len(info.get('unhidden') or []))

    spectrum = sc.spectrum
    files = {
        'scan_antenna_wwb.csv': dict(frequency_format='khz'),
        'scan_antenna_wsm.csv': dict(frequency_format='wsm'),
        'scan_antenna.sdb2': {},
        'scan_antenna.sdb3': {},
    }
    from wwb_scanner.file_handlers.importers import BaseImporter
    for name, kw in files.items():
        path = os.path.join(outdir, name)
        try:
            spectrum.export_to_file(filename=path, **kw)
            size = os.path.getsize(path)
            back = BaseImporter.import_file(path)
            n = len(np.asarray(back.sample_data.frequency))
            verdict('A5', 'PASS' if size > 0 and n > 100 else 'FAIL', '%s: %d байт, обратно прочитано %d точек' % (name, size, n))
        except Exception as exc:                      # a report must say what failed, not stop
            verdict('A5', 'FAIL', '%s: %r' % (name, exc))
            ok = False
    probe(outdir, 'antenna', a.simulate)

    say('')
    say('Итог: %s. Вручную: откройте scan_antenna_wwb.csv / scan_antenna.sdb2 / scan_antenna.sdb3 в Shure WWB '
        'и scan_antenna_wsm.csv в Sennheiser WSM, напишите, открылись ли они и нормален ли вид.'
        % ('скрипт прошёл без отказов' if ok else 'ЕСТЬ FAIL, см. выше'))
    with open(os.path.join(outdir, 'report.txt'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(LINES) + '\n')
    say('Папка с результатом: %s' % outdir)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
