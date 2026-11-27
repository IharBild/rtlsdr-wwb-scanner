"""V22.14 block 9: small findings of the audits (hygiene).

AUD23-12  the range of the dongle is written in one place
AUD23-13  an export that can not be written names the file of the user
FMT-03    the range message of the WSM export does not speak of WWB
BLD-01/02 the portable build: driver v8, the license of libusb
CODE-04   keep_awake declares the argument types
DM-01     passes of a shape that does not fit are refused
ARCH-05   SampleArray.to_json / from_json
cliS-04   a selftest report that can not be written is a failure
sto-02    the history is standard JSON (no NaN / Infinity)
dng-02    the overload detector sees a saturated ADC below 1 MHz (simulator)
"""
import ctypes
import importlib.util
import json
import os
import sys
import types

import numpy as np
import pytest

import wwb_scanner
from wwb_scanner.file_handlers import exporters as E
from wwb_scanner.scan_objects.passes import ScanPasses
from wwb_scanner.scan_objects.samplearray import SampleArray
from wwb_scanner.scan_objects.spectrum import Spectrum
from wwb_scanner.utils import dbstore

import sim

# the checkout the package comes from (portable tests are skipped elsewhere)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(wwb_scanner.__file__)))


def test_one_range_of_the_dongle():
    from wwb_scanner import bands, limits
    from wwb_scanner.scanner import cleanup, config, main
    assert (limits.MIN_FREQ_MHZ, limits.MAX_FREQ_MHZ) == (0.5, 1766.0)
    assert config.MAX_FREQ_MHZ == bands.DONGLE_MAX_MHZ == limits.MAX_FREQ_MHZ
    assert main.MAX_TUNER_FREQ_HZ == 1766000000
    assert cleanup.CALIBRATION_RANGE_MHZ == (0.5, 1766.0)


def test_export_error_names_the_users_file(tmp_path, monkeypatch):
    target = str(tmp_path / 'show.csv')

    def refuse(src, dst):
        raise PermissionError(13, 'Access is denied', src, None, dst)
    monkeypatch.setattr(dbstore, '_replace', refuse)
    with pytest.raises(PermissionError) as info:
        E.write_atomic(target, b'470000,-90\r\n')
    text = str(info.value)
    assert 'show.csv' in text and '.part' not in text and 'read-only' in text
    assert info.value.filename == target
    assert os.listdir(str(tmp_path)) == []              # no leftover


def _spectrum(lo, hi, n=401):
    sp = Spectrum()
    sp.add_sample_set(frequency=np.linspace(lo, hi, n), dbFS=np.full(n, -95.0))
    return sp


def test_wsm_range_messages_do_not_speak_of_wwb(caplog):
    with pytest.raises(ValueError) as info:
        E.wsm_levels(_spectrum(2100, 2110))
    assert 'WSM' in str(info.value) and 'WWB' not in str(info.value)
    caplog.set_level('WARNING')
    E.wsm_csv(_spectrum(25, 35))
    text = ' '.join(r.getMessage() for r in caplog.records)
    assert 'WSM export: only 30-2000 MHz' in text and 'WWB' not in text
    with pytest.raises(ValueError, match='WWB accepts'):
        E.wwb_grid(_spectrum(2100, 2110))


def test_portable_build_names_driver_v8_and_ships_the_libusb_license():
    p = os.path.join(ROOT, 'tools', 'portable', 'build.py')
    if not os.path.exists(p):
        pytest.skip('no tools/portable in this copy')
    src = open(p, encoding='utf-8').read()
    assert 'driver v7' not in src and 'driver v8' in src
    assert "'COPYING.libusb.LGPL-2.1'" in src and 'shutil.copy2(LIBUSB_LICENSE' in src
    lic = os.path.join(ROOT, 'drivers', 'rtlsdr-scanner-v8', 'source', 'COPYING.libusb.LGPL-2.1')
    if os.path.isdir(os.path.join(ROOT, 'drivers')):
        assert os.path.getsize(lic) > 10000
    readme = open(os.path.join(os.path.dirname(p), 'README_PORTABLE.txt'), encoding='utf-8').read()
    assert readme.count('COPYING.libusb.LGPL-2.1') == 2          # both languages


def test_keep_awake_declares_the_types(monkeypatch):
    from wwb_scanner.scanner import main
    calls = []

    class Func(object):
        def __call__(self, flags):
            calls.append(flags)
            return 0x80000000
    func = Func()
    windll = types.SimpleNamespace(kernel32=types.SimpleNamespace(SetThreadExecutionState=func))
    monkeypatch.setattr(ctypes, 'windll', windll, raising=False)
    monkeypatch.setattr(main.sys, 'platform', 'win32')
    assert main.keep_awake(True) is True and main.keep_awake(False) is True
    assert calls == [0x80000001, 0x80000000]
    assert func.argtypes == [ctypes.c_uint32] and func.restype is ctypes.c_uint32


def test_passes_of_a_wrong_shape_are_refused():
    f = np.array([470.0, 470.025, 470.05, 470.075])
    with pytest.raises(ValueError, match='do not fit'):
        ScanPasses(f, np.zeros((2, 2)), [None, None])     # divides evenly
    with pytest.raises(ValueError, match='do not fit'):
        ScanPasses(f, np.zeros((4, 3)), [None] * 3)
    assert len(ScanPasses(f, np.zeros((3, 4)), [1., 2., 3.])) == 3
    assert len(ScanPasses(f, np.zeros(4), [None])) == 1
    assert len(ScanPasses(f, np.zeros((0, 4)), [])) == 0


@pytest.mark.parametrize('weighted', [False, True])
def test_samplearray_json_round_trip(weighted):
    a = SampleArray.create(frequency=np.array([100.0, 101.0]), dbFS=np.array([-50.0, -60.0]))
    if weighted:
        a.insert_sorted(SampleArray.create(frequency=np.array([100.0, 102.0]),
                                           dbFS=np.array([-40.0, -70.0])))
    b = SampleArray.from_json(a.to_json())
    assert np.array_equal(b.data, a.data) and b.keep_sorted == a.keep_sorted
    if weighted:
        assert np.array_equal(b.counts_if_weighted(), a.counts_if_weighted())
    else:
        assert b.counts_if_weighted() is None


def test_selftest_without_a_report_fails(tmp_path, monkeypatch, capsys):
    from wwb_scanner.ui import selftest
    from wwb_scanner.ui.pyside import qt
    monkeypatch.setattr(selftest, '_lines_and_ok', lambda engine, problems: (['OK window'], True))
    monkeypatch.setattr(qt, 'exec_app', lambda app: 0)
    timer = types.SimpleNamespace(setSingleShot=lambda v: None, start=lambda ms: None,
                                  timeout=types.SimpleNamespace(connect=lambda f: None))
    monkeypatch.setattr(qt.QtCore, 'QTimer', lambda: timer)
    app = types.SimpleNamespace(quit=lambda: None)
    engine = types.SimpleNamespace(rootObjects=lambda: [])
    assert selftest.finish(app, engine, str(tmp_path / 'report.txt'), []) == 0
    capsys.readouterr()
    assert selftest.finish(app, engine, str(tmp_path), []) == 1       # a folder
    out = capsys.readouterr().out
    assert 'report not written' in out and 'PROBLEMS' in out and 'all right' not in out


def test_history_is_standard_json(tmp_path):
    path = str(tmp_path / 'db.json')
    db = dbstore.JsonDB(path)
    db.table('t').insert({'a': float('nan'), 'b': [1.5, float('-inf')],
                          'c': {'d': np.float64('inf')}, 'e': 2.0})
    text = open(path, encoding='utf-8').read()

    def refuse(name):
        raise AssertionError('not JSON: %s' % name)
    json.loads(text, parse_constant=refuse)
    row = dbstore.JsonDB(path).table('t').all()[0]
    assert row['a'] is None and row['b'] == [1.5, None] and row['c'] == {'d': None}
    assert row['e'] == 2.0


def test_saturated_adc_below_1_mhz_is_reported(monkeypatch, tmpdir):
    """dng-02: the detector looks at the samples, whatever the frequency."""
    air = sim.Air(noise=0.01).tone(0.9e6, 1.5)
    sc, sdr, dt = sim.run_scan(monkeypatch, tmpdir, 0.5, 2.0, sdr_kwargs={'air': air},
                               auto_gain=False)
    coll = sc.sample_collection
    assert coll.overload and any(lo < 0.9 < hi for lo, hi, r in coll.overload), coll.overload


def test_qa_pc_memory_call_on_windows_is_typed(monkeypatch):
    """drv-01: the 64-bit process handle must not be passed as an int."""
    from ctypes import wintypes
    path = os.path.join(os.path.dirname(wwb_scanner.__file__), os.pardir, 'tools', 'qa_pc.py')
    if not os.path.exists(path):
        path = os.path.join(os.path.dirname(__file__), os.pardir, 'tools', 'qa_pc.py')
    if not os.path.exists(path):
        pytest.skip('no tools/qa_pc.py in this copy')
    monkeypatch.setattr(sys, 'path', list(sys.path))
    spec = importlib.util.spec_from_file_location('qa_pc_drv01', path)
    qa_pc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(qa_pc)

    class Function:
        argtypes = restype = None

        def __init__(self, body):
            self.body = body

        def __call__(self, *args):
            assert self.argtypes is not None and self.restype is not None, 'untyped call'
            return self.body(*args)

    answer = [1]

    def memory_info(handle, counters, size):
        counters._obj.WorkingSetSize = 123 * 10**6
        return answer[0]

    class Dll:
        def __init__(self, name):
            if name == 'kernel32':
                self.GetCurrentProcess = Function(lambda: wintypes.HANDLE(-1).value)
            else:
                self.GetProcessMemoryInfo = Function(memory_info)

    with monkeypatch.context() as m:
        m.setattr(ctypes, 'WinDLL', Dll, raising=False)
        m.setattr(os, 'name', 'nt')
        good = qa_pc.rss_mb()
        answer[0] = 0
        failed = qa_pc.rss_mb()
    assert good == 123.0 and failed == 0.0
