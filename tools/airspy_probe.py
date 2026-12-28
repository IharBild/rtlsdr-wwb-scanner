# -*- coding: utf-8 -*-
"""Первый замер на настоящем Airspy Mini (V23, этап 7).

Для 3 и 6 МС/с измеряет:
  1. время от перестройки до первого буфера;
  2. сколько отсчётов после перестройки ещё не годятся (две частоты с разным
     уровнем эфира);
  3. сколько отсчётов теряется за 60 с непрерывного приёма и загрузку процессора;
  4. наибольшее значение |I| или |Q| (для уровня клиппинга).
Программа ничего не меняет: settle_samples и clip_level в
receivers/profile.py меняются только по решению владельца.

Нужны две частоты с заметно разным уровнем эфира (разница от 6 дБ),
например несущая своего передатчика (--a) и пустое место (--b).

Запуск (программа сканера и другие SDR-программы закрыты), из папки проекта:
    python tools/airspy_probe.py --a 606.5 --b 500
Ключи: --gain 10 (индекс 0-21), --trials 20, --seconds 60, --out ПАПКА,
       --simulate (без приёмника, проверка самого скрипта).
Результат: docs/reports/airspy-probe.md. Нужна библиотека libairspy
(drivers/README.md).

Точность счёта отсчётов - плюс-минус один блок (4096). Считаются отсчёты,
пришедшие после возврата из вызова перестройки, как в самом сканере.
Остатки с тем же уровнем, что и новая частота, этим способом не видны.
Загрузка процессора - только приём и преобразование отсчётов, без расчёта
спектра.
"""
import argparse
import dataclasses
import datetime
import os
import platform
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = HERE if os.path.isdir(os.path.join(HERE, 'tests')) else os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.append(KIT)          # an installed wwb_scanner comes first

from rtl_settle_probe import MIN_STEP_DB, unsettled_samples     # noqa: E402

RATES = (3000000, 6000000)
BLOCK = 4096
SETTLE_BEFORE = 1 << 21        # thrown away on the frequency we leave
READ = 1 << 22                 # more than three times the assumed settle_samples
CHUNK = 1 << 18


class SimAir(object):
    """For the stand-in: loud above 550 MHz, quiet below."""

    def iq(self, fc, fs, n, seed):
        rms = 0.2 if fc > 550e6 else 0.01
        rng = np.random.RandomState(seed % (2 ** 31))
        return (rng.randn(n) + 1j * rng.randn(n)) * (rms / np.sqrt(2))


def open_raw(lib=None, serial=None):
    """The scanner's backend, but it hands over everything after a retune."""
    from wwb_scanner.receivers import airspy
    rx = airspy.AirspyReceiver(serial_number=serial, lib=lib)
    rx._profile = dataclasses.replace(rx.profile, settle_samples=0)
    rx.late_after = float('inf')      # nor the buffers queued during a pause
    return rx


def settle(rx, a_hz, b_hz, trials):
    """([ms to the first buffer], {(from, to): [(samples or None, step dB)]}, lost)"""
    from wwb_scanner.receivers import SamplesDropped
    times, lost = [], 0
    out = {(a_hz, b_hz): [], (b_hz, a_hz): []}
    for _ in range(trials):
        for src, dst in out:
            try:
                rx.tune(src)
                rx.read(SETTLE_BEFORE)
                t0 = time.perf_counter()
                rx.tune(dst)
                first = rx.read(1)
                times.append((time.perf_counter() - t0) * 1e3)
                x = np.concatenate([first, rx.read(READ - first.size)])
            except SamplesDropped as exc:
                lost += exc.lost          # this try says nothing
                continue
            out[(src, dst)].append(unsettled_samples(x, BLOCK))
    return times, out, lost


def stream(rx, hz, seconds):
    """Receive ``seconds`` of samples without a retune."""
    from wwb_scanner.receivers import SamplesDropped
    rx.tune(hz)
    rx.peak = 0.
    want = int(seconds * rx.sample_rate)
    received = lost = interruptions = 0
    t0, c0 = time.perf_counter(), time.process_time()
    while received < want:
        try:
            received += rx.read(CHUNK).size
        except SamplesDropped as exc:
            lost += exc.lost
            interruptions += 1
            if lost > want:
                break                     # it only loses
    wall = max(time.perf_counter() - t0, 1e-9)
    return {'seconds': wall, 'received': received, 'lost': lost, 'interruptions': interruptions,
            'cpu_percent': 100. * (time.process_time() - c0) / wall, 'peak': rx.peak}


def measure(rx, rate, a_hz, b_hz, trials, seconds):
    rx.sample_rate = rate
    times, rows, lost = settle(rx, a_hz, b_hz, trials)
    return {'sample_rate': rate, 'first_buffer_ms': times, 'settle': rows, 'settle_lost': lost,
            'stream': stream(rx, a_hz, seconds)}


def report(results, args, serial, assumed, clip_level):
    lines = ['# airspy_probe', '',
             '%s, %s, Python %s, numpy %s' % (datetime.datetime.now().strftime('%Y-%m-%d %H:%M'),
                                              platform.platform(), platform.python_version(),
                                              np.__version__),
             'Airspy %s, sensitivity gain index %d, %d trials' % (serial, args.gain, args.trials)]
    if args.simulate:
        lines += ['', '**SIMULATOR: these numbers say nothing about a real Airspy.**']
    for r in results:
        rate = r['sample_rate']
        lines += ['', '## %g MS/s' % (rate / 1e6), '']
        if 'error' in r:
            lines.append('The measurement stopped: %s' % r['error'])
            continue
        t = r['first_buffer_ms']
        if t:
            lines.append('- first buffer after a retune: median %.1f ms, longest %.1f ms'
                         % (np.median(t), max(t)))
        worst, unsteady, steps = 0, 0, []
        for (src, dst), rows in r['settle'].items():
            if not rows:
                lines.append('- %.3f -> %.3f MHz: no usable try' % (src / 1e6, dst / 1e6))
                continue
            got = [s for s, _ in rows if s is not None]
            unsteady += len(rows) - len(got)
            step = float(np.median([d for _, d in rows]))
            steps.append(abs(step))
            worst = max([worst] + got)
            lines.append('- %.3f -> %.3f MHz (first block %+.1f dB against the steady level), '
                         'samples until the level is steady: %s'
                         % (src / 1e6, dst / 1e6, step,
                            ' '.join('-' if s is None else str(s) for s, _ in rows)))
        if not steps or max(steps) < MIN_STEP_DB:
            lines.append('- NOT CONCLUSIVE: the first block never differs by %.0f dB; choose '
                         'frequencies with levels further apart' % MIN_STEP_DB)
        if unsteady:
            lines.append('- %d reading(s) never became steady (marked "-")' % unsteady)
        lines.append('- longest: %d samples (%.1f ms), resolution +-%d; the program assumes '
                     'settle_samples = %d' % (worst, worst / rate * 1e3, BLOCK, assumed))
        if r['settle_lost']:
            lines.append('- lost samples during the retunes: %d' % r['settle_lost'])
        s = r['stream']
        total = s['received'] + s['lost']
        lines += ['- stream of %.1f s: received %d samples (%.3f MS/s), lost samples %d (%.4f %%) '
                  'in %d interruption(s)' % (s['seconds'], s['received'],
                                             s['received'] / s['seconds'] / 1e6, s['lost'],
                                             100. * s['lost'] / total if total else 0.,
                                             s['interruptions']),
                  '- CPU while receiving: %.0f %% of one core' % s['cpu_percent'],
                  '- largest |I| or |Q|: %.4f (the program takes %.3f as clipping)'
                  % (s['peak'], clip_level)]
    lines += ['', 'This tool changes nothing in the program; the owner decides.', '']
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description='first measurements on an Airspy Mini')
    ap.add_argument('--a', type=float, required=True, help='first frequency, MHz')
    ap.add_argument('--b', type=float, required=True, help='second frequency, MHz')
    ap.add_argument('--gain', type=int, default=10, help='sensitivity gain index, 0-21')
    ap.add_argument('--trials', type=int, default=20)
    ap.add_argument('--seconds', type=float, default=60.)
    ap.add_argument('--serial', default=None)
    ap.add_argument('--out', default=os.path.join(KIT, 'docs', 'reports'))
    ap.add_argument('--simulate', action='store_true')
    args = ap.parse_args(argv)
    lib = None
    if args.simulate:
        sys.path.insert(0, os.path.join(KIT, 'tests'))
        from fake_airspy import FakeAirspyLib
        lib = FakeAirspyLib(air=SimAir())
    try:
        rx = open_raw(lib, args.serial)
    except (IOError, RuntimeError) as exc:
        print(exc)
        return 1
    results, code = [], 0
    try:
        from wwb_scanner.receivers.profile import AIRSPY_MINI
        rx.gain = args.gain
        for rate in RATES:
            if rate not in rx.sample_rates:
                continue
            print('measuring at %g MS/s ...' % (rate / 1e6), flush=True)
            try:
                results.append(measure(rx, rate, args.a * 1e6, args.b * 1e6, args.trials,
                                       args.seconds))
            except (IOError, RuntimeError) as exc:
                results.append({'sample_rate': rate, 'error': str(exc)})
                code = 1
                break
        text = report(results, args, rx.serial, AIRSPY_MINI.settle_samples, AIRSPY_MINI.clip_level)
    finally:
        rx.close()
    print(text)
    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, 'airspy-probe.md')
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    print('written: %s' % path)
    return code


if __name__ == '__main__':
    sys.exit(main())
