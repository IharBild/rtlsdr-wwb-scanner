"""V23 stage 8: a tile is processed while the next one is received.

The pipeline must not change any number or the order of the tiles, its queue
is bounded, an error in the processing stops the scan and keeps what was
measured, and Stop processes every tile that was already taken.
"""
import threading
import time

import numpy as np
import pytest

import sim
from wwb_scanner.scanner import config as config_mod
from wwb_scanner.scanner import main, sample_processing as sp, sdrwrapper
from wwb_scanner.scanner.pipeline import TilePipeline
from wwb_scanner.scanner.scan_timing import ScanTiming

READ_S = 0.02        # simulated receive time of one read


@pytest.fixture(autouse=True)
def _home(monkeypatch, tmpdir):
    from wwb_scanner import scan_dll
    from wwb_scanner.utils import dbstore
    monkeypatch.setitem(scan_dll._cache, 'lib', None)
    monkeypatch.setattr(dbstore.DBStore, 'DB_PATH', str(tmpdir.join('db.json')))
    monkeypatch.setattr(dbstore.DBStore, 'SCAN_DB_PATH', str(tmpdir.join('scan_db.json')))
    monkeypatch.setattr(dbstore.db_store, '_db', None)
    monkeypatch.setattr(dbstore.db_store, '_scan_db', None)
    monkeypatch.setenv('HOME', str(tmpdir))
    monkeypatch.setenv('USERPROFILE', str(tmpdir))
    monkeypatch.setenv('WWB_SCANNER_DATA', str(tmpdir.join('data')))


class Scan(object):
    """One scan of the simulator; records who processed which tile when."""
    def __init__(self, monkeypatch, pipeline=True, delay=0., start=470, end=480,
                 sdr=None, hook=None, **cfg):
        self.made = []
        kw = dict(read_delay=0.)
        kw.update(sdr or {})
        monkeypatch.setattr(sdrwrapper, 'RtlSdr',
                            lambda serial_number=None, device_index=None: self._new(kw))
        conf = sim.make_config(start, end, **cfg)
        conf['processing']['pipeline'] = pipeline
        self.processed = []          # (key, thread name) in the order of insertion
        self.log = []                # ('read', n) / ('processed', n)
        real = sp.SampleSet.tile_psd
        orig_insert = sp.SampleCollection.on_sample_set_processed
        scan = self

        def slow_psd(ss, samples):
            if hook is not None:
                hook(scan, ss)
            if delay:
                time.sleep(delay)
            return real(ss, samples)

        def insert(coll, ss):
            orig_insert(coll, ss)
            scan.processed.append((ss.center_frequency, threading.current_thread().name))
        monkeypatch.setattr(sp.SampleSet, 'tile_psd', slow_psd)
        monkeypatch.setattr(sp.SampleCollection, 'on_sample_set_processed', insert)
        self.sc = main.Scanner(config=conf, history=None)

    def _new(self, kw):
        dev = sim.FakeRtlSdr(**kw)
        self.made.append(dev)
        return dev

    def run(self, limit=60.):
        th = threading.Thread(target=self.sc.run_scan, daemon=True, name='test-scan')
        th.start()
        th.join(limit)
        assert not th.is_alive(), 'the scan hangs'
        return self

    @property
    def coll(self):
        return self.sc.sample_collection

    def levels(self):
        d = self.sc.spectrum.sample_data
        return np.asarray(d['frequency']).copy(), np.asarray(d['dbFS']).copy()


def _no_worker_left():
    end = time.monotonic() + 5
    while time.monotonic() < end:
        if not [t for t in threading.enumerate() if t.name.startswith(TilePipeline.THREAD_NAME)]:
            return True
        time.sleep(0.01)
    return False


def test_pipeline_is_on_by_default_and_off_for_raw_scans():
    assert config_mod.ProcessingConfig().pipeline is True
    # calibrations and other scans "exactly as measured" use the plain path
    assert config_mod.raw_processing()['pipeline'] is False


@pytest.mark.parametrize('delay', [0., READ_S, 5 * READ_S], ids=['0x', '1x', '5x'])
def test_result_does_not_depend_on_the_processing_speed(monkeypatch, delay):
    with monkeypatch.context() as m:
        ref = Scan(m, pipeline=False, sdr=dict(read_delay=READ_S / 2)).run()
    with monkeypatch.context() as m:
        got = Scan(m, pipeline=True, delay=delay, sdr=dict(read_delay=READ_S / 2)).run()
    f0, y0 = ref.levels()
    f1, y1 = got.levels()
    assert f0.size > 100
    assert np.array_equal(f0, f1) and np.array_equal(y0, y1)
    assert [k for k, _ in got.processed] == [k for k, _ in ref.processed]
    assert got.sc.error is None and not got.coll.aborted
    assert _no_worker_left()


def test_clipped_tiles_give_the_same_result_and_stay_in_the_scan_thread(monkeypatch):
    def air():
        a = sim.Air(noise=0.01)
        a.tone(474.3e6, 1.6)
        return a
    kw = dict(start=470, end=480, auto_gain=True)
    with monkeypatch.context() as m:
        ref = Scan(m, pipeline=False, sdr=dict(air=air(), gain_affects=True), **kw).run()
    with monkeypatch.context() as m:
        got = Scan(m, pipeline=True, delay=0.01, sdr=dict(air=air(), gain_affects=True), **kw).run()
    clipped = [k for k, s in got.coll.sample_sets.items() if s.gain_drop > 0]
    assert 0 < len(clipped) < len(got.coll.sample_sets)
    assert np.array_equal(ref.levels()[1], got.levels()[1])
    where = dict((k, n) for k, n in got.processed)
    for k, s in got.coll.sample_sets.items():
        if s.clip_ratio_first is not None:
            assert where[k] == 'test-scan', k
    assert any(n.startswith(TilePipeline.THREAD_NAME) for _, n in got.processed)
    assert [k for k, _ in got.processed] == sorted(got.coll.sample_sets)


@pytest.mark.parametrize('pipeline', [True, False])
def test_which_thread_processes(monkeypatch, pipeline):
    s = Scan(monkeypatch, pipeline=pipeline).run()
    names = set(n for _, n in s.processed)
    if pipeline:
        assert all(n.startswith(TilePipeline.THREAD_NAME) for n in names), names
    else:
        assert names == {'test-scan'}


def test_next_tile_is_read_while_the_last_one_is_processed(monkeypatch):
    waited = []

    def hook(scan, ss):
        if waited:
            return
        # the first tile waits here until the second tile has been read
        end = time.monotonic() + 10
        while scan.made[0].calls['read_samples'] < 4 and time.monotonic() < end:
            time.sleep(0.005)
        waited.append(scan.made[0].calls['read_samples'])
    Scan(monkeypatch, hook=hook).run()
    assert waited[0] >= 4          # two reads (discard + data) per tile


def test_the_queue_is_bounded(monkeypatch):
    ahead = []

    def hook(scan, ss):
        time.sleep(0.01)
        ahead.append(scan.made[0].calls['read_samples'] // 2 - len(scan.processed))
    s = Scan(monkeypatch, hook=hook).run()
    assert len(ahead) == len(s.coll.sample_sets) > 5
    # two tiles accepted (one in work, one waiting) and one more already read
    assert max(ahead) <= TilePipeline.DEPTH + 1
    assert max(ahead) >= TilePipeline.DEPTH


@pytest.mark.parametrize('where', ['middle', 'last'])
def test_an_error_in_the_processing_stops_the_scan(monkeypatch, caplog, where):
    n = {'calls': 0}

    def hook(scan, ss):
        n['calls'] += 1
        bad = 4 if where == 'middle' else len(scan.coll.sample_sets)
        if n['calls'] == bad:
            raise ValueError('injected processing error')
    s = Scan(monkeypatch, hook=hook, end=490).run()
    coll = s.coll
    total = len(coll.sample_sets)
    assert coll.aborted
    assert 'processing of the tile' in coll.abort_reason
    assert 'injected processing error' in caplog.text
    assert 'The measured part is kept' in caplog.text
    assert s.sc.error is None
    assert s.levels()[0].size > 0                      # what was measured is kept
    if where == 'middle':
        assert 3 <= len(coll.processed_keys) <= 3 + TilePipeline.DEPTH
        # nothing is received after the error has been seen
        assert s.made[0].calls['read_samples'] // 2 <= 4 + TilePipeline.DEPTH
    else:
        assert len(coll.processed_keys) == total - 1
    assert all(t.complete.is_set() for k, t in coll.sample_sets.items() if k in coll.processed_keys)
    assert _no_worker_left()


def test_an_error_in_a_clipped_tile_stops_the_scan_too(monkeypatch):
    def hook(scan, ss):
        if ss.raw_normal is not None:
            raise ValueError('injected processing error')
    air = sim.Air(noise=0.01)
    air.tone(474.3e6, 1.6)
    s = Scan(monkeypatch, hook=hook, auto_gain=True, sdr=dict(air=air, gain_affects=True)).run()
    assert s.coll.aborted and 'processing of the tile' in s.coll.abort_reason
    assert 0 < len(s.coll.processed_keys) < len(s.coll.sample_sets)


def test_stop_processes_every_tile_that_was_taken(monkeypatch):
    stopped = []

    def hook(scan, ss):
        time.sleep(0.03)
        if len(scan.processed) == 3 and not stopped:
            stopped.append(scan.made[0].calls['read_samples'])
            assert scan.sc.request_stop()
    s = Scan(monkeypatch, hook=hook, end=500).run()
    reads = s.made[0].calls['read_samples']
    done = len(s.coll.processed_keys)
    assert 0 < done < len(s.coll.sample_sets)
    assert done == reads // 2                        # every received tile is in the result
    assert reads <= stopped[0] + 2                   # at most the tile being received
    assert s.sc.stop_requested and s.sc.error is None and not s.coll.aborted
    assert _no_worker_left()


def test_a_hanging_read_still_ends_the_scan(monkeypatch):
    monkeypatch.setattr(sp, 'READ_TIMEOUT', 0.3)
    hang = sim.Fault('read_samples', 'hang', lambda n, f: n == 9, hang_s=1.5)
    s = Scan(monkeypatch, delay=0.02, sdr=dict(faults=[hang])).run(30)
    assert s.coll.aborted
    assert len(s.coll.processed_keys) == 4
    assert _no_worker_left()
    end = time.monotonic() + 10
    while sp.stuck_usb_calls() and time.monotonic() < end:
        time.sleep(0.05)


def test_insertion_is_locked():
    inside, overlap = [], []

    class Scanner(object):
        def on_sample_set_processed(self, ss):
            if inside:
                overlap.append(1)
            inside.append(1)
            time.sleep(0.02)
            inside.pop()
    coll = sp.SampleCollection(scanner=Scanner())

    class Tile(object):
        def __init__(self, f):
            self.center_frequency = f
    ths = [threading.Thread(target=coll.on_sample_set_processed, args=(Tile(i),)) for i in range(4)]
    for t in ths:
        t.start()
    for t in ths:
        t.join(5)
    assert not overlap and coll.processed_keys == {0, 1, 2, 3}


def test_a_dead_worker_does_not_hang_the_scan_thread():
    class Tile(object):
        complete = threading.Event()

        def process_samples(self, **kw):
            raise KeyboardInterrupt()               # not an Exception
    errors = []
    p = TilePipeline(lambda tile, exc: errors.append(exc))
    for _ in range(5):
        p.submit(Tile())
    p.close()
    assert len(errors) == 5


def test_timing_report_of_a_pipeline_scan(tmpdir):
    t = ScanTiming()
    # two tiles: processing of the first one ends after the second one is read
    t.tiles = {
        1.: dict(start=0.00, tuned=0.02, got_data=0.06, returned=0.06,
                 process_start=0.061, processed=0.10, inserted=0.101),
        2.: dict(start=0.06, tuned=0.08, got_data=0.12, returned=0.12,
                 process_start=0.121, processed=0.16, inserted=0.161),
    }
    rows = t._durations()
    assert [round(r['read'], 3) for r in rows] == [0.04, 0.04]
    assert [round(r['process'], 3) for r in rows] == [0.039, 0.039]
    assert all(v >= 0 for r in rows for k, v in r.items() if k in ('tune', 'read', 'process', 'insert', 'stop'))
    report = t.build_report()
    assert 'wall time first tile start -> last tile end: 0.2' in report
    assert 'processing runs beside the reading' in report
    assert '-0.' not in report


def test_timing_report_without_pipeline_is_as_before(monkeypatch):
    with monkeypatch.context() as m:
        s = Scan(m, pipeline=False).run()
    report = s.coll.timing.build_report()
    assert 'beside the reading' not in report and 'stop reading, return' in report
    with monkeypatch.context() as m:
        s2 = Scan(m, pipeline=True, delay=0.01).run()
    report = s2.coll.timing.build_report()
    assert 'tiles measured: %d' % len(s2.coll.sample_sets) in report
    assert 'beside the reading' in report
