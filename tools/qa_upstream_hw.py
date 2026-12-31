# -*- coding: utf-8 -*-
"""Проверка на железе старого кода (Matthew Reid), который ещё работает в сканере. Аудит 22.12.2026.

Запуск из папки репозитория, программа сканера закрыта, донгл с обычной антенной:
    python tools/qa_upstream_hw.py                всё автоматическое, без вопросов
    python tools/qa_upstream_hw.py --quick        короче: меньше повторов
    python tools/qa_upstream_hw.py --replug       ещё проверка с выдёргиванием донгла (с вопросами)
    python tools/qa_upstream_hw.py --rates        только опыт с 2,56 и 2,55 МС/с на V4 (~2 мин), сканы сохраняются
    python tools/qa_upstream_hw.py --airspy       то же для Airspy Mini (~10 мин); V4 можно не подключать
    python tools/qa_upstream_hw.py --simulate     без донгла, на имитаторе (проверка самого скрипта)

Что проверяется:
  M1  частоты дискретизации и Window Size: сливаются ли перекрытия плиток, потерян ли край у Start, шум точки
  M2  ось частот: собственная линия донгла 230,4 МГц при разных Start (сетка точек от введённой частоты)
  M3  один скан во всех форматах WWB / WSM и обратно: не потерян ли узкий сигнал, не стал ли разрыв свободным
  M4  Старт / Стоп в случайный момент много раз: зависания, потоки, дескрипторы
  M5  полный скан: сколько времени занимает сборка точек (Python), были ли перечитанные плитки и дыры
  M6  спад фильтра ПЧ к краю плитки по линии 230,4 МГц (от него зависит ошибка уровня на стыке плиток)
  M9  сигнал у самого Start и узкий диапазон (по линии донгла 230,4 МГц): виден ли он в скане
  M8  выход из программы: File > Quit и крестик, много раз - не остаётся ли процесс висеть (окна мелькают сами)
  M7  время перечисления донглов, 20 раз (программа ждёт его в потоке окна)

  M10 (только --airspy) 20 сканов с окном 512: были ли перечитанные плитки и остались ли после них дыры
  MR  (только --rates) 12 сканов вперемежку: откуда разброс уровня на 2,56 МС/с

Результат: папка qa_upstream_report_<дата-время>. Заархивируйте и пришлите.
Только чтение эфира: настройки программы, калибровки и история сканов не меняются.
"""
import argparse
import datetime
import io
import os
import random
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
# the code under test is the one of this folder, not an older copy installed in site-packages
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)
import qa_hw as Q  # noqa: E402

result = Q.result
guard = Q.guard


class Lab3(Q.Lab):
    """The usual lab; on the simulator with other noise in every scan and a line at 230.4 MHz that is visible."""
    line = 230.4            # MHz: a line of the receiver itself, there with any antenna
    full = (31, 1766)
    cases = [(2.4e6, 96), (2.4e6, 192), (2.4e6, 384), (2.4e6, 512), (2.048e6, 96), (2.05e6, 96), (2.56e6, 96),
             (2.55e6, 96)]

    def __init__(self, *a, **kw):
        Q.Lab.__init__(self, *a, **kw)
        if self.simulate:
            # one tone there, not two (the lab has a weak one of its own: they beat, +-2 dB from tile to tile)
            self.sim_air.tones = [t for t in self.sim_air.tones if abs(t[0] - 230.4e6) > 1e3]
            self.sim_air.tone(230.4e6, 0.02)
            self.shift, plain = 0, self.sim_air.iq
            self.sim_air.iq = lambda fc, fs, n, seed: plain(fc, fs, n, seed + self.shift)

    def config(self, *a, **kw):
        window = kw.pop('window', None)
        c = Q.Lab.config(self, *a, **kw)
        if window:
            c['sampling']['window_size'] = window
        return c

    def scan(self, *a, **kw):
        if self.simulate:
            self.shift += 1000003
        return Q.Lab.scan(self, *a, **kw)


def airspy_lab(outdir, simulate):
    """The same checks on the Airspy Mini. A window size is the one of the window (at 2.4 MS/s): 96 is 240
    at 6 MS/s, 512 is 1280."""
    import qa_airspy_hw as A
    if simulate:
        air = A.install_stand_in().air
        air.bands = [b for b in air.bands if not b[0] <= 480e6 <= b[1]]     # the own line must be seen alone
        air.tone(480e6, 0.02)

    class Lab4(A.AirspyLab):
        line = 480.0        # own line, +30 dB with a terminator (21.12.2026)
        full = (30, 1700)
        cases = [(6e6, 96), (6e6, 512), (3e6, 96), (3e6, 512)]

        def __init__(self):
            Q.Lab.__init__(self, outdir, simulate=False)
            self.simulate = simulate

        def config(self, *a, **kw):
            window = kw.pop('window', None)
            self.rate = kw.pop('sample_rate', None) or 6e6
            c = A.AirspyLab.config(self, *a, **kw)
            if window:
                c['sampling']['window_size'] = window
            return c
    return Lab4()


def grid_stats(f_mhz, counts, bin_hz):
    """How the tiles were put together: points, near-duplicates, holes, readings per point."""
    import numpy as np
    d = np.diff(np.asarray(f_mhz, float)) * 1e6
    return {'points': int(np.size(f_mhz)), 'dupes': int(np.count_nonzero(d < bin_hz / 2.)),
            'holes': int(np.count_nonzero(d > 1.5 * bin_hz)), 'max_gap_khz': float(d.max()) / 1e3 if d.size else 0.,
            'tiles_per_point': float(np.mean(counts)) if np.size(counts) else 0.}


def repeat_noise(scans, above_floor_db=3.):
    """Noise of one scan (dB): the spread between repeats of the same scan at the points of the empty floor.
    The points of all repeats are the same (same Start and settings); a drift of a whole scan is taken out."""
    import numpy as np
    y = np.array([s['y'] for s in scans], float)
    y = y - np.median(y, axis=1, keepdims=True)
    mean = y.mean(axis=0)
    quiet = mean < np.percentile(mean, 20) + above_floor_db
    if np.count_nonzero(quiet) < 30:
        return None
    return float(np.sqrt(np.mean(np.var(y[:, quiet], axis=0, ddof=1))))


@guard('M1', 'частоты дискретизации и Window Size')
def m1_rates(lab, args):
    import numpy as np
    repeats = 3 if args.quick else 6
    rows = []
    for rate, window in lab.cases:
        scans = [lab.scan('m1_%d_%d_%d' % (rate / 1e3, window, i), 470, 490, sample_rate=rate, sweeps=20, window=window)
                 for i in range(repeats)]
        bad = [s for s in scans if s['error'] or s['hung'] or s['y'].size != scans[0]['y'].size]
        if bad:
            result('M1', 'WARN', '%.3f МС/с, окно %d' % (rate / 1e6, window), 'скан не удался: %r' % (bad[0]['error'],))
            continue
        sc = scans[0]['scanner']
        st = grid_stats(scans[0]['f'], sc.spectrum.sample_data._get_counts(), rate / sc.window_size)
        st.update(rate=rate, window=window, first=(float(scans[0]['f'][0]) - 470.) * 1e3,
                  bin_hz=rate / sc.window_size, equal=bool(sc.equal_spacing), noise=repeat_noise(scans),
                  floor=float(np.median([Q.floor_level(s['y']) for s in scans])),
                  time=float(np.median([s['time'] for s in scans])))
        rows.append(st)
    if not rows or rows[0]['rate'] != lab.cases[0][0]:
        result('M1', 'FAIL', 'частоты дискретизации', 'нет опорного скана')
        return
    ref = rows[0]
    for r in rows:
        ok = r['dupes'] == 0 and r['holes'] == 0 and (r['tiles_per_point'] > 1.5 or args.airspy) and r['first'] < 1.5 * r['bin_hz'] / 1e3
        # the noise of a point grows with the root of the window (fewer averages of a narrower bin)
        want = None if ref['noise'] is None else ref['noise'] * (ref['bin_hz'] / r['bin_hz']) ** 0.5
        result('M1', 'PASS' if ok else 'WARN', '%.3f МС/с, окно %d, 470-490 МГц, %d повторов' % (
            r['rate'] / 1e6, r['window'], repeats),
               'ровная сетка %s; чтений на точку %.2f; первая точка %+.1f кГц от Start; двойных точек %d; дыр %d; '
               'шум точки %s дБ, ожидаемый при слитых плитках %s; пол %+.2f дБ к заводской настройке; %.1f с' % (
                   'да' if r['equal'] else 'НЕТ', r['tiles_per_point'], r['first'], r['dupes'], r['holes'],
                   '?' if r['noise'] is None else '%.3f' % r['noise'], '?' if want is None else '%.3f' % want,
                   r['floor'] - ref['floor'], r['time']))


def line_position(f, y, near_mhz, half_mhz=0.06):
    """(frequency MHz, level over the surroundings dB) of the strongest point next to near_mhz."""
    import numpy as np
    m = np.abs(f - near_mhz) <= half_mhz
    around = (np.abs(f - near_mhz) > 0.15) & (np.abs(f - near_mhz) < 1.0)
    if not m.any() or not around.any():
        return None
    i = np.flatnonzero(m)[np.argmax(y[m])]
    return float(f[i]), float(y[i] - np.median(y[around]))


@guard('M2', 'ось частот при разных Start')
def m2_axis(lab, args):
    import numpy as np
    line = lab.line
    starts = [line - 2.4 + d for d in (0., 0.0125, 0.003, -0.000001, 0.017)]
    lev, err, seen = [], [], 0
    for i, st in enumerate(starts):
        s = lab.scan('m2_%d' % i, st, st + 5.0, sweeps=20)
        p = line_position(s['f'], s['y'], line)
        if p is None or p[1] < 5.:
            continue
        seen += 1
        err.append((p[0] - line) * 1e3)
        lev.append(p[1])
    if seen < len(starts):
        result('M2', 'WARN', 'линия приёмника %.1f МГц при 5 разных Start' % line,
               'видна в %d из %d сканов (порог 5 дБ над соседями)' % (seen, len(starts)))
        return
    ok = max(np.abs(err)) <= 12.6 and max(lev) - min(lev) <= 2.
    result('M2', 'PASS' if ok else 'WARN', 'линия приёмника %.1f МГц при 5 разных Start' % line,
           'смещение ближайшей точки %s кГц (не больше половины шага, 12,5); уровень над соседями %s дБ, размах %.2f '
           '(порог 2)' % (' / '.join('%+.1f' % e for e in err), ' / '.join('%.1f' % v for v in lev),
                          max(lev) - min(lev)))


@guard('M3', 'форматы WWB и WSM')
def m3_formats(lab, args):
    import numpy as np
    from wwb_scanner.scan_objects.spectrum import Spectrum
    s = lab.scan('m3', 470, 540, ranges=[(470, 490), (520, 540)], sweeps=20)
    sp = s['scanner'].spectrum
    f, y = s['f'], s['y']
    floor = Q.floor_level(y)
    ix = np.flatnonzero((y[1:-1] >= y[:-2]) & (y[1:-1] >= y[2:]) & (y[1:-1] > floor + 10)) + 1
    for name, kw in (('m3_khz.csv', {'frequency_format': 'khz'}), ('m3.sdb2', {}), ('m3.sdb3', {}), ('m3.sdb', {}),
                     ('m3_mhz.csv', {}), ('m3_wsm.csv', {'frequency_format': 'wsm'}), ('m3.npz', {})):
        path = os.path.join(lab.outdir, name)
        sp.export_to_file(filename=path, **kw)
        back = Spectrum.import_from_file(path).sample_data
        bf, by = np.asarray(back['frequency'], float), np.asarray(back['dbFS'], float)
        inside = (bf > 490.1) & (bf < 519.9)
        if 'wsm' in name:
            # levels are on another scale; WSM has no "not scanned" mark, a gap must be written as occupied
            free_gap = int(np.count_nonzero(by[inside] < by.max() - 0.5))
            result('M3', 'PASS' if inside.any() and not free_gap else 'WARN', 'WSM CSV',
                   'разрыв 490-520 МГц: точек %d, из них выглядят свободными %d' % (inside.sum(), free_gap))
            continue
        loss = []
        for i in ix:
            near = np.abs(bf - f[i]) <= 0.0135
            loss.append(y[i] - by[near].max() if near.any() else np.inf)
        worst = max(loss) if loss else 0.
        ok = worst <= 0.6 and not inside.any()
        result('M3', 'PASS' if ok else 'WARN', name,
               'пиков %d, худшая потеря уровня %.2f дБ (порог 0,6); точек внутри разрыва %d (должно быть 0)' % (
                   len(loss), worst, inside.sum()))


def _handles():
    if sys.platform == 'win32':
        import ctypes
        k = ctypes.WinDLL('kernel32')
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.GetProcessHandleCount.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
        n = ctypes.c_ulong()
        k.GetProcessHandleCount(k.GetCurrentProcess(), ctypes.byref(n))
        return int(n.value)
    return len(os.listdir('/proc/self/fd')) if os.path.isdir('/proc/self/fd') else -1


@guard('M4', 'Старт / Стоп')
def m4_start_stop(lab, args):
    from wwb_scanner.scanner import main
    rnd = random.Random(20261222)
    n = 10 if args.quick else 40
    hung, errors, stop_t, h0, t0 = 0, 0, [], None, None
    for i in range(n):
        sc = main.Scanner(config=lab.config(470, 560, sweeps=20), history=None)
        th = threading.Thread(target=sc.run_scan, daemon=True)
        th.start()
        time.sleep(rnd.choice((0., 0.01, 0.1, rnd.uniform(0.1, 1.5), rnd.uniform(1.5, 4.))) * (0.1 if lab.simulate else 1))
        t = time.time()
        # a Stop that comes before run_scan began is not remembered by the scanner (known): asked again
        while th.is_alive() and time.time() - t < 30:
            sc.request_stop()
            th.join(0.2)
        stop_t.append(time.time() - t)
        if th.is_alive():
            hung += 1
            break
        if sc.error is not None and not sc.stop_requested:
            errors += 1
        if i == 2:
            h0, t0 = _handles(), threading.active_count()
    s = lab.scan('m4_after', 470, 480, sweeps=20)
    ok = not hung and not errors and s['processed'] == s['tiles'] and not s['error']
    leak = _handles() - (h0 or 0)
    result('M4', 'FAIL' if not ok else 'WARN' if leak > n or threading.active_count() > (t0 or 1) + 2 else 'PASS',
           'Старт / Стоп в случайный момент, %d раз' % len(stop_t),
           'зависаний %d, ошибок %d, остановка: медиана %.2f с, худшая %.2f с; дескрипторы %s → %s, потоки %s → %s; '
           'скан после этого: плиток %d из %d' % (
               hung, errors, sorted(stop_t)[len(stop_t) // 2], max(stop_t), h0, _handles(), t0,
               threading.active_count(), s['processed'], s['tiles']))


@guard('M5', 'время сборки точек')
def m5_merge_time(lab, args):
    from wwb_scanner.scan_objects.spectrum import Spectrum
    spent = [0., 0]
    real = Spectrum.add_sample_set

    def timed(self, **kw):
        t = time.perf_counter()
        try:
            return real(self, **kw)
        finally:
            spent[0] += time.perf_counter() - t
            spent[1] += 1
    Spectrum.add_sample_set = timed
    try:
        lo, hi = (470, 790) if args.quick or lab.simulate else lab.full
        s = lab.scan('m5', lo, hi, sweeps=20)
    finally:
        Spectrum.add_sample_set = real
    import numpy as np
    d = np.diff(s['f']) * 1e3
    retried = s['console'].count('retrying ')
    missing = len(s['missing'])
    share = 100. * spent[0] / max(s['time'], 1e-9)
    result('M5', 'PASS' if share < 3. or lab.simulate else 'WARN', 'сборка точек, скан %d-%d МГц' % (lo, hi),
           'скан %.1f с, плиток %d, сборка точек %.2f с = %.1f %% (%.2f мс на плитку); перечитывание сбойных плиток: %s; '
           'без данных %d; самый большой разрыв %.1f кГц' % (
               s['time'], s['tiles'], spent[0], share, 1e3 * spent[0] / max(1, spent[1]),
               'было' if retried else 'не понадобилось', missing, d.max() if d.size else 0.))


@guard('M6', 'спад к краю плитки')
def m6_rolloff(lab, args):
    import numpy as np
    line = lab.line
    seen = {}
    step = 0.5 if args.airspy else 0.1              # the tiles of the Airspy are five times wider
    for i in range(4 if args.quick else 8):
        s = lab.scan('m6_%d' % i, line - 2.4 * step * 10 + step * i, line + 2.6 * step * 10 + step * i, sweeps=40)
        for key, t in s['scanner'].sample_collection.sample_sets.items():
            f, p = np.asarray(t.frequencies, float), np.asarray(t.powers, float)
            if f.size != p.size or p.ndim != 1:
                continue
            m = np.abs(f - line) < 0.0126
            if m.any():
                seen.setdefault(int(round((line * 1e6 - key) / 1e3)), []).append(10 * np.log10(p[m].max()))
    if len(seen) < 4:
        result('M6', 'WARN', 'спад к краю плитки', 'линия найдена только при %d смещениях' % len(seen))
        return
    off = sorted(seen)
    lev = {o: float(np.mean(seen[o])) for o in off}
    far = 0.9 * max(abs(o) for o in off)
    mid = np.median([lev[o] for o in off if abs(o) <= far * 0.6] or list(lev.values()))
    edge = [lev[o] - mid for o in off if abs(o) >= far]
    result('M6', 'INFO', 'линия %.1f МГц в отдельных плитках: уровень от смещения к центру' % line,
           'к середине плитки, кГц: дБ — %s; на краю: %s' % (
               ', '.join('%+d: %+.2f' % (o, lev[o] - mid) for o in off),
               'худший %+.2f дБ' % min(edge) if edge else 'нет точек'))


@guard('M9', 'сигнал у самого Start')
def m9_start_edge(lab, args):
    import numpy as np
    line = lab.line
    cases = [('Start на линии, %g МС/с, окно %d' % (rate / 1e6, window), line, line + 4.6,
              {'sample_rate': rate, 'window': window})
             for rate, window in lab.cases if (rate, window) in ((2.4e6, 96), (2.4e6, 512), (2.56e6, 96)) or args.airspy]
    cases += [('диапазон 0,5 МГц, линия в 25 кГц от Start', line - 0.025, line + 0.475, {}),
              ('диапазон 1 МГц, линия в 25 кГц от Start', line - 0.025, line + 0.975, {})]
    for i, (title, lo, hi, kw) in enumerate(cases):
        s = lab.scan('m9_%d' % i, lo, hi, sweeps=20, **kw)
        f, y = s['f'], s['y']
        m = np.abs(f - line) <= 0.013
        over = float(y[m].max() - np.median(y)) if m.any() else None
        ok = over is not None and over > 5.
        result('M9', 'PASS' if ok else 'WARN', title,
               'первая точка %.4f МГц; линия %.1f: %s' % (
                   f[0] if f.size else float('nan'), line,
                   'точки в скане НЕТ' if over is None else '%+.1f дБ над полом' % over))


@guard('M7', 'перечисление донглов')
def m7_listing(lab, args):
    if args.simulate:
        result('M7', 'SKIP', 'перечисление донглов', 'без донгла')
        return
    from wwb_scanner.receivers.librtlsdr import RtlSdr
    took, found = [], []
    for _ in range(20):
        t = time.time()
        found = list(RtlSdr.get_device_serial_addresses())
        took.append(time.time() - t)
    same = len(found) - len(set(found))
    result('M7', 'PASS' if max(took) < 2. and not same else 'WARN', 'перечисление донглов, 20 раз',
           'донглов %d, медиана %.2f с, худшее %.2f с (порог 2 с)%s' % (
               len(found), sorted(took)[10], max(took),
               '; ВНИМАНИЕ: одинаковые серийные номера, при обрыве USB скан может перейти на другой донгл' if same else ''))


@guard('M10', 'перечитанные плитки')
def m10_reread(lab, args):
    """Airspy: a tile that lost samples is read again; with bins that are not a whole number of Hz its points were
    thrown away (audit 22.12.2026, A-1)."""
    import numpy as np
    n, reread, holes, failed, worst = (3 if args.quick else 20), 0, 0, 0, 0.
    for i in range(n):
        s = lab.scan('m10_%d' % i, 470, 790, window=512)
        if s['error'] or s['hung'] or s['f'].size < 2:
            failed += 1
            continue
        d = np.diff(s['f']) * 1e3
        worst = max(worst, float(d.max()))
        reread += 'retrying ' in s['console']
        holes += bool(d.max() > 1.5 * np.median(d))
    result('M10', 'PASS' if not holes and not failed else 'WARN', 'Airspy, окно 512, 470-790 МГц, %d сканов' % n,
           'сканов с перечитанными плитками %d, с дырой %d, неудачных %d; самый большой разрыв %.1f кГц' % (
               reread, holes, failed, worst))


@guard('MR', 'разброс уровня на 2,56 МС/с')
def mr_rates(lab, args):
    """22.12.2026: 0.98 dB between scans at 2.56 MS/s, 0.14 at 2.55. Interleaved, so that a change of the air
    hits both; every scan is kept."""
    import numpy as np
    keep, tiles = {}, {}
    for i in range(12):
        rate = (2.56e6, 2.55e6, 2.4e6)[i % 3]
        s = lab.scan('mr_%02d_%d' % (i, rate / 1e3), 470, 490, sample_rate=rate, sweeps=20)
        name = '%02d_%d' % (i, rate / 1e3)
        keep['f_' + name], keep['y_' + name] = s['f'], s['y']
        # the floor of every tile by itself, before the tiles are merged
        lev = [(k / 1e6, float(10 * np.log10(np.percentile(np.asarray(t.powers, float), 20))))
               for k, t in sorted(s['scanner'].sample_collection.sample_sets.items())
               if np.asarray(t.powers).ndim == 1 and np.size(t.powers)]
        keep['tiles_' + name] = np.array(lev)
        tiles.setdefault(rate, []).append((s, np.array(lev)))
    np.savez_compressed(os.path.join(lab.outdir, 'rates.npz'), **keep)
    for rate in sorted(tiles):
        lev = np.array([t[1][:, 1] for t in tiles[rate]])
        dev = lev - np.median(lev, axis=0)
        k = np.unravel_index(np.argmax(np.abs(dev)), dev.shape)
        noise = repeat_noise([t[0] for t in tiles[rate]])
        result('MR', 'INFO', '%.2f МС/с, %d сканов' % (rate / 1e6, len(lev)),
               'шум точки %s дБ; пол целых сканов %s дБ; самый отличный: плитка %.3f МГц в скане %d, %+.2f дБ; '
               'плиток дальше 1 дБ от медианы %d из %d' % (
                   '?' if noise is None else '%.3f' % noise,
                   ' / '.join('%.2f' % v for v in np.median(lev, axis=1)), tiles[rate][k[0]][1][k[1], 0], k[0] + 1,
                   dev[k], int((np.abs(dev) > 1.).sum()), dev.size))


def exit_child(how):
    """The real window with a data folder of its own; leaves by File > Quit (Qt.quit) or by closing the window."""
    from PySide6 import QtCore, QtQml, QtWidgets
    from wwb_scanner.ui.pyside import main as window
    show, keep = window.show_window, []

    def shown(win):
        show(win)
        c = QtQml.QQmlComponent(QtQml.qmlEngine(win))
        c.setData(('import QtQuick; Timer { interval: %d; running: true; property var win; onTriggered: %s }' % (
            random.randint(300, 1200), 'Qt.quit()' if how == 'quit' else 'win.close()')).encode(), QtCore.QUrl('x'))
        t = c.create()
        t.setProperty('win', win)
        keep.extend([c, t])
    window.show_window = shown
    assert QtWidgets is not None
    window.run(['wwb_scanner'])


@guard('M8', 'выход из программы')
def m8_exit(lab, args):
    import subprocess
    env = dict(os.environ, WWB_SCANNER_DATA=os.path.join(lab.outdir, 'exit_data'))
    n = 10 if args.quick else 40
    for how, title in (('quit', 'File > Quit'), ('close', 'крестик окна')):
        hung, bad = 0, {}
        for _ in range(n):
            p = subprocess.Popen([sys.executable, os.path.abspath(__file__), '--exit-child', how], env=env,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                code = p.wait(25)
                if code:
                    bad[code] = bad.get(code, 0) + 1
            except subprocess.TimeoutExpired:
                hung += 1
                p.kill()
                p.wait()
        result('M8', 'PASS' if not hung and not bad else 'FAIL', '%s, %d раз' % (title, n),
               'процесс остался висеть: %d; коды выхода не 0: %s' % (hung, bad or 'нет'))


def main():
    ap = argparse.ArgumentParser(description='Проверка старого кода сканера на железе')
    ap.add_argument('--quick', action='store_true')
    ap.add_argument('--replug', action='store_true')
    ap.add_argument('--rates', action='store_true')
    ap.add_argument('--airspy', action='store_true')
    ap.add_argument('--simulate', action='store_true')
    ap.add_argument('--out', default=None)
    ap.add_argument('--exit-child', default=None, help=argparse.SUPPRESS)
    args = ap.parse_args()
    if args.exit_child:
        return exit_child(args.exit_child)
    args.no_antenna = False
    started = datetime.datetime.now()
    outdir = args.out or os.path.join(Q.KIT, 'qa_upstream_report_' + ('airspy_' if args.airspy else 'rates_' if args.rates else '') + started.strftime('%Y%m%d-%H%M%S'))
    os.makedirs(outdir, exist_ok=True)
    log = io.open(os.path.join(outdir, 'console.txt'), 'w', encoding='utf-8')
    try:
        sys.__stdout__.reconfigure(errors='replace')
    except Exception:
        pass
    sys.stdout = Q.Tee(sys.__stdout__, log)
    sys.stderr = Q.Tee(sys.__stderr__, log)
    print('Отчёт: %s' % outdir)
    try:
        Q.check_environment(args)
        if args.airspy:
            import qa_airspy_hw as A
            lab = airspy_lab(outdir, args.simulate)
            if not A.a1_listing(args) or not A.a2_smoke(lab):
                print('Airspy не работает - остальные проверки пропущены.')
                return
            m1_rates(lab, args)
            m2_axis(lab, args)
            m3_formats(lab, args)
            m4_start_stop(lab, args)
            m5_merge_time(lab, args)
            m6_rolloff(lab, args)
            m9_start_edge(lab, args)
            m10_reread(lab, args)
            return
        lab = Lab3(outdir, simulate=args.simulate)
        if Q.h1_dongle(lab) is None or any(r[0] == 'H1' and r[1] == 'FAIL' for r in Q.RESULTS):
            print('Донгл не работает - остальные проверки пропущены.')
            return
        Q.h0_warmup(lab, seconds=90)
        if args.rates:
            mr_rates(lab, args)
            return
        m1_rates(lab, args)
        m2_axis(lab, args)
        m3_formats(lab, args)
        m4_start_stop(lab, args)
        m5_merge_time(lab, args)
        m6_rolloff(lab, args)
        m9_start_edge(lab, args)
        m7_listing(lab, args)
        m8_exit(lab, args)
        if args.replug:
            Q.h7_unplug(lab)
    except KeyboardInterrupt:
        result('X', 'WARN', 'прервано пользователем (Ctrl+C)')
    finally:
        counts = Q.write_report(outdir, args, started)
        print('\nГотово: %s' % ', '.join('%s %d' % kv for kv in sorted(counts.items())))
        print('Заархивируйте папку %s и пришлите.' % outdir)
        sys.stdout, sys.stderr = sys.__stdout__, sys.__stderr__
        log.close()
        os._exit(0)


if __name__ == '__main__':
    main()
