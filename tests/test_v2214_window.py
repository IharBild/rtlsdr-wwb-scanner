"""V22.14, block 7: the window, the launcher and the program icon.

ui-01/02/03  --help prints the options; an unknown or repeated option ends with
             code 2 and does not open the window.
ui-06        the message about a missing PySide6 reaches a console without
             Russian letters.
ui-05        a window that does not load: a message and code 1.
(new)        deleting the selected scan that was loaded from a file closed the
             program (V22.13 too).
Icon         the antenna icon is in the package, the portable build and the
             self-test.
The QML behaviour (uiG2-02, uiV-01, w3b-004, ui-04, UI-02, uiG2-03, qml-01) is
checked in the real window by tools/qa_ui.py U49-U55.
"""
import io
import os
import struct
import subprocess
import sys

import pytest

import wwb_scanner
from wwb_scanner.ui import launch

PKG = os.path.dirname(os.path.abspath(wwb_scanner.__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICONS = os.path.join(PKG, 'ui', 'pyside', 'icons')


@pytest.fixture
def no_window(monkeypatch):
    """main.run must not be reached."""
    monkeypatch.setattr(launch, 'qt_problem', lambda: pytest.fail('the window was about to open'))


# ------------------------------------------------------------------ options

@pytest.mark.parametrize('opt', ['--help', '-h'])
def test_help_does_not_open_the_window(no_window, capsys, opt):
    assert launch.run(['wwb_scanner-ui', opt]) == 0
    out = capsys.readouterr().out
    assert '--selftest' in out and '--version' in out


@pytest.mark.parametrize('args', [['--hepl'], ['--version=1'], ['-x'],
                                  ['--selftest', 'a.txt', '--selftest', 'b.txt'],
                                  ['--selftest', '--selftest=b.txt']])
def test_unknown_or_repeated_option_is_refused(no_window, capsys, args):
    assert launch.run(['wwb_scanner-ui'] + args) == 2
    err = capsys.readouterr().err
    assert 'usage:' in err and ('unknown option' in err or 'twice' in err)


def test_options_of_qt_are_passed_on(monkeypatch):
    pytest.importorskip('wwb_scanner.ui.pyside.qt')
    from wwb_scanner.ui.pyside import main
    got = []
    monkeypatch.setattr(launch, 'qt_problem', lambda: None)
    monkeypatch.setattr(main, 'run', lambda argv, selftest=None: got.append((argv, selftest)) or 0)
    assert launch.run(['ui', '-platform', 'offscreen', '--selftest', 'r.txt']) == 0
    assert launch.run(['ui']) == 0
    assert got == [(['ui', '-platform', 'offscreen'], 'r.txt'), (['ui'], None)]


def test_missing_pyside_message_on_a_console_without_russian_letters(monkeypatch):
    raw = io.BytesIO()
    err = io.TextIOWrapper(raw, encoding='cp1252', errors='strict', newline='\n')
    monkeypatch.setattr(sys, 'stderr', err)
    monkeypatch.setattr(launch, 'qt_problem', lambda: 'No module named PySide6')
    assert launch.run(['ui']) == 1
    err.flush()
    text = raw.getvalue().decode('cp1252')
    assert 'pip install' in text and '?????' not in text


def test_no_console_at_all(monkeypatch):
    monkeypatch.setattr(sys, 'stderr', None)
    assert launch.run(['ui', '--nonsense']) == 2


# ------------------------------------------------------------------ the window

def _child(code, tmpdir, timeout=180):
    pytest.importorskip('wwb_scanner.ui.pyside.qt')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software',
               WWB_SCANNER_DATA=str(tmpdir.join('data')),
               PYTHONPATH=os.pathsep.join([os.path.dirname(PKG), os.environ.get('PYTHONPATH', '')]))
    return subprocess.run([sys.executable, '-c', code], cwd=str(tmpdir), env=env,
                          capture_output=True, text=True, timeout=timeout)


def test_a_window_that_does_not_load_ends_with_a_message(tmpdir):
    r = _child('import sys, pathlib\n'
               'from wwb_scanner.ui.pyside import main\n'
               'main.QML_PATH = pathlib.Path("no_such_folder").resolve()\n'
               'sys.exit(main.run(["ui"]))\n', tmpdir)
    assert r.returncode == 1, r.stderr[-2000:]
    assert 'The window did not load' in r.stderr and 'IndexError' not in r.stderr


_DELETE = r'''
import json, os, sys, time
from wwb_scanner.ui.pyside import qt, main as ui_main
from wwb_scanner.ui.pyside.qt import QtCore, QtQml, QApplication

app = QApplication(['ui'])
ui_main.apply_style()
app.setOrganizationName('wwb-test-v2214')
app.setApplicationName('wwb_scanner')
ui_main.setup_settings('wwb-test-v2214', 'wwb_scanner')
engine = QtQml.QQmlApplicationEngine()
engine.addImportPath(str(ui_main.QML_PATH))
engine.addImportPath(qt.compat_qml_dir(ui_main.QML_PATH))
ui_main.register_qml_types()
engine.load(str(ui_main.QML_PATH / 'main.qml'))
win = engine.rootObjects()[0]
win.show()

def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents(QtCore.QEventLoop.AllEvents, 50)
        time.sleep(0.005)

pump(1.0)
qt.load_charts()
graph = [o for o in win.findChildren(QtCore.QObject)
         if o.metaObject().indexOfMethod('removeSpectrum(QVariant)') >= 0][0]

def js(code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(graph), graph, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value

with open('scan.csv', 'w') as f:
    f.write(''.join('%.3f,%.1f\n' % (470 + 0.025 * i, -60 - i % 7) for i in range(200)))
load = 'loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('scan.csv')).toString())
for n in range(3):
    js(load)
    pump(0.7)
count = 'spectrumGraphs.filter(function(g){ return !!g }).length'
assert js(count) == 3
for left in (2, 1, 0):
    js('removeSpectrum(activeSpectrum)')        # the selected scan
    pump(0.7)
    assert js(count) == left
print('deleted all', flush=True)
'''


def test_deleting_the_selected_imported_scan_keeps_the_program_running(tmpdir):
    r = _child(_DELETE, tmpdir)
    assert r.returncode == 0 and 'deleted all' in r.stdout, (r.returncode, r.stderr[-3000:])


# ------------------------------------------------------------------ the icon

def _ico_sizes(path):
    with open(path, 'rb') as f:
        data = f.read()
    reserved, kind, count = struct.unpack('<HHH', data[:6])
    assert (reserved, kind) == (0, 1)
    sizes = []
    for i in range(count):
        w, h, _, _, _, _, length, offset = struct.unpack('<BBBBHHII', data[6 + 16 * i:22 + 16 * i])
        assert w == h and offset + length <= len(data)
        sizes.append(w or 256)
    return sorted(sizes)


def test_icon_is_in_the_package():
    sizes = _ico_sizes(os.path.join(ICONS, 'antenna.ico'))
    assert 16 in sizes and 32 in sizes and 256 in sizes
    svg = open(os.path.join(ICONS, 'antenna.svg'), encoding='utf-8').read()
    assert '<svg' in svg and '<image' not in svg and '<script' not in svg and 'href="http' not in svg


def test_icon_is_packaged_and_used_by_the_portable_build():
    if not os.path.isfile(os.path.join(ROOT, 'setup.cfg')):
        pytest.skip('not a source tree')
    def read(*p):
        with open(os.path.join(ROOT, *p), encoding='utf-8') as f:
            return f.read()
    assert 'ui/pyside/icons/*' in read('setup.cfg')
    assert 'wwb_scanner/ui/pyside/icons' in read('MANIFEST.in')
    spec = read('tools', 'portable', 'wwb_scanner.spec')
    assert 'icon=None' not in spec and "'icons', 'antenna.ico'" in spec


def test_selftest_checks_the_icon(tmpdir):
    out = str(tmpdir.join('selftest.txt'))
    r = _child('import sys\nfrom wwb_scanner.ui import launch\n'
               'sys.exit(launch.run(["ui", "--selftest", %r]))\n' % out, tmpdir)
    text = open(out, encoding='utf-8').read()
    assert 'OK   icon: antenna.ico' in text, text + r.stderr[-2000:]
