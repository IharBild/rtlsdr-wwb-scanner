# -*- coding: utf-8 -*-
"""Проверка на железе: Airspy Mini (Windows 11), с отчётом. Автоматически, без вопросов.

Запуск из папки набора, программа сканера и другие SDR-программы закрыты, Airspy с обычной антенной:
    python tools/qa_airspy_hw.py                 всё (~20 мин)
    python tools/qa_airspy_hw.py --quick         короче: один темп, без повторов и без замера хвоста
    python tools/qa_airspy_hw.py --gain 15       индекс sensitivity 0-21 (по умолчанию 15, как в программе)
    python tools/qa_airspy_hw.py --simulate      без приёмника, на заглушке libairspy (проверка самого скрипта)

Что проверяется:
  A1  перечисление приёмников: время 5 раз против лимита 10 с (PR #6, TODO-HW)
  A2  короткий скан 470-480: приёмник открылся, плитки прочитаны, ошибок нет
  A3  скан 470-790 на 6 и 3 МС/с: время, плитки, пропуски, перегрузка (в т. ч. вердикт «Overload»)
  A4  повторяемость: три скана подряд, разброс уровней по точкам с сигналом
  A5  собственные линии на кратных 6 МГц: видны ли остатки при включённой чистке (17.12, 16.12)
  A6  tools/airspy_probe.py на 6 и 3 МС/с: хвост после перестройки, потери отсчётов, загрузка, пик |I|,|Q|
Усиление по полосам (K-4) на Airspy не работает (нет повторного чтения плитки): не проверяется.
Антенну не откручивать. Настройки, калибровки и база сканов не меняются.

Результат: папка qa_airspy_report_<дата-время> (report.md, CSV сканов, airspy-probe.md). Заархивируйте и пришлите.
Python 3.11+, код сканера берётся из папки набора; нужна библиотека libairspy (drivers/README.md).
"""
from __future__ import print_function

import argparse
import datetime
import io
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import qa_hw as Q  # noqa: E402
import qa_v236_hw as V  # noqa: E402

result = Q.result
guard = Q.guard


class AirspyLab(Q.Lab):
    """The usual lab, but the scans are made with the Airspy Mini profile."""
    gain_index = 15
    rate = 6.0e6

    def config(self, *a, **kw):
        kw.pop('sample_rate', None)
        c = Q.Lab.config(self, *a, sample_rate=self.rate, **kw)
        c['device'] = {'profile': 'airspy_mini', 'gain': float(self.gain_index)}
        c['sampling'].pop('samples_per_sweep', None)
        c['sampling'].pop('window_size', None)
        c['sampling'].pop('sweeps_per_scan', None)
        c['sampling'].pop('sweep_overlap_ratio', None)
        return c


def install_stand_in():
    """--simulate: libairspy replaced by the stand-in of the tests."""
    sys.path.insert(0, Q.TESTS)
    import conftest  # noqa: F401
    import sim
    from fake_airspy import FakeAirspyLib
    from wwb_scanner.receivers import airspy
    from wwb_scanner.scanner import sdrwrapper
    air = sim.Air(noise=0.002)
    for lo in (474.19, 490.19, 554.19, 698.19):
        air.band(lo * 1e6, (lo + 7.62) * 1e6, 0.05)
    air.tone(600.0e6, 0.2)
    lib = FakeAirspyLib(air=air)

    class Backend(object):
        def __call__(self, serial_number=None, device_index=None):
            return airspy.AirspyReceiver(serial_number, device_index, lib=lib)

        def get_device_serial_addresses(self):
            return airspy.serial_numbers(lib)
    sdrwrapper.Airspy = Backend()
    airspy.available_serial_numbers = lambda: airspy.serial_numbers(lib)
    return lib


@guard('A1', 'перечисление приёмников')
def a1_listing(args):
    from wwb_scanner.receivers import airspy
    times = []
    for _ in range(5):
        t0 = time.time()
        found = airspy.available_serial_numbers()
        times.append(time.time() - t0)
    limit = 10.
    try:
        from wwb_scanner.ui.pyside import device_config
        limit = float(device_config.LIST_TIMEOUT_S)
    except Exception:
        pass
    result('A1', 'PASS' if (found and max(times) < limit / 2) else ('WARN' if found else 'FAIL'),
           'перечисление Airspy, 5 раз',
           'найдено %d (%s), время %s с, лимит программы %.0f с' % (
               len(found), ', '.join('%s' % (s,) for s in found), ' / '.join('%.2f' % t for t in times), limit))
    return found


@guard('A2', 'короткий скан')
def a2_smoke(lab):
    s = lab.scan('a2_smoke', 470, 480)
    ok = s['tiles'] > 0 and s['processed'] == s['tiles'] and not s['error'] and not s['hung']
    result('A2', 'PASS' if ok else 'FAIL', 'Airspy: короткий скан 470-480',
           'плиток %d/%d; время %.1f с; ошибка %r; библиотека: %s' % (
               s['processed'], s['tiles'], s['time'], s['error'], s['lib']))
    return ok


def _scan_info(s):
    return 'время %.0f с, плиток %d/%d, пропущено %d, перегружено %d, не снято в итоге %d, ошибка %r' % (
        s['time'], s['processed'], s['tiles'], len(s['missing']), len(s['overload']), s['still_clipped'], s['error'])


@guard('A3', 'скан 470-790')
def a3_scans(lab, args):
    out = {}
    for rate in ((6.0e6,) if args.quick else (6.0e6, 3.0e6)):
        lab.rate = rate
        s = lab.scan('a3_%dMS' % (rate / 1e6), 470, 790)
        out[rate] = s
        bad = s['hung'] or s['error'] or s['missing']
        ov = ('; перегрузка: %s' % ', '.join('%s' % (o,) for o in s['overload'][:4])) if s['overload'] else ''
        result('A3', 'FAIL' if bad else 'PASS', 'скан 470-790 на %g МС/с' % (rate / 1e6), _scan_info(s) + ov)
        try:
            lab.save(s, 'scan_%dMS' % (rate / 1e6))
        except Exception as exc:
            print('export failed: %r' % (exc,))
    lab.rate = 6.0e6
    return out


# 21.12.2026: V4 gave 7.2 dB between scans, Airspy 4.2 dB in the same air; 5 dB is a guess
A4_P95_MAX_DB = 5.   # TODO-HW


@guard('A4', 'повторяемость')
def a4_repeat(lab, first):
    import numpy as np
    runs = [first] + [lab.scan('a4_%d' % k, 470, 790) for k in (2, 3)]
    n = min(r['y'].size for r in runs)
    Y = np.array([r['y'][:n] for r in runs])
    med = np.median(Y, axis=0)
    sig = med >= np.percentile(med, 20) + 10.
    spread = np.abs(Y - med)[:, sig]
    p95 = float(np.percentile(spread, 95))
    result('A4', 'PASS' if p95 < A4_P95_MAX_DB else 'WARN', 'повторяемость трёх сканов 470-790 на 6 МС/с',
           'по %d точкам с сигналом: медиана отклонения от медианы %.2f дБ, 95 %% %.2f дБ, макс %.1f дБ; время %s с '
           '(PASS: 95 %% меньше %.0f дБ, порог угадан; эфир тоже меняется)' % (
               int(sig.sum()), float(np.median(spread)), p95, float(spread.max()), A4_P95_MAX_DB,
               ' / '.join('%.0f' % r['time'] for r in runs)))
    np.savez_compressed(os.path.join(lab.outdir, 'repeat_levels.npz'), f=runs[0]['f'][:n], Y=Y)


@guard('A5', 'собственные линии')
def a5_lines(lab, s):
    """Lines at multiples of 6 MHz (those of 12 MHz stronger) after the scan's own cleaning: what is left."""
    import numpy as np
    f, y = s['f'], s['y']
    floor = np.percentile(y, 20)
    rows = []
    for k in range(80, 133):                     # 480 ... 792 MHz
        c = 6. * k
        m = np.abs(f - c) <= 0.05
        near = (np.abs(f - c) > 0.3) & (np.abs(f - c) <= 0.6)
        if m.sum() < 2 or near.sum() < 4:
            continue
        rows.append((c, float(y[m].max() - np.median(y[near]))))
    left = [(c, d) for c, d in rows if d >= 6.]
    cl = s.get('cleanup') or {}
    result('A5', 'INFO', 'линии на кратных 6 МГц после чистки (скан 6 МС/с)',
           'проверено %d частот; над соседями на 6 дБ и больше: %s. Это собственные линии, если они остались и с '
           'терминатором (21.12: гребёнки 24 и 30 МГц), и настоящие сигналы, если пропали. Без калибровки '
           'терминатором (Калибровка пола, то же усиление и скорость) собственные линии НЕ скрываются; чистка: %s' % (len(rows), ', '.join('%g МГц +%.0f дБ' % c_d for c_d in left) or 'нет',
                                 ('спуров скрыто %s' % (cl.get('spurs_hidden') or cl.get('hidden_spurs') or '?')) if cl else 'не включалась'))


@guard('A6', 'airspy_probe')
def a6_probe(lab, s, args):
    import numpy as np
    muxes = V.find_muxes(s['f'], s['y'], most=1)
    if not muxes:
        result('A6', 'SKIP', 'airspy_probe', 'в эфире нет устойчивого сигнала для первой частоты')
        return
    a = muxes[0]
    f, y = np.asarray(s['f'], float), np.asarray(s['y'], float)
    ok = np.abs(f - a) > 12.
    b = float(f[ok][np.argmin(y[ok])]) if ok.any() else 500.
    probe = os.path.join(Q.KIT, 'tools', 'airspy_probe.py')
    outdir = os.path.join(lab.outdir, 'airspy_probe')
    os.makedirs(outdir, exist_ok=True)
    cmd = [sys.executable, probe, '--a', '%.3f' % a, '--b', '%.3f' % b, '--gain', str(lab.gain_index),
           '--trials', '10' if args.quick else '20', '--seconds', '20' if args.quick else '60', '--out', outdir]
    if args.simulate:
        cmd.append('--simulate')
    env = dict(os.environ)
    env['PYTHONPATH'] = Q.KIT + os.pathsep + env.get('PYTHONPATH', '')
    p = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=1500)
    with io.open(os.path.join(outdir, 'probe_console.txt'), 'w', encoding='utf-8') as fh:
        fh.write(p.stdout + '\n' + p.stderr)
    rep = os.path.join(outdir, 'airspy-probe.md')
    result('A6', 'PASS' if (p.returncode == 0 and os.path.exists(rep)) else 'FAIL',
           'airspy_probe на %.1f МГц (сигнал) и %.1f МГц (пусто)' % (a, b),
           'код выхода %d; отчёт: airspy_probe/airspy-probe.md; %s' % (p.returncode, (p.stdout.strip().splitlines() or [''])[-1][:160]))


def main():
    ap = argparse.ArgumentParser(description='Проверка Airspy Mini на железе')
    ap.add_argument('--quick', action='store_true')
    ap.add_argument('--simulate', action='store_true')
    ap.add_argument('--gain', type=int, default=15)
    ap.add_argument('--out', default=None)
    args = ap.parse_args()
    args.no_antenna = False
    started = datetime.datetime.now()
    outdir = args.out or os.path.join(Q.KIT, 'qa_airspy_report_' + started.strftime('%Y%m%d-%H%M%S'))
    os.makedirs(outdir, exist_ok=True)
    log = io.open(os.path.join(outdir, 'console.txt'), 'w', encoding='utf-8')
    sys.stdout = Q.Tee(sys.__stdout__, log)
    sys.stderr = Q.Tee(sys.__stderr__, log)
    print('Отчёт: %s' % outdir)
    try:
        try:
            sys.__stdout__.reconfigure(errors='replace')
        except Exception:
            pass
        Q.check_environment(args)
        if args.simulate:
            install_stand_in()
        found = a1_listing(args)
        if found:
            lab = AirspyLab(outdir, simulate=False)
            lab.gain_index = args.gain
            if a2_smoke(lab):
                scans = a3_scans(lab, args)
                first = scans.get(6.0e6)
                if first is not None and not (first['hung'] or first['error']):
                    if not args.quick:
                        a4_repeat(lab, first)
                    a5_lines(lab, first)
                    if not args.quick or args.simulate:
                        a6_probe(lab, first, args)
        else:
            print('Airspy не найден - остальные проверки пропущены.')
    except KeyboardInterrupt:
        result('X', 'WARN', 'прервано пользователем (Ctrl+C)')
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
