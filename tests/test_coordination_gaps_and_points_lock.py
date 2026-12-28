"""Deep test of 27.12.2026: two gaps of the tests. Holes of one point and of 2 MHz in the grid split a free range
(coordination._runs), and the points of a scan are not read while they are changed (data_update_lock)."""
import sys
import threading
import types

import numpy as np
import pytest

from wwb_scanner import coordination
from wwb_scanner.scan_objects import Spectrum

STEP = 0.025


@pytest.mark.parametrize('lo, hi', [(504.99, 505.01), (504, 506)], ids=['one point', '2 MHz'])
def test_a_hole_in_the_grid_splits_the_free_range(lo, hi):
    f = np.round(np.arange(500, 510 + STEP / 2, STEP), 4)
    f = f[(f < lo) | (f > hi)]
    a, b = f[f < 505].max() + STEP / 2, f[f > 505].min() - STEP / 2
    got = coordination.free_ranges(f, np.full(f.size, -100.), -90., .2)
    assert [(round(r['lo'], 4), round(r['hi'], 4)) for r in got['free']] == [
        (499.9875, round(a, 4)), (round(b, 4), 510.0125)]
    assert np.allclose(got['not_measured'], [(a, b)])


# --- one thread is stopped before every line of its code, the other one runs meanwhile ------------------------
def level(f):
    return -100. + 10. * np.sin(np.asarray(f) * 7.)


def tile(centre):
    f = np.round(centre + np.arange(-30, 30) * STEP, 3)
    return dict(frequency=f, dbFS=level(f), force_lower_freq=True)


def interleave(first, second, files, k):
    """``second`` runs while ``first`` stands before its k-th line in ``files``. False: there is no such line."""
    stopped, done, errors, count = threading.Event(), threading.Event(), [], [0]

    def local(frame, event, arg):
        if event == 'line':
            if count[0] == k:
                stopped.set()
                done.wait(.02)          # a thread that waits for the lock goes on later
            count[0] += 1
        return local

    def trace(frame, event, arg):
        return local if frame.f_code.co_filename.endswith(files) else None

    def one():
        sys.settrace(trace)
        try:
            first()
        except Exception as exc:
            errors.append('first: %r' % exc)
        finally:
            sys.settrace(None)
            stopped.set()

    def two():
        stopped.wait(20)
        try:
            second()
        except Exception as exc:
            errors.append('second: %r' % exc)
        done.set()

    threads = [threading.Thread(target=t, daemon=True) for t in (two, one)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(30)
        assert not t.is_alive(), 'hang'
    return count[0] > k, errors


def _graph(sp, tmp_path):
    """The copy the graph paints (graph.py, _update_data_from_spectrum)."""
    from wwb_scanner.ui.pyside.graph import SpectrumGraphData
    me = types.SimpleNamespace(spectrum=sp, _update_extents=lambda: None, _update_marks=lambda: None)
    SpectrumGraphData._update_data_from_spectrum(me)
    return me.xy_data.tolist()


def _cursor(sp, tmp_path):
    from wwb_scanner.ui.pyside.graph import SpectrumGraphData
    p = SpectrumGraphData.tile_peak_gain(types.SimpleNamespace(spectrum=sp), 501.5)
    return p.x(), p.y()


def _list(sp, tmp_path):
    from wwb_scanner.ui.pyside import aids
    return [a.tolist() for a in aids._points(sp)]


def _file(sp, tmp_path):
    path = tmp_path / 'x.csv'
    sp.export_to_file(filename=str(path), frequency_format='khz')
    return path.read_bytes()


def scan_of_tiles():
    sp = Spectrum(name='x')
    for i in range(4):
        sp.add_sample_set(**tile(500 + i * .8))
    return sp


CHANGES = dict(add=lambda sp: sp.add_sample_set(**tile(503.2)), crop=lambda sp: sp.crop(501, 502))
READERS = dict(graph=(_graph, ('graph.py',)), cursor=(_cursor, ('graph.py', 'samplearray.py')),
               list=(_list, ('aids.py',)), file=(_file, ('exporters.py',)))


@pytest.mark.parametrize('stopped', ['reader', 'writer'])
@pytest.mark.parametrize('change', sorted(CHANGES))
@pytest.mark.parametrize('reader', sorted(READERS))
def test_the_points_are_read_before_or_after_a_change_never_between(tmp_path, reader, change, stopped):
    pytest.importorskip('wwb_scanner.ui.pyside.qt')
    read, files = READERS[reader]
    sp = scan_of_tiles()
    before = read(sp, tmp_path)
    CHANGES[change](sp)
    allowed = [before, read(sp, tmp_path)]
    assert allowed[0] != allowed[1] or reader == 'cursor'
    wrong, k, more = [], 0, True
    while more:
        sp, out = scan_of_tiles(), []
        a, b = (lambda: out.append(read(sp, tmp_path))), (lambda: CHANGES[change](sp))
        if stopped == 'reader':
            more, errors = interleave(a, b, files, k)
        else:
            more, errors = interleave(b, a, ('samplearray.py', 'spectrum.py'), k)
        wrong += ['line %d: %s' % (k, e) for e in errors]
        if out and out[0] not in allowed:
            wrong.append('line %d: neither the points before nor after the change' % k)
        k += 1
    assert k > 4, 'never stopped inside the code'
    assert not wrong, '%d of %d: %s' % (len(wrong), k, wrong[:3])


def test_every_change_of_the_points_is_made_under_the_lock():
    """The lock itself: a change waits while somebody reads."""
    for change in (lambda sp: sp.add_sample_set(**tile(503.2)), lambda sp: sp.crop(500, 501),
                   lambda sp: sp.keep_ranges([(500, 501)]), lambda sp: sp.rebuild([tile(500.)])):
        sp = Spectrum(name='x')
        sp.add_sample_set(**tile(500.))
        sp.add_sample_set(**tile(500.8))
        before = sp.sample_data.data
        held = np.asarray(before['frequency']).copy()
        with sp.data_update_lock:
            t = threading.Thread(target=change, args=(sp,), daemon=True)
            t.start()
            t.join(.3)
            assert t.is_alive(), 'the change did not wait for the lock'
            assert np.array_equal(np.asarray(sp.sample_data['frequency']), held)
        t.join(20)
        assert not t.is_alive() and not np.array_equal(np.asarray(sp.sample_data['frequency']), held)
