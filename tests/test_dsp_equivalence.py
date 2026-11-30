"""V23 stage 8b, items 2, 3 and 5: the faster engines against ``reference``."""
import re
import tracemalloc

import numpy as np
import pytest

import golden_scenarios as golden
import profile_scan
import sim
from wwb_scanner.scanner import dsp, psd, windows

FS = 2.4e6
home_fixture = profile_scan.home_fixture       # the fixture ``home``
LIMIT_DB = 0.01          # f32, every bin
LIMIT_REL = 1e-12        # opt64, every bin
NUMPY_2 = int(np.__version__.split('.')[0]) >= 2
f32_only = pytest.mark.skipif(not NUMPY_2, reason='single precision FFT needs NumPy 2')


def _noise(n, seed=5, level=0.2):
    r = np.random.default_rng(seed)
    return (r.standard_normal(n) + 1j * r.standard_normal(n)) * level


def _both(name, x, window, fs=FS, threads=1):
    f0, p0 = psd.welch(x, fs, window)
    f1, p1 = dsp.get_backend(name, threads).welch(x, fs, window)
    assert np.array_equal(f0, f1) and p1.dtype == np.float64 and p1.shape == p0.shape
    return p0, p1


def _sizes():
    """(window, samples): one segment, around a block, a whole tile."""
    out = []
    for n in (8, 82, 96, 102, 128, 240, 4096):
        block = dsp.block_segments(n, np.complex128)
        step = n - n // 2
        for nseg in (1, block - 1, block, block + 1, 3 * block + 7):
            if nseg >= 1:
                out.append((n, nseg * step + n // 2))
    out.append((96, 2048 * 40))
    return out


@pytest.mark.parametrize('n, samples', _sizes())
def test_opt64_psd(n, samples):
    p0, p1 = _both('opt64', _noise(samples), windows.get_window('hann', n))
    assert np.max(np.abs(p1 / p0 - 1.)) <= LIMIT_REL
    assert np.array_equal(p0, p1)       # the same sums in the same order


def test_opt64_more_segments_than_one_block_of_reference(monkeypatch):
    """psd.welch adds blocks of 64 MB one after the other."""
    monkeypatch.setattr(dsp, 'PSD_MAX_BYTES', 96 * 16 * 500)
    x, w = _noise(96 * 600 * 2), windows.get_window('hann', 96)
    for threads in (1, 3):
        monkeypatch.setattr(dsp, '_made', {})
        p1 = dsp.get_backend('opt64', threads).welch(x, FS, w)[1]
        assert np.array_equal(p1, psd.welch(x, FS, w, max_bytes=96 * 16 * 500)[1])


@f32_only
@pytest.mark.parametrize('n, samples', _sizes())
def test_f32_psd(n, samples):
    p0, p1 = _both('f32', _noise(samples), windows.get_window('hann', n))
    assert np.max(np.abs(10. * np.log10(p1 / p0))) <= LIMIT_DB


@pytest.mark.parametrize('name', ['opt64', pytest.param('f32', marks=f32_only)])
@pytest.mark.parametrize('window', ['hann', 'blackmanharris', 'flattop'])
@pytest.mark.parametrize('n', [96, 240])
def test_strong_carrier_next_to_a_weak_signal(name, window, n):
    """A carrier near full scale, a tone 70 dB below it and 8 bit noise."""
    t = np.arange(81920) / FS
    x = (0.9 * np.exp(2j * np.pi * 200e3 * t) + 0.9 * 10 ** (-70 / 20.) * np.exp(2j * np.pi * 450e3 * t)
         + _noise(t.size, level=(2. / 256.) / np.sqrt(12.)))
    x = (np.round((x.real + 1) * 127.5) / 127.5 - 1) + 1j * (np.round((x.imag + 1) * 127.5) / 127.5 - 1)
    p0, p1 = _both(name, x, windows.get_window(window, n))
    assert np.max(np.abs(10. * np.log10(p1 / p0))) <= LIMIT_DB


@pytest.mark.parametrize('name', ['opt64', pytest.param('f32', marks=f32_only)])
def test_threads_do_not_change_one_bit(name):
    x, w = _noise(81920), windows.get_window('hann', 96)
    one = dsp.get_backend(name, 1).welch(x, FS, w)[1]
    for threads in (2, 4):
        for _ in range(3):
            assert np.array_equal(one, dsp.get_backend(name, threads).welch(x, FS, w)[1])


@pytest.mark.parametrize('name', ['opt64', pytest.param('f32', marks=f32_only)])
def test_buffers_follow_another_tile_and_two_callers(name):
    """The scan thread (check readings) and the worker thread use one engine."""
    import threading
    be = dsp.get_backend(name, 2)
    cases = [(_noise(40960, s), windows.get_window('hann', n)) for s, n in
             enumerate((96, 240, 96, 102))]
    want = [be.welch(x, FS, w)[1] for x, w in cases]
    bad = []

    def work():
        for _ in range(10):
            for (x, w), p in zip(cases, want):
                if not np.array_equal(be.welch(x, FS, w)[1], p):
                    bad.append(w.size)
    ts = [threading.Thread(target=work) for _ in range(3)]
    [t.start() for t in ts]
    [t.join(60) for t in ts]
    assert not bad and not any(t.is_alive() for t in ts)


@pytest.mark.parametrize('name', ['opt64', pytest.param('f32', marks=f32_only)])
def test_same_errors_and_real_input_as_reference(name):
    be = dsp.get_backend(name)
    for args in ((np.zeros(1000), FS, np.ones(64), 128), (np.zeros(100, complex), FS, np.ones(128), 128)):
        with pytest.raises(ValueError) as a:
            psd.welch(*args)
        with pytest.raises(ValueError) as b:
            be.welch(*args)
        assert str(a.value) == str(b.value)
    x = _noise(4000).real
    assert np.array_equal(be.welch(x, FS, np.ones(64))[1], psd.welch(x, FS, np.ones(64))[1])
    x = _noise(4096).reshape(2, 2048)
    assert np.allclose(be.welch(x, FS, np.ones(64))[1], psd.welch(x, FS, np.ones(64))[1], rtol=1e-5)


@pytest.mark.parametrize('name', ['opt64', pytest.param('f32', marks=f32_only)])
# the tile of the factory settings and the one of the Airspy Mini (6 MS/s)
@pytest.mark.parametrize('n, samples', [(96, 2048 * 40), (240, 205312)])
def test_peak_memory_is_not_above_reference(name, n, samples):
    x, w = _noise(samples), windows.get_window('hann', n)

    def peak(be):
        tracemalloc.start()
        try:
            y = be.iq_to_complex(x)
            be.welch(y, FS, w)
            return tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
    dsp._made.clear()               # the buffers of the engine count too
    assert peak(dsp.get_backend(name)) <= peak(dsp.get_backend('reference'))


def test_f32_samples_are_single_precision():
    if not NUMPY_2:
        with pytest.raises(dsp.UnknownBackend) as e:
            dsp.get_backend('f32')
        assert 'NumPy 2' in str(e.value)
        return
    be = dsp.get_backend('f32')
    x = _noise(64)
    assert be.iq_to_complex(x).dtype == np.complex64
    y = x.astype(np.complex64)
    assert be.iq_to_complex(y) is y


def test_older_numpy(monkeypatch):
    """Without the ``out`` argument of np.fft (before NumPy 2.0); f32 is refused."""
    monkeypatch.setattr(dsp, 'NUMPY_2', False)
    monkeypatch.setattr(dsp, '_made', {})
    x, w = _noise(40960), windows.get_window('hann', 96)
    p0, p1 = _both('opt64', x, w)
    assert np.max(np.abs(p1 / p0 - 1.)) <= LIMIT_REL
    with pytest.raises(dsp.UnknownBackend) as e:
        dsp.get_backend('f32')
    assert 'NumPy 2' in str(e.value)


# --- whole scans

def _with_engine(monkeypatch, name, threads=None):
    real = _with_engine.real

    def pick(*a, **k):
        conf = real(*a, **k)
        conf['processing']['backend'] = name
        if threads:
            conf['processing']['dsp_threads'] = threads
        return conf
    monkeypatch.setattr(sim, 'make_config', pick)


_with_engine.real = sim.make_config


def _exports(scanner, folder):
    """The files of a scan, with a fixed time."""
    from wwb_scanner.file_handlers.exporters import wsm_csv
    sp = scanner.spectrum
    sp.timestamp_utc = 1.7e9
    sp.name = 'engine'
    out = {}
    for ext in ('csv', 'sdb2', 'sdb3'):
        fn = folder.join('engine.' + ext)
        sp.export_to_file(filename=str(fn))
        # sdb2 takes a new random id every time it is written
        out[ext] = re.sub(rb'id="\{[0-9a-f-]{36}\}"', b'id="{}"', fn.read_binary())
    text = wsm_csv(sp)
    out['wsm'] = text
    return out


@pytest.mark.parametrize('scenario', sorted(golden.SCENARIOS))
@pytest.mark.parametrize('name, threads', [('opt64', 2), pytest.param('f32', 1, marks=f32_only)])
def test_golden_scans(monkeypatch, tmpdir, scenario, name, threads):
    _with_engine(monkeypatch, 'reference')
    ref = golden.run(scenario, monkeypatch, tmpdir.mkdir('ref'))
    _with_engine(monkeypatch, name, threads)
    got = golden.run(scenario, monkeypatch, tmpdir.mkdir('got'))
    assert got.config.processing.backend == name
    f0, y0 = sim.spectrum_arrays(ref)
    f1, y1 = sim.spectrum_arrays(got)
    assert np.array_equal(f0, f1)
    assert np.max(np.abs(y1 - y0)) <= LIMIT_DB
    assert golden.compare(golden.metrics(got), golden.metrics(ref)) == []
    if name == 'opt64':
        folder = tmpdir.mkdir('files')       # sdb2 holds the path of the file
        a = _exports(ref, folder)
        b = _exports(got, folder)
        assert [k for k in a if a[k] != b[k]] == []


@pytest.mark.parametrize('name', ['opt64', pytest.param('f32', marks=f32_only)])
def test_airspy_scan(monkeypatch, tmpdir, home, name):
    """The Airspy Mini profile (6 MS/s window sizes) on the simulator."""
    spectra = []
    for engine in ('reference', name):
        conf = profile_scan.make('airspy_mini', processing={'backend': engine})
        air = sim.Air(noise=0.01, seed=4).tone(475.0e6, 0.05).tone(477.3e6, 0.7)
        sc, _ = profile_scan.scan(monkeypatch, conf, air)
        assert sc.config.processing.backend == engine
        spectra.append(sim.spectrum_arrays(sc))
    (f0, y0), (f1, y1) = spectra
    assert np.array_equal(f0, f1) and np.max(np.abs(y1 - y0)) <= LIMIT_DB


def test_the_measuring_tool_reports_every_engine():
    """Item 6 for all engines: tools/qa_perf.py --engine --all."""
    import os
    import subprocess
    import sys
    tool = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools',
                        'qa_perf.py')
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p),
               QT_QPA_PLATFORM='offscreen')
    p = subprocess.run([sys.executable, tool, '--engine', '--all', '--quick'], env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
    out = p.stdout.decode('utf-8', 'replace')
    assert p.returncode == 0, out[-2000:]
    rows = [line for line in out.splitlines() if line.startswith('| ')]
    engines = ['reference', 'opt64'] + (['f32'] if NUMPY_2 else [])
    for receiver in ('RTL-SDR', 'Airspy Mini'):
        for engine in engines:
            mine = [r for r in rows if r.startswith('| %s | %s |' % (receiver, engine))]
            # steps, scan, memory; threads for the engines that have them
            assert len(mine) == (3 if engine == 'reference' else 4), (receiver, engine, out[-3000:])
            assert all('nan' not in r for r in mine), mine
