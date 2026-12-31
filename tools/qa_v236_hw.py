# -*- coding: utf-8 -*-
"""Проверка на железе того, что добавлено в V23.6 (Windows 11 + RTL-SDR Blog V4), с отчётом.

Запуск из папки набора, программа сканера закрыта, донгл с обычной антенной:
    python tools/qa_v236_hw.py                 всё автоматическое (~25 мин), без вопросов
    python tools/qa_v236_hw.py --record-iq     запись IQ для проверки DSP-1 (с вопросами: терминатор,
                                               антенна, микрофон); отдельно, ~10 мин
    python tools/qa_v236_hw.py --quick         короче: без повторов опыта с усилением и без settle
    python tools/qa_v236_hw.py --pytest        в начале ещё и тесты программы на вашем Python
    python tools/qa_v236_hw.py --simulate      без донгла, на имитаторе (проверка самого скрипта)

Что проверяется (всё, что нельзя проверить без донгла):
  V1  память после import (OPENBLAS_NUM_THREADS=1, PR #4): Private Bytes до и после
  V2  время перечисления донглов против лимита 10 с (PR #6, TODO-HW: лимит был угадан)
  V3  шаг усиления на стыках полос (K-4): скан со своим усилением на полосу в режимах off / log / on,
      измеренный шаг против таблицы, скачок уровня через стык до и после поправки
  V4  settle_samples 16384 против 4096 (п. 7): время скана и разница уровней, с шумом повтора для сравнения
  R   запись IQ плиток на частотах спуров (только с --record-iq) для разбора DSP-1 на моём конце

Результат: папка qa_v236_report_<дата-время> (report.md, CSV сканов, iq_*.u8). Заархивируйте и пришлите.
Только чтение эфира: настройки программы, калибровки и база сканов не меняются.
Python 3.11+, код сканера берётся из установленного пакета (как у qa_hw.py).
"""
from __future__ import print_function

import argparse
import datetime
import io
import json
import logging
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
# the code under test is the one of this folder, not an older copy installed in site-packages
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import qa_hw as Q  # noqa: E402

result = Q.result
guard = Q.guard

MEM_CODE = r'''
import os, sys, ctypes
{pre}
import numpy
{post}
class C(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
                ("PrivateUsage", ctypes.c_size_t)]
c = C(); c.cb = ctypes.sizeof(C)
k = ctypes.WinDLL("kernel32"); p = ctypes.WinDLL("psapi")
k.GetCurrentProcess.restype = ctypes.c_void_p
p.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.POINTER(C), ctypes.c_ulong]
p.GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(c), c.cb)
print("%d %d %s" % (c.PrivateUsage, c.WorkingSetSize, os.environ.get("OPENBLAS_NUM_THREADS")))
'''


def _child_mem(pre, post, drop_var):
    env = dict(os.environ)
    if drop_var:
        env.pop('OPENBLAS_NUM_THREADS', None)
    env['PYTHONPATH'] = Q.KIT + os.pathsep + env.get('PYTHONPATH', '')
    code = MEM_CODE.format(pre=pre, post=post)
    out = subprocess.run([sys.executable, '-c', code], env=env, capture_output=True, text=True, timeout=120)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip()[-300:])
    priv, ws, var = out.stdout.split()
    return int(priv) / 1048576., int(ws) / 1048576., var


@guard('V1', 'память после import numpy')
def v1_memory(args):
    if sys.platform != 'win32' or args.simulate:
        result('V1', 'SKIP', 'память после import numpy', 'нужен Windows (счётчик Private Bytes)')
        return
    before = _child_mem('', '', True)                                  # numpy as it was: a thread per CPU
    after = _child_mem('import wwb_scanner', '', True)                 # the package sets the variable first
    mine = _child_mem('os.environ["OPENBLAS_NUM_THREADS"] = "4"; import wwb_scanner', '', False)
    ok = after[0] < 0.5 * before[0] or after[0] < 40
    result('V1', 'PASS' if ok else 'WARN', 'память после import (Private Bytes)',
           'голый numpy %.0f МБ, с пакетом %.0f МБ (переменная=%s), пользователь задал 4 потока: %.0f МБ (должно остаться 4: %s); '
           'логических CPU: %s' % (before[0], after[0], after[2], mine[0], mine[2], os.cpu_count()))


@guard('V2', 'перечисление донглов')
def v2_listing(args):
    if args.simulate:
        result('V2', 'SKIP', 'перечисление донглов', 'без донгла')
        return
    from wwb_scanner.receivers.librtlsdr import RtlSdr
    times = []
    for _ in range(5):
        t0 = time.time()
        found = RtlSdr.get_device_serial_addresses()
        times.append(time.time() - t0)
    limit = 10.
    try:
        from wwb_scanner.ui.pyside import device_config
        limit = float(device_config.LIST_TIMEOUT_S)
    except Exception:
        pass
    worst = max(times)
    result('V2', 'PASS' if worst < limit / 2 else 'WARN', 'перечисление донглов, 5 раз',
           'донглов %d, время %s с, лимит программы %.0f с (TODO-HW: лимит угадан; запас должен быть вдвое)' % (
               len(found), ' / '.join('%.2f' % t for t in times), limit))


class _Catch(logging.Handler):
    def __init__(self):
        logging.Handler.__init__(self)
        self.lines = []

    def emit(self, record):
        self.lines.append(record.getMessage())


class Lab2(Q.Lab):
    """The usual lab, plus the setting of the step check of K-4."""
    step_check = None

    def config(self, *a, **kw):
        c = Q.Lab.config(self, *a, **kw)
        if self.step_check:
            c['sampling']['band_gain_step_check'] = self.step_check
        return c


def _jump(f, y, border, width=0.4):
    """Level above the border minus level below it (dB), medians of the strongest fifth of the points of
    each side (a flat floor says nothing about a gain step)."""
    import numpy as np
    lo = (f >= border - width) & (f < border)
    hi = (f >= border) & (f < border + width)
    if lo.sum() < 5 or hi.sum() < 5:
        return float('nan')

    def top(m):
        v = np.sort(y[m])
        return float(np.median(v[-max(3, v.size // 5):]))
    return top(hi) - top(lo)


def find_muxes(f, y, min_width=5., min_db=18., min_gap=15., most=4):
    """Centres of wide steady signals (TV multiplexes): runs of the smoothed level at least ``min_db`` over the
    floor and ``min_width`` MHz wide. A border at the centre of one has the same signal on both sides."""
    import numpy as np
    f = np.asarray(f, float)
    y = np.asarray(y, float)
    floor = np.percentile(y, 20)
    k = 16
    ys = np.array([np.median(y[max(0, i - k):i + k + 1]) for i in range(y.size)])
    on = ys >= floor + min_db
    runs, i = [], 0
    while i < on.size:
        if on[i]:
            j = i
            while j + 1 < on.size and on[j + 1]:
                j += 1
            if f[j] - f[i] >= min_width:
                runs.append(((f[i] + f[j]) / 2., float(ys[i:j + 1].max() - floor)))
            i = j + 1
        else:
            i += 1
    chosen = []
    for c, db in sorted(runs, key=lambda r: -r[1]):
        if all(abs(c - x) >= min_gap for x in chosen):
            chosen.append(c)
        if len(chosen) >= most:
            break
    return sorted(chosen)


def make_bands(lo, hi, borders, gains=(33.8, 42.1, 29.7, 42.1, 33.8)):
    edges = [lo] + [round(b, 3) for b in borders] + [hi]
    return [(edges[i], edges[i + 1], gains[i % len(gains)]) for i in range(len(edges) - 1)]


def _bands_on_muxes(lab):
    s = lab.scan('k4_discover', 470, 790, sweeps=20)
    borders = find_muxes(s['f'], s['y']) if not (s['hung'] or s['error']) else []
    if len(borders) < 2:
        print('V3: устойчивых сигналов найдено меньше двух, границы по умолчанию', flush=True)
        borders = [550., 630., 710.]
    return make_bands(470., 790., borders)


@guard('V3', 'шаг усиления на стыках полос')
def v3_gain_step(lab, args):
    import numpy as np
    from wwb_scanner.scanner import gain_plan, main
    if not hasattr(gain_plan, 'boundary_offsets'):
        result('V3', 'SKIP', 'шаг усиления на стыках', 'в установленной программе нет K-4 (нужен v4-fixes 162feab или новее)')
        return
    ref = 33.8
    bands = _bands_on_muxes(lab)
    print('V3: границы полос (центры устойчивых сигналов): %s' % ', '.join('%g' % b[1] for b in bands[:-1]), flush=True)

    def plan(self):
        return gain_plan.Plan(ref, [gain_plan.PlanBand(lo, hi, g) for lo, hi, g in bands])
    orig = main.Scanner.make_gain_plan
    main.Scanner.make_gain_plan = plan
    status = logging.getLogger('wwb_scanner.status')
    catch = _Catch()
    status.addHandler(catch)
    status.setLevel(logging.INFO)
    runs = {}
    try:
        for mode in ('off', 'log', 'on'):
            lab.step_check = None if mode == 'off' else mode
            before = len(catch.lines)
            s = lab.scan('k4_%s' % mode, 470, 790, band_gain=True, clean=False, sweeps=20)
            s['log'] = [m for m in catch.lines[before:] if 'Gain step at' in m]
            runs[mode] = s
            if s['hung'] or s['error']:
                result('V3', 'FAIL', 'скан со своим усилением (%s)' % mode, 'завис %s, ошибка %r' % (s['hung'], s['error']))
                return
    finally:
        main.Scanner.make_gain_plan = orig
        status.removeHandler(catch)
        lab.step_check = None
    result('V3a', 'INFO', 'время сканов 470-790 со своим усилением', 'off %.0f с, log %.0f с, on %.0f с (на каждый стык ~0,3 с)' % (
        runs['off']['time'], runs['log']['time'], runs['on']['time']))
    for line in runs['log']['log']:
        print('  ' + line)
    measured = [m for m in runs['log']['log'] if 'measured' in m and 'not measured' not in m]
    result('V3b', 'PASS' if measured else 'INFO', 'стыки, где шаг измерен',
           '%d из %d; %s' % (len(measured), len(bands) - 1, ' | '.join(m.replace('Gain step at ', '') for m in runs['log']['log']) or 'нет строк в логе'))
    # does the spectrum run on across the border after the correction?
    better = 0
    rows = []
    for k in range(len(bands) - 1):
        b = bands[k][1]
        j = {}
        for mode in ('off', 'on'):
            s = runs[mode]
            y = np.asarray(s['raw'], float) if s.get('raw') is not None and np.size(s['raw']) == s['f'].size else s['y']
            j[mode] = _jump(s['f'], y, b)
        rows.append('%g МГц: скачок %.1f дБ -> %.1f дБ' % (b, j['off'], j['on']))
        if np.isfinite(j['off']) and np.isfinite(j['on']) and abs(j['on']) < abs(j['off']) - 0.5:
            better += 1
    corrected = [m for m in runs['on']['log'] if 'corrected by' in m]
    result('V3c', 'INFO', 'скачок уровня через стык (сильнейшая пятая часть точек), без поправки -> с поправкой',
           '; '.join(rows) + '; поправлено стыков %d, скачок уменьшился на %d' % (len(corrected), better))
    for mode in ('off', 'on'):
        try:
            lab.save(runs[mode], 'scan_k4_%s' % mode)
        except Exception as exc:
            print('export failed: %r' % (exc,))


@guard('V4', 'settle_samples 16384 против 4096')
def v4_settle(lab, args):
    import numpy as np
    from wwb_scanner.scanner import sample_processing as sp
    if not hasattr(sp, 'RETUNE_SAMPLES_DISCARDED'):
        result('V4', 'SKIP', 'settle', 'программа старее: нет RETUNE_SAMPLES_DISCARDED')
        return
    order = [None, 4096, 4096, None, None, 4096]            # A B B A A B: the drift of the air cancels
    runs = {None: [], 4096: []}
    try:
        for n in order:
            sp.RETUNE_SAMPLES_DISCARDED = n
            s = lab.scan('settle_%s' % (n or 16384), 470, 560, sweeps=20)
            if s['hung'] or s['error']:
                result('V4', 'FAIL', 'скан settle=%s' % n, 'завис %s, ошибка %r' % (s['hung'], s['error']))
                return
            runs[n].append(s)
    finally:
        sp.RETUNE_SAMPLES_DISCARDED = None
    ta = np.median([s['time'] for s in runs[None]])
    tb = np.median([s['time'] for s in runs[4096]])
    n = min(x['y'].size for g in runs.values() for x in g)
    A = np.array([x['y'][:n] for x in runs[None]])
    B = np.array([x['y'][:n] for x in runs[4096]])
    np.savez_compressed(os.path.join(lab.outdir, 'settle_levels.npz'), f=runs[None][0]['f'][:n], A=A, B=B)
    # points with a signal: on the floor two scans differ by chance whatever the setting
    am, bm = np.median(A, axis=0), np.median(B, axis=0)
    sig = am >= np.percentile(am, 20) + 10.
    ab = bm[sig] - am[sig]
    # noise of the same kind: one scan against the median of the other two of the same setting
    nz = np.concatenate([np.abs(A[i][sig] - np.median(np.delete(A, i, axis=0), axis=0)[sig]) for i in range(3)])
    bias = float(np.median(ab))
    p95_ab = float(np.percentile(np.abs(ab), 95))
    p95_nz = float(np.percentile(nz, 95))
    gain_pct = 100. * (ta - tb) / ta
    ok_levels = abs(bias) < 0.3 and p95_ab <= p95_nz + 0.5
    result('V4', 'PASS' if (ok_levels and gain_pct > 3.) else ('WARN' if not ok_levels else 'INFO'),
           'settle 4096 против 16384 (470-560, по 3 скана)',
           'время %.1f с -> %.1f с (%+.1f %%); по %d точкам с сигналом (медиана трёх сканов): сдвиг уровня %.2f дБ, '
           '95 %% |разницы| %.2f дБ против %.2f дБ разброса сканов одной настройки; '
           'PASS = сдвиг меньше 0,3 дБ, разница не выше разброса + 0,5 дБ и быстрее на 3 %%' % (
               ta, tb, -gain_pct, int(sig.sum()), bias, p95_ab, p95_nz))


SPURS_MHZ = (489.6, 518.4, 547.2, 576.0)     # used when the search below finds no line
# 22.12.2026: at 33.8 dB gain the terminator showed no own line on these four, the own lines of the V4 are on multiples of
# 14.4 MHz and were measured at 49.6 dB (cleanup.py): the recording is made there and the frequencies are searched
# (a few tiles on each multiple of 14.4 MHz in 470-790, the strongest narrow lines win).
IQ_GAIN_DB = 49.6   # TODO-HW: one receiver
CANDIDATES_MHZ = tuple(round(14.4 * k, 1) for k in range(33, 55))      # 475.2 ... 777.6


def line_excess_db(iq, nfft=2048):
    """How far the strongest narrow line of a recording stands over the floor next to it (dB): an average of
    Hann spectra of ``nfft`` points, each bin against the median of the 31 bins around it. The DC spike
    (+-30 kHz) is left out."""
    import numpy as np
    x = np.asarray(iq)
    m = x.size // nfft
    if m < 1:
        return 0.
    w = np.hanning(nfft)
    p = (np.abs(np.fft.fft(x[:m * nfft].reshape(m, nfft) * w, axis=1)) ** 2).mean(0)
    p = 10 * np.log10(np.maximum(np.fft.fftshift(p), 1e-30))
    pad = np.pad(p, 15, mode='edge')
    med = np.median(np.lib.stride_tricks.sliding_window_view(pad, 31), axis=1)
    f = np.fft.fftshift(np.fft.fftfreq(nfft, 1 / 2.4e6))
    return float(np.max((p - med)[np.abs(f) > 30e3]))


def pick_spur_frequencies(excess, min_db=3., most=4, gap_mhz=10.):
    """MHz of the strongest lines of ``excess`` ({MHz: dB}) that are at least ``min_db`` high and ``gap_mhz`` apart,
    at most ``most``, in order of frequency."""
    chosen = []
    for fr, db in sorted(excess.items(), key=lambda e: -e[1]):
        if db < min_db or len(chosen) >= most:
            break
        if all(abs(fr - c) >= gap_mhz for c in chosen):
            chosen.append(fr)
    return sorted(chosen)

STATES = (('terminator', 'ТЕРМИНАТОР 50 Ом на разъём антенны (антенна снята)', False),
          ('antenna', 'ОБЫЧНАЯ АНТЕННА, микрофоны и IEM выключены (как есть)', False),
          ('carrier', 'МИКРОФОН ВКЛЮЧЁН, без звука, рядом (не вплотную) с одной из частот спуров', True),
          ('speech', 'ТОТ ЖЕ МИКРОФОН, в него говорят', True))


def find_spurs(sdr, meta, tiles=4, per=81920):
    """The own lines of the receiver (terminator on): a few tiles on each multiple of 14.4 MHz in 470-790."""
    excess = {}
    for fc in CANDIDATES_MHZ:
        sdr.center_freq = fc * 1e6
        time.sleep(0.1)
        sdr.read_samples(16384)
        excess[fc] = line_excess_db(sdr.read_samples(tiles * per))
    found = pick_spur_frequencies(excess)
    meta['spur_search_db'] = {str(k): round(v, 1) for k, v in excess.items()}
    result('R', 'INFO' if found else 'WARN', 'поиск собственных линий на кратных 14,4 МГц, усиление %.1f дБ' % IQ_GAIN_DB,
           ('найдены: %s МГц (над полом: %s дБ)' % (', '.join('%.1f' % x for x in found),
                                                  ', '.join('%.1f' % excess[x] for x in found))) if found else
           'линий выше 3 дБ нет, беру %s МГц' % ', '.join(map(str, SPURS_MHZ)))
    return found


@guard('R', 'запись IQ')
def record_iq(outdir, args):
    import numpy as np
    from wwb_scanner.receivers.librtlsdr import RtlSdr
    tiles, per = 40, 81920                       # 40 tiles of 2048 x 40 samples: enough for a long FFT of each
    sdr = RtlSdr()
    sdr.sample_rate = 2.4e6
    sdr.gain = IQ_GAIN_DB
    meta = dict(date=datetime.datetime.now().isoformat(), sample_rate=2.4e6, gain=IQ_GAIN_DB, tiles=tiles, tile_samples=per,
                format='uint8 interleaved I,Q: x = (u8 - 127.5) / 127.5', files=[])
    spurs = []
    try:
        for state, text, ask in STATES:
            print('\n>>> %s\n    Enter - записать, s + Enter - пропустить' % text, flush=True)
            if input().strip().lower() == 's':
                continue
            if state == 'terminator':
                found = find_spurs(sdr, meta)
                spurs.extend(found or SPURS_MHZ)
            freqs = tuple(spurs) or SPURS_MHZ
            if ask:
                print('    Около какой частоты спура микрофон? %s (Enter - все)' % ', '.join(map(str, spurs)))
                v = input().strip().replace(',', '.')
                freqs = (min(spurs, key=lambda x: abs(x - float(v))),) if v else tuple(spurs)
            for fc in freqs:
                sdr.center_freq = fc * 1e6
                time.sleep(0.2)
                sdr.read_samples(16384)
                x = sdr.read_samples(tiles * per)
                raw = np.empty(2 * x.size, dtype=np.uint8)
                raw[0::2] = np.clip(np.round(x.real * 127.5 + 127.5), 0, 255)
                raw[1::2] = np.clip(np.round(x.imag * 127.5 + 127.5), 0, 255)
                name = 'iq_%s_%s.u8' % (state, ('%.1f' % fc).replace('.', '_'))
                raw.tofile(os.path.join(outdir, name))
                clip = float(np.mean((raw == 0) | (raw == 255)))
                meta['files'].append(dict(file=name, state=state, center_mhz=fc, clipped_share=clip))
                result('R', 'PASS' if clip < 1e-3 else 'WARN', 'запись %s %.1f МГц' % (state, fc),
                       '%d плиток, доля клиппинга %.4f %%' % (tiles, 100 * clip))
    finally:
        sdr.close()
        with io.open(os.path.join(outdir, 'iq_meta.json'), 'w', encoding='utf-8') as f:
            json.dump(meta, f, indent=1)


def main():
    ap = argparse.ArgumentParser(description='Проверка V23.6 на железе')
    ap.add_argument('--quick', action='store_true')
    ap.add_argument('--pytest', action='store_true')
    ap.add_argument('--record-iq', action='store_true')
    ap.add_argument('--simulate', action='store_true')
    ap.add_argument('--out', default=None)
    args = ap.parse_args()
    args.no_antenna = False
    started = datetime.datetime.now()
    outdir = args.out or os.path.join(Q.KIT, 'qa_v236_report_' + started.strftime('%Y%m%d-%H%M%S'))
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
        if args.record_iq:
            record_iq(outdir, args)
        else:
            if args.pytest:
                Q.run_pytest(outdir)
            v1_memory(args)
            v2_listing(args)
            lab = Lab2(outdir, simulate=args.simulate)
            if Q.h1_dongle(lab) is None or any(r[0] == 'H1' and r[1] == 'FAIL' for r in Q.RESULTS):
                print('Донгл не работает - остальные проверки пропущены.')
            else:
                Q.h0_warmup(lab, seconds=30 if args.simulate else 90)
                v3_gain_step(lab, args)
                if not args.quick:
                    v4_settle(lab, args)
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
