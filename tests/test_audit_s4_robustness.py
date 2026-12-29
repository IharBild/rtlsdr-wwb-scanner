"""Deep test of 27.12.2026, small findings C-5, C-6, C-8, CODE-1."""
import threading
import time
import types

import pytest

import sim
from wwb_scanner import service
from wwb_scanner.scanner import cell_ppm, gain_cal, gain_profile, main, pipeline
from wwb_scanner.utils import atomic


def test_the_duration_is_not_read_from_the_system_clock(monkeypatch):
    """C-5: the clock put back by an hour gave "done in -3599 s"."""
    clock = iter([10000., 6400.])
    fake = types.SimpleNamespace(time=lambda: next(clock, 6400.), monotonic=time.monotonic, sleep=time.sleep)
    monkeypatch.setattr(service, 'time', fake)
    seen = []
    monkeypatch.setattr(service, '_run_one', lambda scanner: None)
    monkeypatch.setattr(service, '_collect',
                        lambda scanner, kind, seconds: seen.append(seconds) or types.SimpleNamespace())
    service.run(object())
    assert 0 <= seen[0] < 5


@pytest.mark.parametrize('module', [main, service])
def test_no_duration_is_a_difference_of_the_system_clock(module):
    with open(module.__file__, encoding='utf-8') as fh:
        assert 'time.time() -' not in fh.read()


def _disk_full(*args, **kwargs):
    raise OSError(28, 'No space left on device')


def test_a_failed_write_leaves_no_temporary_file(tmp_path):
    dst = tmp_path / 'table.json'
    dst.write_text('old')
    with pytest.raises(OSError):
        with atomic.no_leftover(str(dst) + '.tmp'), open(str(dst) + '.tmp', 'w') as fh:
            fh.write('half')
            _disk_full()
    assert [p.name for p in tmp_path.iterdir()] == ['table.json'] and dst.read_text() == 'old'


@pytest.mark.parametrize('save', [
    lambda path: gain_profile.save_profile({'version': 1}, path),
    lambda path: gain_cal.save_table({'version': 1}, 2.4e6),
    lambda path: cell_ppm.save(1.0, []),
], ids=['gain_profile', 'gain_steps', 'ppm'])
def test_a_full_disk_leaves_no_temporary_file(tmp_path, monkeypatch, save):
    """C-6."""
    import json
    monkeypatch.setenv('WWB_SCANNER_DATA', str(tmp_path))
    monkeypatch.setattr(json, 'dump', _disk_full)
    with pytest.raises(OSError):
        save(str(tmp_path / 'p.json'))
    assert list(tmp_path.rglob('*.tmp')) == []


def test_a_stop_before_the_run_of_a_pass_is_kept(monkeypatch, tmp_db_store):
    """C-8: Stop between two passes of Max hold was lost for the whole next pass."""
    from wwb_scanner.scanner import sdrwrapper
    made = []
    def factory(serial_number=None, device_index=None):
        made.append(sim.FakeRtlSdr(serial_number=serial_number))
        return made[-1]
    monkeypatch.setattr(sdrwrapper, 'RtlSdr', factory)
    sc = main.Scanner(config=sim.make_config(470, 476), history=None)
    assert sc.request_stop(before_run=True) is True
    sc.run_scan()
    assert sc.stop_requested and sc.stopped_early and sc.spectrum.sample_data.size == 0
    assert all(d.calls['read_samples'] == 0 for d in made)


def test_the_window_asks_a_pass_that_has_not_begun_to_stop():
    from wwb_scanner.ui.pyside.scanner import ScannerInterface
    asked = []
    fake = types.SimpleNamespace(
        _stop_passes=False,
        scanner=types.SimpleNamespace(request_stop=lambda **kw: asked.append(kw)))
    ScannerInterface._stop(fake)
    assert asked == [dict(before_run=True)] and fake._stop_passes


def test_waiting_for_the_tiles_ends_when_their_thread_is_gone():
    """CODE-1: drain() waited for ever."""
    p = pipeline.TilePipeline.__new__(pipeline.TilePipeline)
    import queue
    p._queue = queue.Queue()
    p._queue.put('tile')
    p._thread = threading.Thread(target=lambda: None)
    p._thread.start()
    p._thread.join()
    got = []
    def drain():
        try:
            p.drain()
        except RuntimeError as exc:
            got.append(exc)
    t = threading.Thread(target=drain, daemon=True)
    t.start()
    t.join(5)
    assert not t.is_alive() and got


def _session_with(tmp_path, key, value):
    import json
    import zipfile
    import numpy as np
    from wwb_scanner import session
    from wwb_scanner.scan_objects import Spectrum
    sp = Spectrum(name='a')
    f = np.arange(470, 480, .025)
    sp.add_sample_set(frequency=f, dbFS=np.full(f.size, -100.))
    good = str(tmp_path / 'good.wwbsession')
    session.save(good, [sp.save_to_dbstore()])
    bad = str(tmp_path / 'bad.wwbsession')
    with zipfile.ZipFile(good) as z, zipfile.ZipFile(bad, 'w') as out:
        card = json.loads(z.read('session.json'))
        card['scans'][0][key] = value
        for name in z.namelist():
            out.writestr(name, json.dumps(card) if name == 'session.json' else z.read(name))
    return bad


@pytest.mark.parametrize('key,value', [
    ('scan_config', {'sampling': [None]}),
    ('color', {'r': 'x', 'g': 1, 'b': 0, 'a': 1}),
    ('color', 'red'),
    ('color', {'r': 7, 'g': 1, 'b': 0, 'a': 1}),
], ids=['config', 'letter', 'text', 'out_of_range'])
def test_a_wrong_value_in_the_session_card_is_a_value_error(tmp_path, tmp_db_store, key, value):
    """F-8: TypeError went past the window, a wrong colour broke the export later."""
    from wwb_scanner import session
    from wwb_scanner.utils import dbstore
    path = _session_with(tmp_path, key, value)
    before = len(dbstore.db_store.get_all_scans())
    with pytest.raises(ValueError):
        session.load(path)
    assert len(dbstore.db_store.get_all_scans()) == before


@pytest.mark.parametrize('ext', ['sdb', 'sdb2', 'sdb3'])
def test_a_control_character_in_a_name_does_not_break_the_file(tmp_path, ext):
    """F-9."""
    import json
    from xml.dom import minidom
    import numpy as np
    from wwb_scanner.scan_objects import Spectrum
    sp = Spectrum(name='a\x01b\tc', step_size=0.025)
    f = np.arange(470, 480, .025)
    sp.add_sample_set(frequency=f, dbFS=np.full(f.size, -100.))
    path = tmp_path / ('s\x02x.%s' % ext)
    try:
        path.write_bytes(b'')
        path.unlink()
    except (OSError, ValueError):
        pytest.skip('this system has no such file names')
    sp.export_to_file(filename=str(path))
    data = path.read_bytes()
    if ext == 'sdb3':
        head = data.split(b'\n@Binary:')[0].split(b'//@ShureScan\n')[1]
        assert json.loads(head.decode('utf-8'))['Title'] == 's\x02x.sdb3'
    else:
        minidom.parseString(data)
