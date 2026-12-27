"""Fixes after the expert review of 17.12.2026 (core and builds): a thread that fails still ends the scan in the
window, the thinning of the plot is quick, the probe of the render thread is off in a normal run, a crash leaves a
trace, the Qt texts of the portable build are kept, the retry of the Mac jobs does not hide a real failure."""
import os
import re
import sys
import time

import numpy as np
import pytest

from wwb_scanner.ui.pyside import graph as g

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as fh:
        return fh.read()


# --- GFX-6: decimate_max without a sort of all points ---------------------------------------------------------

def _old_decimate_max(d_arr, k):
    """The code up to V23.3 (a lexsort of every point): the reference of the result."""
    n = d_arr.size
    if k <= 1 or n < 2:
        return d_arr
    grp = np.floor(np.arange(n, dtype=np.float64) / float(k)).astype(np.int64)
    starts = np.flatnonzero(np.r_[True, grp[1:] != grp[:-1]])
    if starts.size == n:
        return d_arr
    order = np.lexsort((-d_arr['y'], grp))
    return d_arr[order[starts]]


def _points(n, seed, nan=0.0, ties=False):
    rng = np.random.RandomState(seed)
    a = np.zeros(n, dtype=[('x', 'f8'), ('y', 'f8')])
    a['x'] = np.arange(n) * 0.025 + 470.
    a['y'] = rng.normal(-95., 3., n)
    if ties:
        a['y'] = np.round(a['y'])          # many equal values: the first of them must win
    if nan:
        a['y'][rng.rand(n) < nan] = np.nan
    return a


@pytest.mark.parametrize('n,k', [(70640, 44), (20000, 6), (1000, 7), (9, 4), (5001, 2), (13, 13), (14, 13)])
@pytest.mark.parametrize('nan,ties', [(0., False), (0., True), (0.2, False), (0.9, True)])
def test_decimate_max_gives_the_points_of_the_old_code(n, k, nan, ties):
    a = _points(n, 7, nan, ties)
    new, old = g.decimate_max(a, k), _old_decimate_max(a, k)
    assert new.shape == old.shape
    assert np.array_equal(new['x'], old['x'])
    assert np.array_equal(new['y'], old['y'], equal_nan=True)


def test_decimate_max_a_group_of_only_nan_keeps_its_first_point():
    a = _points(12, 1)
    a['y'][4:8] = np.nan
    d = g.decimate_max(a, 4)
    assert d['x'][1] == a['x'][4] and np.isnan(d['y'][1])


def test_decimate_max_does_not_sort_all_points(monkeypatch):
    """The sort was 12-13 ms for a full scan on every update; one pass of maximum takes about 0.5 ms."""
    def boom(*args, **kwargs):
        raise AssertionError('the points were sorted')
    monkeypatch.setattr(np, 'lexsort', boom)
    monkeypatch.setattr(np, 'argsort', boom)
    g.decimate_max(_points(70640, 3), 44)


def test_decimate_max_is_quick():
    a = _points(70640, 3)
    g.decimate_max(a, 44)
    t0 = time.perf_counter()
    for _ in range(20):
        g.decimate_max(a, 44)
    per_call = (time.perf_counter() - t0) / 20
    assert per_call < 0.006, 'one call took %.1f ms' % (per_call * 1e3)   # was 12-13 ms; 0.5 ms measured


# --- ARCH-4: a failing thread still ends the scan in the window ---------------------------------------------

def test_a_thread_whose_target_fails_still_says_complete():
    from wwb_scanner.ui.pyside.qt import QtCore, QApplication
    from wwb_scanner.ui.pyside.utils import QObjectThread
    app = QApplication.instance() or QApplication(['t'])
    seen = []

    def target():
        raise RuntimeError('the scan broke')

    th = QObjectThread(target=target)
    loop = QtCore.QEventLoop()
    th.error.connect(lambda exc: seen.append('error'))
    th.complete.connect(lambda: (seen.append('complete'), loop.quit()))
    QtCore.QTimer.singleShot(4000, loop.quit)
    th.start()
    loop.exec()
    th.stop()
    assert seen == ['error', 'complete'], seen


def test_a_thread_that_works_says_complete_once():
    from wwb_scanner.ui.pyside.qt import QtCore, QApplication
    from wwb_scanner.ui.pyside.utils import QObjectThread
    app = QApplication.instance() or QApplication(['t'])
    seen = []
    th = QObjectThread(target=lambda: 5)
    loop = QtCore.QEventLoop()
    th.result.connect(lambda v: seen.append(('result', v)))
    th.complete.connect(lambda: (seen.append('complete'), loop.quit()))
    QtCore.QTimer.singleShot(4000, loop.quit)
    th.start()
    loop.exec()
    th.stop()
    assert seen == [('result', 5), 'complete']


# --- ARCH-1: no Python in the render thread of a normal run -----------------------------------------------

def test_the_render_probe_is_only_for_a_run_that_asks_for_it():
    from wwb_scanner.ui.pyside import stall_watch
    assert stall_watch.render_probe_wanted({}) is False
    assert stall_watch.render_probe_wanted({'WWB_RENDER_PROBE': '0'}) is False
    assert stall_watch.render_probe_wanted({'WWB_RENDER_PROBE': ''}) is False
    for yes in ('1', 'true', 'YES', 'on'):
        assert stall_watch.render_probe_wanted({'WWB_RENDER_PROBE': yes}) is True


def test_main_run_builds_the_probe_only_when_wanted():
    import inspect
    from wwb_scanner.ui.pyside import main as ui_main
    src = inspect.getsource(ui_main.run)
    assert 'RenderProbe(win) if' in src and 'render_probe_wanted()' in src
    assert 'log_graphics_api(win)' in src


def test_the_graphics_api_is_logged_from_the_gui_thread(tmp_path, caplog):
    """The scene graph starts in the render thread; the line must be written in the GUI thread (a queued
    call), as Python code in the render thread can wait for the GIL while the GUI thread waits for the frame."""
    import threading
    from wwb_scanner.ui.pyside.qt import QtCore, QtQuick, QApplication
    from wwb_scanner.ui.pyside import stall_watch
    app = QApplication.instance() or QApplication(['t'])
    qml = tmp_path / 'p.qml'
    qml.write_text('import QtQuick 2.0\nRectangle { width: 10; height: 10 }\n')
    view = QtQuick.QQuickView()
    view.setSource(QtCore.QUrl.fromLocalFile(str(qml)))
    where = []
    real = stall_watch.logger.info

    def spy(msg, *args):
        where.append((threading.current_thread() is threading.main_thread(), msg % args))
        return real(msg, *args)
    stall_watch.logger.info = spy
    try:
        keep = stall_watch.log_graphics_api(view)
        worker = threading.Thread(target=view.sceneGraphInitialized.emit)   # as the render thread would
        worker.start()
        worker.join()
        loop = QtCore.QEventLoop()
        QtCore.QTimer.singleShot(300, loop.quit)
        loop.exec()
    finally:
        stall_watch.logger.info = real
    view.close()
    assert keep is not None
    assert where, 'nothing was logged'
    assert all(main for main, _ in where), where
    assert 'graphics API' in where[0][1]


# --- QA-8: the retry starts only the jobs that got no runner ------------------------------------------------

FAKE_GH = r'''#!/bin/bash
# a stand-in for the gh command: answers from a file, records what was asked
echo "$*" >> "$FAKE_LOG"
filter=""
prev=""
for a in "$@"; do
  if [ "$prev" = "--jq" ]; then filter="$a"; fi
  prev="$a"
done
case "$*" in
  # like GitHub: while a job started here runs, the run takes no second one (403)
  *"-X POST"*) if [ -f "$FAKE_LOG.busy" ]; then echo "already running (HTTP 403)" >&2; exit 1; fi; touch "$FAKE_LOG.busy";;
  *"actions/runs/77 "*) if [ -f "$FAKE_LOG.asked" ]; then rm -f "$FAKE_LOG.busy" "$FAKE_LOG.asked"; echo completed;
      else touch "$FAKE_LOG.asked"; echo in_progress; fi;;
  *"/jobs?per_page=100"*) jq -r "$filter" "$FAKE_JOBS";;
  *"commits/v4-fixes"*) if [ -f "$FAKE_HEAD_LATER" ]; then cat "$FAKE_HEAD_LATER"; else echo "$FAKE_HEAD"; fi;;
esac
exit 0
'''


def _retry_script():
    yaml = pytest.importorskip('yaml')
    with open(os.path.join(ROOT, '.github', 'workflows', 'retry-macos.yml'), encoding='utf-8') as fh:
        wf = yaml.safe_load(fh)
    steps = wf['jobs']['retry']['steps']
    assert len(steps) == 1
    return steps[0]['run']


def _run_retry(tmpdir, jobs, event='push', head='abc', sha='abc', pushed_in_the_pause=None):
    import json
    import shutil
    import subprocess
    if not (shutil.which('bash') and shutil.which('jq')) or sys.platform.startswith('win'):
        pytest.skip('needs bash and jq')
    bindir = tmpdir.mkdir('bin')
    gh = bindir.join('gh')
    gh.write(FAKE_GH)
    os.chmod(str(gh), 0o755)
    later = tmpdir.join('head.later')
    if pushed_in_the_pause:     # the branch moves while the script waits
        sleep = bindir.join('sleep')
        sleep.write('#!/bin/bash\necho %s > "$FAKE_HEAD_LATER"\n' % pushed_in_the_pause)
        os.chmod(str(sleep), 0o755)
    jobs_file = tmpdir.join('jobs.json')
    jobs_file.write(json.dumps({'jobs': jobs}))
    log = tmpdir.join('gh.log')
    script = tmpdir.join('retry.sh')
    script.write(_retry_script())
    env = dict(os.environ, PATH=str(bindir) + os.pathsep + os.environ['PATH'], FAKE_LOG=str(log),
               FAKE_JOBS=str(jobs_file), FAKE_HEAD=head, GH_REPO='o/r', RUN_ID='77', RUN_SHA=sha,
               RUN_EVENT=event, RETRY_WAIT='0', RETRY_POLL='0', FAKE_HEAD_LATER=str(later))
    done = subprocess.run(['bash', str(script)], env=env, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stdout + done.stderr
    calls = log.read().splitlines() if log.check() else []
    assert 'could not be started' not in done.stdout, done.stdout
    return [c for c in calls if '-X POST' in c or ' run rerun' in c or c.startswith('run ')]


def _job(job_id, conclusion, runner):
    return {'id': job_id, 'name': 'j%d' % job_id, 'conclusion': conclusion, 'runner_name': runner}


def test_retry_starts_only_the_job_that_got_no_runner(tmpdir):
    calls = _run_retry(tmpdir, [
        _job(1, 'failure', 'GitHub Actions 10'),     # a real failure: must not be repeated
        _job(2, 'cancelled', ''),                    # no Mac: repeated
        _job(3, 'success', 'GitHub Actions 11'),
        _job(4, 'cancelled', 'GitHub Actions 12'),   # cancelled by someone while it ran: not repeated
        _job(5, 'cancelled', None)])                 # the runner name is null: repeated
    assert len(calls) == 2, calls
    assert all('-X POST' in c and 'actions/jobs/' in c and c.endswith('/rerun --silent') for c in calls), calls
    assert {c.split('actions/jobs/')[1].split('/')[0] for c in calls} == {'2', '5'}, calls


def test_retry_never_runs_the_whole_run_again():
    text = open(os.path.join(ROOT, '.github', 'workflows', 'retry-macos.yml'), encoding='utf-8').read()
    code = '\n'.join(l for l in text.splitlines() if not l.lstrip().startswith('#'))
    assert '--failed' not in code, 'a rerun of the failed jobs would repeat the real failures too'
    assert 'run rerun' not in code


def test_retry_does_nothing_when_every_runner_was_there(tmpdir):
    assert _run_retry(tmpdir, [_job(1, 'failure', 'GitHub Actions 10'), _job(2, 'success', 'x')]) == []


def test_retry_does_nothing_for_an_old_commit(tmpdir):
    assert _run_retry(tmpdir, [_job(2, 'cancelled', '')], event='push', head='newer', sha='old') == []


def test_retry_does_nothing_when_a_newer_commit_came_during_the_pause(tmpdir):
    """24.12.2026: the old macOS job was started again 80 s after a push and, being in the same
    concurrency group, cancelled the portable builds of the newer commit."""
    assert _run_retry(tmpdir, [_job(2, 'cancelled', '')], pushed_in_the_pause='newer') == []


def test_retry_of_a_release_does_not_look_at_the_branch(tmpdir):
    calls = _run_retry(tmpdir, [_job(2, 'cancelled', '')], event='release', head='newer', sha='old')
    assert len(calls) == 1 and 'actions/jobs/2/rerun' in calls[0]


# --- ARCH-8: the portable build keeps the texts of Qt that the program loads ----------------------------------

def _spec_used():
    """The ``used`` function of the PyInstaller spec, taken out of the file without running PyInstaller."""
    import ast
    src = _read('tools', 'portable', 'wwb_scanner.spec')
    tree = ast.parse(src)
    keep = [n for n in tree.body
            if (isinstance(n, ast.Assign) and any(getattr(t, 'id', '') in (
                'UNUSED_QML', 'UNUSED_LIB', 'UNUSED_QML_RE', 'UNUSED_FILES', 'KEEP_QT_TEXTS') for t in n.targets))
            or (isinstance(n, ast.FunctionDef) and n.name == 'used')]
    ns = {'re': re}
    exec(compile(ast.Module(body=keep, type_ignores=[]), 'wwb_scanner.spec', 'exec'), ns)
    return ns['used']


@pytest.mark.parametrize('sep', ['/', '\\'])
def test_the_portable_build_keeps_qt_texts_of_the_languages_the_program_loads(sep):
    from wwb_scanner.ui.pyside import i18n
    used = _spec_used()
    assert i18n._QT_LOCALE, 'the program loads no Qt texts at all'
    for code in i18n._QT_LOCALE.values():
        entry = (sep.join(['PySide6', 'Qt', 'translations', 'qtbase_%s.qm' % code]), '/x', 'DATA')
        assert used(entry), 'qtbase_%s.qm is dropped from the build: the file dialogs stay English' % code


def test_the_portable_build_still_leaves_out_the_other_qt_texts():
    used = _spec_used()
    for name in ('qtbase_de.qm', 'qtbase_ja.qm', 'qtdeclarative_ru.qm', 'qt_ru.qm', 'qtmultimedia_pl.qm',
                 'qtbase_fr.qm', 'qtbase_zh_CN.qm'):
        assert not used(('PySide6/Qt/translations/' + name, '/x', 'DATA')), name
    assert used(('PySide6/Qt/plugins/platforms/qwindows.dll', '/x', 'BINARY'))


# --- UX-11: "Opened <file>" in the language of the window -------------------------------------------------------

@pytest.mark.parametrize('code,start', [('rus', 'Открыт'), ('pol', 'Otwarto'), ('ukr', 'Файл'), ('bel', 'Файл')])
def test_opened_file_message_is_translated(code, start):
    from wwb_scanner.ui.pyside import i18n
    out = i18n.translate_message('Opened scan 1.csv', code)
    assert out.startswith(start) and out.endswith('scan 1.csv'), out
    assert out != 'Opened scan 1.csv'


def test_opened_file_with_warnings_is_translated_part_by_part():
    from wwb_scanner.ui.pyside import i18n
    out = i18n.translate_message('Opened a.csv', 'rus')
    mixed = i18n.translate_message('2 points were dropped | Opened a.csv', 'rus')
    assert mixed.endswith(out), mixed
    assert mixed.startswith('2 points were dropped | ')       # a part without a template stays as it is


def test_opened_session_message_is_not_taken_for_an_opened_file():
    from wwb_scanner.ui.pyside import i18n
    out = i18n.translate_message('Opened session s.wwbsession: 3 scan(s)', 'rus')
    assert out.startswith('Сессия открыта'), out


def test_english_messages_stay_as_they_are():
    from wwb_scanner.ui.pyside import i18n
    assert i18n.translate_message('Opened a.csv', 'eng') == 'Opened a.csv'
