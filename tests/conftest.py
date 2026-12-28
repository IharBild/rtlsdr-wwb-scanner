import os
import sys
import types

import pytest
import numpy as np

@pytest.fixture(scope='session', autouse=True)
def qapp():
    """T-1 (deep test of 27.12.2026): one full QApplication for the whole process. The first Qt application
    object stays for good, and a test that had made a QCoreApplication or a QGuiApplication left the next one
    without widgets (abort, segfault) - which one came first depended on the order of the tests."""
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:                                 # the core tests run without Qt
        yield None
        return
    args = ['pytest'] if os.environ.get('QT_QPA_PLATFORM') else ['pytest', '-platform', 'offscreen']
    app = QApplication.instance() or QApplication(args)
    yield app

@pytest.fixture(autouse=True)
def _forget_hung_usb_calls():
    """V18.1: a test that makes a USB call hang on purpose would make every
    later scan in this process refuse to start (as it must on a real
    dongle). Each test starts with a "fresh dongle"."""
    yield
    try:
        from wwb_scanner.scanner import sample_processing
        stuck = getattr(sample_processing, '_STUCK', None)
        if stuck is not None:
            del stuck[:]
    except ImportError:
        pass

@pytest.fixture(autouse=True)
def _no_active_dongle():
    """V22.4: the active dongle (wwb_scanner/dongles.py) is process-wide;
    each test starts without one."""
    from wwb_scanner import dongles
    dongles.reset()
    yield
    dongles.reset()

@pytest.fixture(autouse=True)
def _own_data_folder(monkeypatch):
    """V22.9 (external audit AUD-30): with WWB_SCANNER_DATA set on the
    computer (the audit, the portable build) 7 tests read and wrote the data
    of the user; every test starts without it (tests that want a data
    folder set their own)."""
    from wwb_scanner import paths
    monkeypatch.delenv(paths.ENV_VAR, raising=False)
    monkeypatch.setattr(paths, '_override', None)
    yield

@pytest.fixture
def tmp_db_store(tmpdir, monkeypatch):
    db_root = tmpdir.mkdir('db_root')
    db_path = db_root.join('db.json')
    scan_db_path = db_root.join('scan_db.json')
    monkeypatch.setattr('wwb_scanner.utils.dbstore.DBStore.DB_PATH', str(db_path))
    monkeypatch.setattr('wwb_scanner.utils.dbstore.DBStore.SCAN_DB_PATH', str(scan_db_path))
    return {'db_path':db_path, 'scan_db_path':scan_db_path}

@pytest.fixture
def random_samples():
    def gen(n=1024, rs=2.048e6, fc=800e6):
        a = np.random.randint(low=-128, high=128, size=n)
        # V22.6: scipy only for the tests; V22.8: skipped without it (clean install)
        signal = pytest.importorskip('scipy.signal')
        sig = signal.hilbert(a / 256.)
        freqs, Pxx = signal.welch(sig, fs=rs, return_onesided=False)
        if np.count_nonzero(Pxx) != Pxx.size:
            ix = np.argwhere(Pxx==0)
            Pxx[ix] += 1. / 1e8
        s_ix = np.argsort(freqs)
        freqs = freqs[s_ix]
        Pxx = Pxx[s_ix]

        freqs += fc
        Pxx *= fc
        freqs /= 1e6

        return freqs, sig, Pxx
    return gen

@pytest.fixture
def data_files():
    base_path = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(base_path, 'data')

    files = {}
    for fn in os.listdir(data_dir):
        if os.path.splitext(fn)[1] not in ['.csv', '.sdb2']:
            continue
        s = os.path.splitext(os.path.basename(fn))[0]
        start_freq, end_freq = [float(v) for v in s.split('-')]
        fkey = (start_freq, end_freq)
        skey = os.path.splitext(fn)[1].strip('.')
        if fkey not in files:
            files[fkey] = {}
        files[fkey][skey] = os.path.join(data_dir, fn)

    return files


# The dongle driver is not needed by the tests; use a stub if it is not installed.
try:
    import rtlsdr  # noqa: F401
except Exception:
    _stub = types.ModuleType('rtlsdr')
    _stub.RtlSdr = object
    sys.modules['rtlsdr'] = _stub


@pytest.fixture(autouse=True)
def _no_real_dongle_library(monkeypatch):
    """V22.3: tests use simulated dongles whose device pointer is not a real
    one. When a real librtlsdr is loadable (the user's PC; LD_LIBRARY_PATH
    in the sandbox), scan_dll would pass that pointer to it: a crash on
    Linux, an exception on Windows. Every test starts without the library;
    a test that wants one sets scan_dll._cache['lib'] itself."""
    try:
        from wwb_scanner import scan_dll
    except Exception:
        return
    monkeypatch.setitem(scan_dll._cache, 'lib', None)


@pytest.fixture(autouse=True)
def _no_real_airspy(monkeypatch):
    """PC run of 28.12.2026: with an Airspy Mini plugged in, 7 window tests failed - the window
    took the real receiver. The library search (also in processes a test starts) points at
    nothing; a test that wants a library names it itself."""
    try:
        from wwb_scanner.receivers import airspy
    except ImportError:
        return
    monkeypatch.setenv(airspy.LIBRARY_ENV, os.path.join(os.path.dirname(__file__), 'no-libairspy-here'))


def pytest_collection_modifyitems(config, items):
    """V23: mark the tests of slow_tests.txt as "slow" (tools/check.py --fast),
    without editing the test files."""
    listed = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'slow_tests.txt')
    with open(listed, encoding='utf-8') as fh:
        slow = {line.strip() for line in fh if line.strip() and not line.startswith('#')}
    for item in items:
        if item.nodeid in slow:
            item.add_marker(pytest.mark.slow)
