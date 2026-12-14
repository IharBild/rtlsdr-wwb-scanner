"""14.12.2026: the owner's window always opened small, though the settings file said maximized=true.
The window restores its place in Component.onCompleted, and main.run() then called win.show(), which
put a maximized window back to the ordinary state. show_window() must leave a restored state alone."""
import os
import subprocess
import sys

import pytest

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_CHILD = r'''
import os, sys
from wwb_scanner.ui.pyside import qt, main as ui_main
from wwb_scanner.ui.pyside.qt import QtCore, QtQml, QApplication
app = QApplication(['ui'])
ui_main.apply_style()
app.setOrganizationName('wwb-test-maximized'); app.setApplicationName('wwb_scanner')
ui_main.setup_settings('wwb-test-maximized', 'wwb_scanner')
S = QtCore.QSettings(); S.beginGroup('Window placement')
for k, v in dict(saved=True, normalX=1, normalY=31, normalWidth=800, normalHeight=552, maximized=%s).items():
    S.setValue(k, v)
S.endGroup(); S.sync()
engine = QtQml.QQmlApplicationEngine()
engine.addImportPath(str(ui_main.QML_PATH)); engine.addImportPath(qt.compat_qml_dir(ui_main.QML_PATH))
ui_main.register_qml_types()
engine.load(str(ui_main.QML_PATH / 'main.qml'))
win = engine.rootObjects()[0]
ui_main.show_window(win)
loop = QtCore.QEventLoop(); QtCore.QTimer.singleShot(700, loop.quit); loop.exec()
vis = str(win.property('visibility'))
print('visibility', vis, win.property('width'), win.property('height'))
assert ('Maximized' in vis) == %s, vis
print('child ok')
'''


def _run(maximized, tmp_path):
    pytest.importorskip('wwb_scanner.ui.pyside.qt')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software',
               WWB_SCANNER_DATA=str(tmp_path / 'data'),
               PYTHONPATH=os.pathsep.join([PKG, os.environ.get('PYTHONPATH', '')]))
    r = subprocess.run([sys.executable, '-c', _CHILD % (maximized, maximized)], cwd=str(tmp_path), env=env,
                       capture_output=True, text=True, timeout=240)
    assert r.returncode == 0 and 'child ok' in r.stdout, (r.returncode, r.stdout[-1500:], r.stderr[-2500:])


def test_main_window_keeps_maximized_state_a_maximized_window_stays_maximized(tmp_path):
    _run(True, tmp_path)


def test_main_window_keeps_maximized_state_an_ordinary_window_stays_ordinary(tmp_path):
    _run(False, tmp_path)
