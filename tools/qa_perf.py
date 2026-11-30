"""QA plan group P: speed and memory without the dongle.

python tools/qa_perf.py             -> prints one line per measurement
python tools/qa_perf.py --pipeline  -> only P12: scan with and without the tile pipeline
python tools/qa_perf.py --engine    -> only P13: the processing of a tile by steps,
                                       RTL-SDR 2.4 and Airspy Mini 6 MS/s (V23, stage 8b)
                    --engine --quick: fewer repetitions and a short range
"""
import cProfile
import ctypes
import io
import logging
import os
import platform
import pstats
import sys
import threading
import time
import tracemalloc

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, os.path.join(ROOT, 'tests')]
import conftest  # noqa: F401  (rtlsdr stub)
import numpy as np
from numpy.lib.stride_tricks import as_strided
import sim
from wwb_scanner.receivers.profile import get_profile
from wwb_scanner.scanner import dsp, sample_processing as sp, sdrwrapper, main as smain
from wwb_scanner.scan_objects import Spectrum
from wwb_scanner.utils import dbstore
from wwb_scanner import scan_dll
import tempfile

TMP = tempfile.mkdtemp(prefix='qa_perf_')
os.environ['HOME'] = TMP
dbstore.DBStore.DB_PATH = os.path.join(TMP, 'db.json')
dbstore.DBStore.SCAN_DB_PATH = os.path.join(TMP, 'scan_db.json')
scan_dll._cache['lib'] = None


def full_scan(start, end, profile=False, **cfg):
    made = []
    def factory(serial_number=None):
        s = sim.FakeRtlSdr(air=sim.Air(noise=0.03), quantize=False)
        made.append(s)
        return s
    sdrwrapper.RtlSdr = factory
    sc = smain.Scanner(config=sim.make_config(start, end, **cfg))
    sdrwrapper.RtlSdr = factory
    pr = cProfile.Profile() if profile else None
    t0 = time.time()
    if pr:
        pr.enable()
    sc.run_scan()
    if pr:
        pr.disable()
    return sc, time.time() - t0, pr


def p1_tile_compute():
    sdrwrapper.RtlSdr = lambda serial_number=None: sim.FakeRtlSdr()
    sc = smain.Scanner(config=sim.make_config(470, 480))
    with sc.sdr_wrapper:
        _ = sc.step_size
        coll = sp.SampleCollection(scanner=sc)
        for sweeps in (20, 40, 80, 160):
            sc.sweeps_per_scan = sweeps
            ss = sp.SampleSet(scanner=sc, collection=coll, center_frequency=600e6)
            n = sweeps * 2048
            ss.raw = ((np.random.randn(n) + 1j * np.random.randn(n)) * 0.03).reshape(sweeps, 2048)
            coll.scanner = type('S', (), {'on_sample_set_processed': lambda self, s: None})()
            t0 = time.time()
            for _ in range(20):
                ss.raw = ((np.random.randn(n) + 1j * np.random.randn(n)) * 0.03).reshape(sweeps, 2048)
                ss.process_samples()
            print('P1 tile calculation (welch + crop), %3d x 2048 samples: %.1f ms' % (sweeps, (time.time() - t0) / 20 * 1000))


def p2_merge_growth():
    spec = Spectrum()
    f0 = 0.0
    times = []
    for k in range(2279):
        f = np.round(f0 + np.arange(-37, 38) * 0.025, 6)
        f = f[np.abs(f - f0) > 0.03]
        t0 = time.time()
        spec.add_sample_set(frequency=f, magnitude=np.ones(f.size) * 1e-10, center_frequency=f0 * 1e6,
                            force_lower_freq=True)
        times.append(time.time() - t0)
        f0 = round(f0 + 0.775, 6)
    t = np.array(times) * 1000
    print('P2 merge per tile: first 10%% %.2f ms, last 10%% %.2f ms (x%.1f), total %.1f s for 2279 tiles'
          % (t[:228].mean(), t[-228:].mean(), t[-228:].mean() / t[:228].mean(), t.sum() / 1000))


def p3_p4_full_scan():
    sc, dt, pr = full_scan(0.5, 1766, profile=True)
    tiles = len(sc.sample_collection.sample_sets)
    print('P3 full scan 0-1766 MHz without USB time: %.1f s, %d tiles, %.1f ms per tile (Python part)'
          % (dt, tiles, dt / tiles * 1000))
    s = io.StringIO()
    pstats.Stats(pr, stream=s).sort_stats('tottime').print_stats(12)
    lines = [l for l in s.getvalue().splitlines() if l.strip() and (l.strip()[0].isdigit())][:12]
    print('P4 top functions by own time (calls, tottime s, function):')
    for l in lines:
        parts = l.split()
        print('    %10s %8s  %s' % (parts[0], parts[1], ' '.join(parts[5:])[-90:]))


def p5_memory():
    tracemalloc.start()
    sc, dt, _ = full_scan(0.5, 1766)
    cur, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print('P5 memory of full scan (Python heap): now %.0f MB, peak %.0f MB' % (cur / 1e6, peak / 1e6))
    return sc


def p6_finalisation(sc):
    from wwb_scanner.ui.pyside import graph  # needs PySide6
    t0 = time.time(); sc.spectrum.crop(0, 1766); t1 = time.time()
    sc.spectrum.eid = None
    sc.spectrum.save_to_dbstore(); t2 = time.time()
    p = os.path.join(TMP, 'x.csv'); sc.spectrum.export_to_file(filename=p, frequency_format='khz'); t3 = time.time()
    p = os.path.join(TMP, 'x.sdb2'); sc.spectrum.export_to_file(filename=p); t4 = time.time()
    xy = np.zeros(sc.spectrum.sample_data.size, graph.GRAPH_DTYPE)
    xy['x'] = sc.spectrum.sample_data.data['frequency']; xy['y'] = sc.spectrum.sample_data.data['dbFS']
    t5 = time.time(); d = graph.decimate_max(xy, graph.group_size_for(70640)); t6 = time.time()
    print('P6 finalisation 70 641 points: crop %.2f s, save to database %.2f s, CSV %.2f s, sdb2 %.2f s'
          % (t1 - t0, t2 - t1, t3 - t2, t4 - t3))
    print('P7 chart decimation 70 641 -> %d points: %.1f ms' % (d.size, (t6 - t5) * 1000))


def p10_timing_overhead():
    a = full_scan(470, 570)[1]
    orig = sp.SampleSet._tick
    sp.SampleSet._tick = lambda self, stage: None
    b = full_scan(470, 570)[1]
    sp.SampleSet._tick = orig
    print('P10 scan-timing report overhead: %.2f s with, %.2f s without (%.1f %%)' % (a, b, (a - b) / b * 100))


def p11_settling():
    """Real IQ: how long after the start of a recording the level is not yet
    steady (the recordings start right after tuning)."""
    rep = sim.IQReplay()
    if not rep.available():
        print('P11 skipped: no IQ recordings')
        return
    for fc, (iq, fs) in sorted(rep.rec.items()):
        blk = 2048
        n = min(iq.size // blk, 400)
        p = 10 * np.log10(np.mean(np.abs(iq[:n * blk].reshape(n, blk) - np.mean(iq)) ** 2, axis=1))
        ref = np.median(p[n // 2:])
        bad = np.flatnonzero(np.abs(p - ref) > 0.5)
        settle = (bad.max() + 1) * blk if bad.size and bad.max() < n // 2 else 0
        print('P11 %.1f MHz: level steady (within 0.5 dB) after %d samples (%.1f ms); first block %+.2f dB'
              % (fc / 1e6, settle, settle / fs * 1000, p[0] - ref))


class TimedDongle(sim.FakeRtlSdr):
    """A dongle whose reading takes the receive time (n / fs) and almost no
    CPU: one block of noise, made once, is handed out again and again."""
    TUNE_S = 0.021              # set_center_freq of the owner's scan
    _block = None

    def _read_samples(self, num_samples):
        self.calls['read_samples'] += 1
        t_end = time.perf_counter() + num_samples / self._fs
        if TimedDongle._block is None or TimedDongle._block.size < num_samples:
            rng = np.random.RandomState(1)
            n = max(num_samples, 1 << 17)
            TimedDongle._block = (rng.randn(n) + 1j * rng.randn(n)) * 0.03
        x = TimedDongle._block[:num_samples].copy()
        time.sleep(max(0., t_end - time.perf_counter()))
        return x


def p12_pipeline(start=470, end=700, repeats=3):
    """V23 stage 8: the same scan with and without processing beside the reading."""
    res = {}
    for _ in range(repeats):
        for on in (False, True):
            sdrwrapper.RtlSdr = lambda serial_number=None: TimedDongle(tune_delay=TimedDongle.TUNE_S)
            cfg = sim.make_config(start, end)
            cfg['processing']['pipeline'] = on
            sc = smain.Scanner(config=cfg, history=None)
            sc.run_scan()
            rows = sc.sample_collection.timing._durations()
            wall = max(r['end'] for r in rows) - rows[0]['start']
            mean = {k: sum(r[k] for r in rows) / len(rows) * 1000
                    for k in ('tune', 'read', 'process', 'insert')}
            res.setdefault(on, []).append((wall, len(rows), mean))
    out = {}
    for on in (False, True):
        runs = sorted(res[on], key=lambda r: r[0])
        wall, tiles, m = runs[len(runs) // 2]
        out[on] = wall
        print('P12 pipeline %-3s %d tiles: %.2f s (runs %s), per tile %.1f ms; tune %.1f, samples %.1f, '
              'welch+crop %.1f, merge %.1f ms' % ('on' if on else 'off', tiles, wall,
              ', '.join('%.2f' % r[0] for r in res[on]), wall / tiles * 1000,
              m['tune'], m['read'], m['process'], m['insert']))
    print('P12 saved by the pipeline: %.2f s = %.1f %%' % (out[False] - out[True],
                                                       (out[False] - out[True]) / out[False] * 100))


# ------------------------------------------------------------ P13 (V23, stage 8b)

ENGINES = ('reference',)        # the tables of item 6; --all adds the other engines
PROFILES = (('RTL-SDR', None, 2.4e6), ('Airspy Mini', 'airspy_mini', 6e6))


def welch_steps(x, fs, window):
    """psd.welch step by step: (Pxx, seconds in window and FFT, seconds in
    summing). The caller checks that Pxx is bit for bit that of psd.welch."""
    x = np.ascontiguousarray(x, dtype=np.complex128).ravel()
    win = np.asarray(window, dtype=np.float64)
    n = win.size
    step = n - n // 2
    nseg = (x.size - n // 2) // step
    segs = as_strided(x, shape=(nseg, n), strides=(x.strides[0] * step, x.strides[0]),
                      writeable=False)
    acc = np.zeros(n, dtype=np.float64)
    block = max(1, int((64 << 20) // (n * 16)))
    t_fft = t_sum = 0.
    for a in range(0, nseg, block):
        t0 = time.perf_counter()
        spec = np.fft.fft(segs[a:a + block] * win, axis=1)
        t1 = time.perf_counter()
        acc += (spec.real * spec.real + spec.imag * spec.imag).sum(axis=0)
        t2 = time.perf_counter()
        t_fft += t1 - t0
        t_sum += t2 - t1
    return acc * (1. / (fs * float((win * win).sum())) / nseg), t_fft, t_sum


def median_ms(values):
    return float(np.median(values)) * 1000


def conversion_rtl(n, discard, repeats):
    """Bytes of the dongle -> complex128, as pyrtlsdr does it: the discarded
    reading and the tile."""
    try:
        from rtlsdr.rtlsdr import BaseRtlSdr
        convert, how = (lambda raw: BaseRtlSdr.packed_bytes_to_iq(None, raw)), 'pyrtlsdr itself'
    except Exception:
        def convert(raw):
            iq = np.ctypeslib.as_array(raw).astype(np.float64).view(np.complex128)
            iq /= 127.5
            iq -= (1 + 1j)
            return iq
        how = 'the operations of pyrtlsdr 0.5.1, copied (pyrtlsdr could not be loaded)'
    rng = np.random.RandomState(1)
    raws = [(ctypes.c_ubyte * (2 * k)).from_buffer_copy(rng.bytes(2 * k)) for k in (discard, n)]
    times = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        for raw in raws:
            convert(raw)
        times.append(time.perf_counter() - t0)
    return median_ms(times), how


def conversion_airspy(n, settle, repeats, dtype=None):
    """The program's part with libairspy buffers: the callback copy of every
    buffer of a tile (also of the discarded ones) and read() (join, float64,
    limit, complex128). The conversion inside libairspy is not included."""
    from fake_airspy import BUFFER, FakeAirspyLib, Transfer
    from wwb_scanner.receivers import airspy
    rx = airspy.AirspyReceiver(lib=FakeAirspyLib(auto=False))
    rx.sample_rate = 6000000
    if dtype is not None:
        rx.sample_dtype = dtype
    rng = np.random.RandomState(1)
    data = ((rng.randn(BUFFER) + 1j * rng.randn(BUFFER)) * 0.03).astype(np.complex64)
    t = Transfer()
    t.samples, t.sample_count, t.dropped_samples = data.ctypes.data, BUFFER, 0
    pointer = ctypes.cast(ctypes.pointer(t), airspy.CALLBACK._argtypes_[0])
    copies, reads = [], []
    try:
        for _ in range(repeats):
            rx.tune(500e6)
            count = -(-(settle + n) // BUFFER)
            t0 = time.perf_counter()
            for _ in range(count):
                rx._on_samples(pointer)
            t1 = time.perf_counter()
            rx.read(n)
            t2 = time.perf_counter()
            copies.append(t1 - t0)
            reads.append(t2 - t1)
    finally:
        rx.close()
    return median_ms(copies), median_ms(reads)


def open_for(profile, lib=None):
    """Make the scanner open the stand-in of ``profile``."""
    if profile is None:
        sdrwrapper.RtlSdr = lambda serial_number=None: TimedDongle(tune_delay=TimedDongle.TUNE_S)
        return
    from wwb_scanner.receivers import airspy

    class Backend(object):
        def __call__(self, serial_number=None, device_index=None):
            return airspy.AirspyReceiver(serial_number, device_index, lib=lib)

        def get_device_serial_addresses(self):
            return airspy.serial_numbers(lib)
    sdrwrapper.Airspy = Backend()


def engine_config(profile, fs, start, end, processing=None):
    cfg = sim.make_config(start, end)
    cfg['processing'].update(processing or {})
    if profile is not None:
        cfg['device']['profile'] = profile
        cfg['device']['gain'] = 10
        cfg['sampling']['sample_rate'] = fs
    return cfg


def tile_compute(profile, fs, repeats):
    """One tile through SampleSet.process_samples: steps in ms and bytes."""
    from fake_airspy import FakeAirspyLib
    open_for(profile, FakeAirspyLib(auto=False))
    sc = smain.Scanner(config=engine_config(profile, fs, 470, 480), history=None)
    with sc.sdr_wrapper:
        _ = sc.step_size
        coll = sp.SampleCollection(scanner=sc)
        ss = sp.SampleSet(scanner=sc, collection=coll, center_frequency=600e6)
        coll.scanner = type('S', (), {'on_sample_set_processed': lambda self, s: None})()
        shape = (ss.sweeps_per_scan, ss.samples_per_sweep)
        n = shape[0] * shape[1]
        rng = np.random.RandomState(1)
        tile = ((rng.randn(n) + 1j * rng.randn(n)) * 0.03).reshape(shape)
        window = sp.make_window(sc.sampling_config.window_type, ss.window_size)
        rate = sc.sample_rate
        reference = sp._psd.welch(tile.ravel(), rate, window, ss.window_size)[1]
        total, inside, fft, add, checks = [], [], [], [], []
        welch = sp._psd.welch
        spent = []

        def timed(*a, **k):
            t0 = time.perf_counter()
            out = welch(*a, **k)
            spent.append(time.perf_counter() - t0)
            return out
        for _ in range(repeats):
            P, a, b = welch_steps(tile, rate, window)
            assert np.array_equal(P, reference), 'the replica of psd.welch differs'
            fft.append(a)
            add.append(b)
            ss.raw = tile.copy()
            del spent[:]
            sp._psd.welch = timed
            try:
                t0 = time.perf_counter()
                ss.process_samples()
                total.append(time.perf_counter() - t0)
            finally:
                sp._psd.welch = welch
            inside.append(sum(spent))
            t0 = time.perf_counter()
            sp.dead_buffer(tile)
            sp.clip_ratio(tile.ravel())
            checks.append(time.perf_counter() - t0)
        ss.raw = tile.copy()
        tracemalloc.start()
        before = tracemalloc.get_traced_memory()[0]
        ss.process_samples()
        peak = tracemalloc.get_traced_memory()[1] - before
        tracemalloc.stop()
    return {'samples': n, 'window': ss.window_size, 'fft': median_ms(fft), 'sum': median_ms(add),
            'other': median_ms([t - w for t, w in zip(total, inside)]),
            'process': median_ms(total), 'checks': median_ms(checks),
            'tile_bytes': tile.nbytes, 'peak': peak}


class CountLost(logging.Handler):
    def __init__(self):
        super().__init__(logging.WARNING)
        self.tiles = []

    def emit(self, record):
        if 'were lost on the way' in record.getMessage():
            self.tiles.append(record.args[0])


def timed_scans(profile, fs, start, end, repeats, processing=None):
    """Scans with the pipeline on and reading at the speed of the receiver."""
    from fake_airspy import PacedAirspyLib
    runs = []
    for _ in range(repeats):
        open_for(profile, None if profile is None else PacedAirspyLib())
        count = CountLost()
        logging.getLogger(sp.__name__).addHandler(count)
        try:
            tracemalloc.start()
            sc = smain.Scanner(config=engine_config(profile, fs, start, end, processing),
                              history=None)
            sc.run_scan()
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
        finally:
            logging.getLogger(sp.__name__).removeHandler(count)
        assert sc.error is None, sc.error
        # a second scan without tracemalloc: tracing slows the processing
        open_for(profile, None if profile is None else PacedAirspyLib())
        count = CountLost()
        logging.getLogger(sp.__name__).addHandler(count)
        try:
            sc = smain.Scanner(config=engine_config(profile, fs, start, end, processing),
                              history=None)
            sc.run_scan()
        finally:
            logging.getLogger(sp.__name__).removeHandler(count)
        assert sc.error is None, sc.error
        rows = sc.sample_collection.timing._durations()
        mean = {k: sum(r[k] for r in rows) / len(rows) * 1000
                for k in ('tune', 'read', 'process', 'insert')}
        runs.append({'tiles': len(rows), 'wall': max(r['end'] for r in rows) - rows[0]['start'],
                     'lost_tiles': len(set(count.tiles)), 'lost_reads': len(count.tiles),
                     'peak': peak, **mean})
    runs.sort(key=lambda r: r['wall'])
    out = dict(runs[len(runs) // 2])
    out['walls'] = ', '.join('%.2f' % r['wall'] for r in runs)
    out['lost_tiles'] = max(r['lost_tiles'] for r in runs)
    out['lost_reads'] = max(r['lost_reads'] for r in runs)
    return out


def p13_engine(quick=False):
    repeats = 3 if quick else 21
    start, end = (470, 480) if quick else (470, 700)
    print('P13 %s, Python %s, numpy %s, %d CPU(s); median of %d repetitions; scans %d-%d MHz, '
          'median of %d' % (platform.platform(), platform.python_version(), np.__version__,
                            os.cpu_count(), repeats, start, end, 1 if quick else 3))
    steps, times, lost, memory, notes = [], [], [], [], []
    for name, key, fs in PROFILES:
        for engine in ENGINES:
            c = tile_compute(key, fs, repeats)
            settle = (sp.NUM_SAMPLES_DISCARDED if key is None else
                      get_profile(key).settle_samples)
            if key is None:
                conv, how = conversion_rtl(c['samples'], settle, repeats)
                convert = '%.2f' % conv
                notes.append('RTL-SDR conversion: %s.' % how)
            else:
                copy, read = conversion_airspy(c['samples'], settle, repeats)
                conv = copy + read
                convert = '%.2f (callback %.2f + read %.2f)' % (conv, copy, read)
            s = timed_scans(key, fs, start, end, 1 if quick else 3)
            steps.append('| %s | %s | %d | %d | %s | %.2f | %.2f | %.2f | %.2f |' % (
                name, engine, c['samples'], c['window'], convert, c['fft'], c['sum'], c['other'],
                c['checks']))
            busy = s['process'] + s['insert']
            receive = s['tune'] + s['read']
            times.append('| %s | %s | %d | %.1f | %.1f | %.1f | %.2f | %.1f | %.2f | %s |' % (
                name, engine, s['tiles'], (settle + c['samples']) / fs * 1000, s['tune'],
                s['read'], busy, receive, busy / receive, s['walls']))
            lost.append('| %s | %s | %s |' % (name, engine, 'not modelled (blocking read)'
                        if key is None else '%d of %d tiles (%d readings)'
                        % (s['lost_tiles'], s['tiles'], s['lost_reads'])))
            memory.append('| %s | %s | %.2f | %.2f | %.1f |' % (
                name, engine, c['tile_bytes'] / 1e6, c['peak'] / 1e6, s['peak'] / 1e6))

    def table(title, head, rows):
        print('\n%s\n\n%s\n%s' % (title, head, '|' + '---|' * (head.count('|') - 1)))
        print('\n'.join(rows))
    table('P13a one tile by steps, ms', '| Receiver | Engine | Samples | Window | Conversion | '
          'Window and FFT | Summing | Other of process_samples | dead/clip check |', steps)
    table('P13b scan with the pipeline on, mean per tile, ms',
          '| Receiver | Engine | Tiles | Receive time of the samples (n/fs) | Tune | Reading | '
          'Processing and insert | Tune and reading | Processing / reception | Scan runs, s |', times)
    table('P13c tiles with lost samples', '| Receiver | Engine | Lost |', lost)
    table('P13d memory, MB (Python heap)', '| Receiver | Engine | Tile as complex128 | '
          'Peak of process_samples above the start | Peak of the scan |', memory)
    print('\nwelch replica equals psd.welch bit for bit')
    print('dsp_threads: not applicable, the engine "reference" has no threads of its own '
          '(the setting comes with the backend "opt64")')
    print('\n'.join(notes))


def tile_backend(profile, fs, engine, repeats):
    """One tile through SampleSet.process_samples with ``engine``: ms, bytes."""
    from fake_airspy import FakeAirspyLib
    open_for(profile, FakeAirspyLib(auto=False))
    sc = smain.Scanner(config=engine_config(profile, fs, 470, 480, {'backend': engine}),
                       history=None)
    be = dsp.get_backend(engine)
    with sc.sdr_wrapper:
        _ = sc.step_size
        coll = sp.SampleCollection(scanner=sc)
        ss = sp.SampleSet(scanner=sc, collection=coll, center_frequency=600e6)
        coll.scanner = type('S', (), {'on_sample_set_processed': lambda self, s: None,
                                      'config': sc.config})()
        shape = (ss.sweeps_per_scan, ss.samples_per_sweep)
        n = shape[0] * shape[1]
        rng = np.random.RandomState(1)
        tile = ((rng.randn(n) + 1j * rng.randn(n)) * 0.03).reshape(shape)
        window = sp.make_window(sc.sampling_config.window_type, ss.window_size)
        rate = sc.sample_rate
        raw = be.iq_to_complex(tile)
        convert, welch, total, checks = [], [], [], []
        for _ in range(repeats):
            t0 = time.perf_counter()
            be.iq_to_complex(tile)
            t1 = time.perf_counter()
            be.welch(raw, rate, window, ss.window_size)
            t2 = time.perf_counter()
            sp.dead_buffer(raw)
            be.clip_ratio(raw.ravel())
            t3 = time.perf_counter()
            ss.raw = raw.copy()
            t4 = time.perf_counter()
            ss.process_samples()
            total.append(time.perf_counter() - t4)
            convert.append(t1 - t0)
            welch.append(t2 - t1)
            checks.append(t3 - t2)
        dsp._made.clear()               # the buffers of the engine count too
        tracemalloc.start()
        before = tracemalloc.get_traced_memory()[0]
        ss.raw = be.iq_to_complex(tile)
        ss.process_samples()
        peak = tracemalloc.get_traced_memory()[1] - before
        tracemalloc.stop()
        threads = {}
        if engine != 'reference':
            for k in (1, 2, 4):
                many = dsp.get_backend(engine, k)
                times = []
                for _ in range(repeats):
                    t0 = time.perf_counter()
                    many.welch(raw, rate, window, ss.window_size)
                    times.append(time.perf_counter() - t0)
                threads[k] = median_ms(times)
    return {'samples': n, 'window': ss.window_size, 'cast': median_ms(convert),
            'welch': median_ms(welch), 'checks': median_ms(checks), 'process': median_ms(total),
            'peak': peak, 'threads': threads}


def p13_backends(quick=False):
    """Item 6 for every engine (--engine --all)."""
    repeats = 3 if quick else 41
    start, end = (470, 480) if quick else (470, 700)
    engines = ['reference', 'opt64'] + (['f32'] if dsp.NUMPY_2 else [])
    print('P13 engines, %s, Python %s, numpy %s, %d CPU(s); median of %d repetitions; scans '
          '%d-%d MHz, median of %d' % (platform.platform(), platform.python_version(),
                                       np.__version__, os.cpu_count(), repeats, start, end,
                                       1 if quick else 3))
    steps, scans, memory, threads = [], [], [], []
    for name, key, fs in PROFILES:
        for engine in engines:
            c = tile_backend(key, fs, engine, repeats)
            settle = (sp.NUM_SAMPLES_DISCARDED if key is None else
                      get_profile(key).settle_samples)
            if key is None:
                conv = conversion_rtl(c['samples'], settle, repeats)[0] + c['cast']
            else:
                conv = sum(conversion_airspy(c['samples'], settle, repeats,
                                             dsp.get_backend(engine).sample_dtype))
            s = timed_scans(key, fs, start, end, 1 if quick else 3, {'backend': engine})
            busy = s['process'] + s['insert']
            receive = s['tune'] + s['read']
            steps.append('| %s | %s | %.2f | %.2f | %.2f | %.2f |' % (
                name, engine, conv, c['welch'], c['checks'], c['process']))
            scans.append('| %s | %s | %d | %.1f | %.2f | %.3f | %s | %s |' % (
                name, engine, s['tiles'], receive, busy, busy / receive, s['walls'],
                'not modelled' if key is None else '%d of %d' % (s['lost_tiles'], s['tiles'])))
            memory.append('| %s | %s | %.2f | %.1f |' % (name, engine, c['peak'] / 1e6,
                                                         s['peak'] / 1e6))
            if c['threads']:
                t = c['threads']
                threads.append('| %s | %s | %.2f | %.2f | %.2f | %.2f | %.2f |' % (
                    name, engine, t[1], t[2], t[4], t[1] / t[2], t[1] / t[4]))

    def table(title, head, rows):
        print('\n%s\n\n%s\n%s' % (title, head, '|' + '---|' * (head.count('|') - 1)))
        print('\n'.join(rows))
    table('P13e one tile, ms', '| Receiver | Engine | Conversion (with the discarded samples) | '
          'Welch | dead/clip check | process_samples |', steps)
    table('P13f scan with the pipeline on, mean per tile, ms', '| Receiver | Engine | Tiles | '
          'Tune and reading | Processing and insert | Processing / reception | Scan runs, s | '
          'Tiles with lost samples |', scans)
    table('P13g memory, MB (Python heap)', '| Receiver | Engine | Peak of one tile above the '
          'start | Peak of the scan |', memory)
    table('P13h Welch of a tile with dsp_threads, ms', '| Receiver | Engine | 1 | 2 | 4 | '
          'Speed-up 2 | Speed-up 4 |', threads)


if __name__ == '__main__':
    if sys.argv[1:3] == ['--engine', '--all']:
        p13_backends(quick='--quick' in sys.argv[3:])
        sys.exit(0)
    if sys.argv[1:2] == ['--engine']:
        p13_engine(quick='--quick' in sys.argv[2:])
        sys.exit(0)
    if sys.argv[1:] == ['--pipeline']:
        p12_pipeline()
        sys.exit(0)
    p1_tile_compute()
    p2_merge_growth()
    p3_p4_full_scan()
    sc = p5_memory()
    try:
        p6_finalisation(sc)
    except ImportError:
        print('P6/P7 need PySide6')
    p10_timing_overhead()
    p11_settling()
    p12_pipeline()
