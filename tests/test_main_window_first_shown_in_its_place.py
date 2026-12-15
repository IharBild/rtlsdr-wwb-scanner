"""15.12.2026: the owner's video showed a white 800x600 window in the top left corner for about a second
at the start, and only then the window grew to the whole screen. main.qml had ``visible: true`` and
restored the saved place later, in Component.onCompleted. The window must be shown for the first time
when its saved state and place are already set."""
import os
import subprocess
import sys

import pytest

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_CHILD = r'''
from wwb_scanner.ui.pyside import qt, main as ui_main
from wwb_scanner.ui.pyside.qt import QtCore, QtQml, QApplication
app = QApplication(['ui'])
ui_main.apply_style()
app.setOrganizationName('wwb-test-first-shown'); app.setApplicationName('wwb_scanner')
ui_main.setup_settings('wwb-test-first-shown', 'wwb_scanner')
S = QtCore.QSettings(); S.beginGroup('Window placement')
for k, v in dict(saved=True, normalX=%d, normalY=%d, normalWidth=%d, normalHeight=%d, maximized=%s).items():
    S.setValue(k, v)
S.endGroup(); S.sync()
engine = QtQml.QQmlEngine()
engine.addImportPath(str(ui_main.QML_PATH)); engine.addImportPath(qt.compat_qml_dir(ui_main.QML_PATH))
ui_main.register_qml_types()
comp = QtQml.QQmlComponent(engine, QtCore.QUrl.fromLocalFile(str(ui_main.QML_PATH / 'main.qml')))
obj = comp.beginCreate(engine.rootContext())
first = []
modes = []
def mode_seen():
    modes.append(str(obj.property('visibility')))
def seen():
    if not first and obj.property('visible'):
        first.append((str(obj.property('visibility')), obj.property('x'), obj.property('y'),
                      obj.property('width'), obj.property('height')))
obj.visibleChanged.connect(seen)
obj.visibilityChanged.connect(seen)
obj.visibilityChanged.connect(mode_seen)
comp.completeCreate()
seen()
loop = QtCore.QEventLoop(); QtCore.QTimer.singleShot(500, loop.quit); loop.exec()
print('first shown', first)
assert first, 'never shown'
mode, x, y, w, h = first[0]
print('modes', modes)
if %s:
    assert 'Windowed' not in modes, modes      # never shown as an ordinary window first
    assert 'Maximized' in str(obj.property('visibility')), modes
else:
    assert (x, y, w, h) == (%d, %d, %d, %d), first
print('child ok')
'''


def _run(tmp_path, maximized, geo):
    pytest.importorskip('wwb_scanner.ui.pyside.qt')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software',
               WWB_SCANNER_DATA=str(tmp_path / 'data'),
               PYTHONPATH=os.pathsep.join([PKG, os.environ.get('PYTHONPATH', '')]))
    code = _CHILD % (geo + (maximized, maximized) + geo)
    r = subprocess.run([sys.executable, '-c', code], cwd=str(tmp_path), env=env,
                       capture_output=True, text=True, timeout=240)
    assert r.returncode == 0 and 'child ok' in r.stdout, (r.returncode, r.stdout[-1500:], r.stderr[-2500:])


def test_main_window_first_shown_in_its_place_a_maximized_window_is_shown_maximized(tmp_path):
    _run(tmp_path, True, (1, 31, 800, 552))


def test_main_window_first_shown_in_its_place_an_ordinary_window_is_shown_where_it_was(tmp_path):
    _run(tmp_path, False, (20, 30, 600, 450))
