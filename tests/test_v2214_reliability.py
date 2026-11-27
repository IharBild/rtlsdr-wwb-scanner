"""V22.14, block 6: reliability (audits of 23-24.11.2026).

STAB-01       the set-up of the dongle after opening has a time limit.
USB-01        a hanging USB call on one dongle does not keep another one open.
ORCH-03       a scan opens a dead dongle anew at most MAX_SCAN_REOPENS times.
arch-05       dongles.json: a temporary file of its own and a lock.
drv-02        a dongle without a serial number stays "no-serial" after a restart.
drv-04        a library that did not load once is tried again.
AUD23-15      a points file without a record keeps its number.
STAB-HIST-01  points are written to a temporary file of their own.
sto-04/05     a folder as history, an unsafe points name: an error, not "empty".
rel-03/04     a second Stop, "saved" after a failed save.
ORCH-04       scan_finished comes also when the result can not be collected.
"""
import logging
import os
import threading
import time

import numpy as np
import pytest

import sim
from wwb_scanner.scanner import main, sdrwrapper, sample_processing as sp


def _patch(monkeypatch, tmpdir, factory):
    from wwb_scanner import scan_dll
    from wwb_scanner.utils import dbstore
    monkeypatch.setattr(sdrwrapper, 'RtlSdr', factory)
    monkeypatch.setitem(scan_dll._cache, 'lib', None)
    monkeypatch.setattr(dbstore.DBStore, 'DB_PATH', str(tmpdir.join('db.json')))
    monkeypatch.setattr(dbstore.DBStore, 'SCAN_DB_PATH', str(tmpdir.join('scan_db.json')))
    monkeypatch.setattr(dbstore.db_store, '_db', None)
    monkeypatch.setattr(dbstore.db_store, '_scan_db', None)
    monkeypatch.setenv('HOME', str(tmpdir))
    monkeypatch.setenv('USERPROFILE', str(tmpdir))
    monkeypatch.setenv('WWB_SCANNER_DATA', str(tmpdir.join('data')))


def _factory(made, cls=sim.FakeRtlSdr, **kw):
    def factory(serial_number=None, device_index=None):
        made.append(cls(serial_number=serial_number, **kw))
        return made[-1]
    return factory


def _wait_unstuck(limit=15.):
    end = time.monotonic() + limit
    while sp.stuck_usb_calls() and time.monotonic() < end:
        time.sleep(0.05)
    assert not sp.stuck_usb_calls()


def _hang_somewhere(seconds):
    """A USB call that hangs, not on any dongle of the test."""
    with pytest.raises(sp.SdrTimeout):
        sp.run_with_timeout(time.sleep, 0.05, seconds)
    assert sp.stuck_usb_calls()


# ------------------------------------------------------------------ STAB-01

class _SetupHangs(sim.FakeRtlSdr):
    """The dongle stops answering when the sample rate is set."""
    @sim.FakeRtlSdr.sample_rate.setter
    def sample_rate(self, v):
        self.in_call += 1
        try:
            time.sleep(2.0)
        finally:
            self.in_call -= 1
        self._fs = float(v)


def test_a_hanging_setup_ends_the_scan_with_an_error(monkeypatch, tmpdir):
    made = []
    _patch(monkeypatch, tmpdir, _factory(made, _SetupHangs))
    monkeypatch.setattr(sdrwrapper, 'OPEN_TIMEOUT_S', 0.4)
    monkeypatch.setattr(sdrwrapper, '_ABANDONED', [])
    sc = main.Scanner(config=sim.make_config(470, 476), history=None)
    t0 = time.monotonic()
    sc.run_scan()
    assert time.monotonic() - t0 < 1.8, 'the scan waited for the hanging call'
    assert sc.error is not None and 'did not answer' in str(sc.error)
    assert len(made) == 1
    # not closed under the hanging call (libusb would abort the program)
    assert made[0].device_opened and made[0].closed_under_call == 0
    assert sdrwrapper._ABANDONED == [made[0]]
    assert sc.sdr_wrapper.sdr is None and sc._stopped.is_set()
    _wait_unstuck()


# ------------------------------------------------------------------- USB-01

def test_a_hang_elsewhere_does_not_keep_a_new_dongle_open(monkeypatch, tmpdir):
    made = []
    _patch(monkeypatch, tmpdir, _factory(made))
    monkeypatch.setattr(sdrwrapper, '_ABANDONED', [])
    _hang_somewhere(1.0)
    w = main.Scanner(config=sim.make_config(470, 476), history=None).sdr_wrapper
    assert w.open_sdr() is not None
    w.close_sdr()
    assert made[-1].device_opened is False and sdrwrapper._ABANDONED == []
    _wait_unstuck()


# ------------------------------------------------------------------ ORCH-03

def test_a_dead_dongle_is_opened_anew_only_a_few_times(monkeypatch, tmpdir):
    made = []
    _patch(monkeypatch, tmpdir, _factory(made))
    sc = main.Scanner(config=sim.make_config(470, 476), history=None)
    got = []
    for _ in range(main.MAX_SCAN_REOPENS + 3):
        rx = sc._usable_receiver()
        got.append(rx is not None)
        sc.sdr_wrapper.close_sdr()
    assert got == [True] * main.MAX_SCAN_REOPENS + [False] * 3, got
    assert len(made) == main.MAX_SCAN_REOPENS


def test_the_next_run_counts_the_reopens_anew(monkeypatch, tmpdir):
    made = []
    _patch(monkeypatch, tmpdir, _factory(made))
    sc = main.Scanner(config=sim.make_config(470, 476), history=None)
    sc._reopens = main.MAX_SCAN_REOPENS
    sc.run_scan()
    assert sc.error is None and sc._reopens == 0


# --------------------------------------------------------- arch-05, drv-02

def test_a_dongle_without_serial_stays_no_serial(monkeypatch, tmpdir):
    from wwb_scanner import dongles
    monkeypatch.setenv('WWB_SCANNER_DATA', str(tmpdir))
    assert dongles.active() is None
    dongles.use('')
    assert dongles.active() == ''
    dongles.reset()                                     # the program started again
    assert dongles.active() == ''
    assert os.path.basename(dongles.calibration_dir()) == dongles.NO_SERIAL
    left = [n for n in os.listdir(os.path.dirname(dongles.registry_path())) if n.endswith('.tmp')]
    assert left == [], left


def test_two_writers_of_the_dongle_list_lose_nothing(monkeypatch, tmpdir):
    from wwb_scanner import dongles
    monkeypatch.setenv('WWB_SCANNER_DATA', str(tmpdir))
    errors = []

    def writer(prefix):
        # as another program: its own lock object, no shared thread lock
        for i in range(15):
            try:
                with dongles._registry_lock():
                    dongles._register('%s%02d' % (prefix, i), None)
            except Exception as exc:
                errors.append(exc)
    threads = [threading.Thread(target=writer, args=(p,)) for p in 'ab']
    for t in threads:
        t.start()
    for t in threads:
        t.join(60)
    assert not errors, errors
    assert len(dongles.load_registry()['dongles']) == 30


def test_a_failed_write_of_the_dongle_list_leaves_no_temporary_file(monkeypatch, tmpdir):
    from wwb_scanner import dongles
    monkeypatch.setenv('WWB_SCANNER_DATA', str(tmpdir))
    dongles.use('A')
    with pytest.raises(TypeError):
        dongles._save_registry({'bad': object()})
    folder = os.path.dirname(dongles.registry_path())
    assert [n for n in os.listdir(folder) if n.endswith('.tmp')] == []
    assert dongles.active() == 'A'


# ------------------------------------------------------------------- drv-04

def test_a_library_that_did_not_load_is_tried_again(monkeypatch):
    import builtins
    from wwb_scanner import scan_dll
    monkeypatch.setattr(scan_dll, '_cache', {})
    real = builtins.__import__
    tries = []

    def failing(name, *a, **k):
        if name.startswith('rtlsdr'):
            tries.append(name)
            raise OSError('the file is in use (injected)')
        return real(name, *a, **k)
    monkeypatch.setattr(builtins, '__import__', failing)
    assert scan_dll._lib() is None
    assert scan_dll._lib() is None
    assert len(tries) >= 2 and 'lib' not in scan_dll._cache


# ------------------------------------------------- history (AUD23-15, sto-*)

def _spectrum():
    from wwb_scanner.scan_objects import Spectrum
    s = Spectrum(name='test')
    s.add_sample_set(frequency=470. + np.arange(20) * 0.025, dbFS=-100. + np.arange(20) * 0.1,
                     force_lower_freq=True)
    return s


def _store(monkeypatch, tmpdir):
    from wwb_scanner.utils import dbstore
    store = dbstore.DBStore()
    store.DB_PATH = str(tmpdir.join('db.json'))
    store.SCAN_DB_PATH = str(tmpdir.join('scan_index.json'))
    return store


def test_a_points_file_without_a_record_keeps_its_number(monkeypatch, tmpdir):
    store = _store(monkeypatch, tmpdir)
    first = _spectrum()
    store.add_scan(first)
    assert first.eid == 1
    # a scan whose record was never written: points file number 2 is there
    open(os.path.join(store.scans_dir, 'scan_00002_20261127-120000_470-470.5MHz.npz'), 'wb').close()
    second = _spectrum()
    store.add_scan(second)
    assert second.eid == 3
    names = sorted(os.listdir(store.scans_dir))
    assert [n[:10] for n in names] == ['scan_00001', 'scan_00002', 'scan_00003'], names
    assert store.get_scan(3)['sample_data'].size == 20


def test_a_failed_save_of_points_leaves_no_temporary_file(monkeypatch, tmpdir):
    store = _store(monkeypatch, tmpdir)

    def full(target, **k):
        if hasattr(target, 'write'):
            target.write(b'half')
        else:
            with open(target, 'wb') as fh:
                fh.write(b'half')
        raise OSError(28, 'No space left on device (injected)')
    monkeypatch.setattr(np, 'savez_compressed', full)
    with pytest.raises(OSError):
        store.add_scan(_spectrum())
    assert os.listdir(store.scans_dir) == []
    assert store.get_scan(1) is None


def test_a_folder_in_the_place_of_the_history_is_an_error(tmpdir):
    from wwb_scanner.utils import dbstore
    path = tmpdir.mkdir('scan_index.json')
    with pytest.raises(IOError, match='is a folder'):
        dbstore.JsonDB(str(path)).table('scans_performed').all()


def test_an_unsafe_points_name_is_said(monkeypatch, tmpdir):
    store = _store(monkeypatch, tmpdir)
    sp_ = _spectrum()
    store.add_scan(sp_)
    store.update_scan(sp_.eid, sample_data_file='../elsewhere.npz')
    rec = store.get_scan(sp_.eid)
    assert 'not a plain file name' in rec['points_error'] and not rec.get('sample_data')


# ----------------------------------------------------------- rel-03, rel-04

def test_a_second_stop_is_not_a_stop_during_the_start(monkeypatch, tmpdir, caplog):
    made = []
    _patch(monkeypatch, tmpdir, _factory(made, read_delay=0.15))
    caplog.set_level(logging.INFO, logger='wwb_scanner')
    sc = main.Scanner(config=sim.make_config(470, 490), history=None)
    th = threading.Thread(target=sc.run_scan, daemon=True)
    th.start()
    end = time.monotonic() + 20
    while not (made and made[0].calls['read_samples'] >= 2) and time.monotonic() < end:
        time.sleep(0.01)
    assert sc.request_stop() is True
    assert sc.request_stop() is True
    th.join(30)
    assert not th.is_alive() and sc.error is None
    assert sc.stop_requested and not sc.stopped_early
    assert 'while the scan is starting' not in caplog.text


def test_saved_is_not_printed_when_the_save_failed(monkeypatch, tmpdir, capsys):
    made = []
    _patch(monkeypatch, tmpdir, _factory(made))
    from wwb_scanner.scan_objects import Spectrum

    def no(self, *a, **k):
        raise IOError('the history is locked (injected)')
    monkeypatch.setattr(Spectrum, 'save_to_dbstore', no)
    sc = main.Scanner(config=sim.make_config(470, 476))
    sc.run_scan()
    out = capsys.readouterr().out
    assert sc.history_error is not None
    assert 'not saved, total' in out
    assert not [line for line in out.splitlines() if line.startswith('saved, total')]


# ------------------------------------------------------------------ ORCH-04

class _Rec(object):
    def __init__(self):
        self.events = []
    def emit(self, name, **kw):
        self.events.append((name, kw))


def test_scan_finished_comes_when_the_result_can_not_be_collected(monkeypatch, tmpdir):
    from wwb_scanner import service
    made = []
    _patch(monkeypatch, tmpdir, _factory(made))

    def broken(cls, *a, **k):
        raise RuntimeError('collect broke (injected)')
    monkeypatch.setattr(service.ScanResult, 'collect', classmethod(broken))
    bus = _Rec()
    sc = main.Scanner(config=sim.make_config(470, 476), history=None)
    result = service.run(sc, bus=bus)
    finished = [kw for name, kw in bus.events if name == 'scan_finished']
    assert finished and finished[0]['result'] is result
    assert 'collect broke' in result.error and not result.ok
    assert result.spectrum is sc.spectrum and result.missing_tiles == [] and result.ranges == []


def test_scan_finished_comes_when_the_passes_can_not_be_joined(monkeypatch, tmpdir):
    from wwb_scanner import service
    from wwb_scanner.scan_objects import Spectrum
    from wwb_scanner.scanner.config import ScanConfig
    made = []
    _patch(monkeypatch, tmpdir, _factory(made))

    def broken(self, *a, **k):
        raise RuntimeError('set_passes broke (injected)')
    monkeypatch.setattr(Spectrum, 'set_passes', broken)
    svc = service.ScanService(history=None)
    svc.start(ScanConfig(sim.make_config(470, 476)), passes=2)
    result = svc.wait(60)
    assert result is not None and 'set_passes broke' in result.error
