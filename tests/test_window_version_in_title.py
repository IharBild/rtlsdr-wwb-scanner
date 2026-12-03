"""V23.1: the version of the program is shown at the top of the window (its title).

Before, the title was only the application name ("wwb_scanner"), so a screenshot
or a photo of the screen did not say which version made it.
"""
import os
import subprocess
import sys

import pytest

import wwb_scanner

PKG = os.path.dirname(os.path.abspath(wwb_scanner.__file__))


def _ui_main():
    pytest.importorskip('wwb_scanner.ui.pyside.qt')
    from wwb_scanner.ui.pyside import main as ui_main
    return ui_main


@pytest.mark.parametrize('version, label', [
    ('23.0.0', 'V23.0'),
    ('22.14.0', 'V22.14'),
    ('23.1.0', 'V23.1'),
    ('23.1.2', 'V23.1.2'),
    ('23.0.0.dev1', 'V23.0.0.dev1'),     # not a plain release: nothing is cut
    ('unknown', ''),                     # an uninstalled copy: no made-up number
    ('', ''),
    (None, ''),
])
def test_version_label(version, label):
    assert _ui_main().version_label(version) == label


def test_window_title_has_the_version(tmpdir):
    pytest.importorskip('wwb_scanner.ui.pyside.qt')
    code = r'''
import time
from wwb_scanner.ui.pyside import qt, main as ui_main
from wwb_scanner.ui.pyside.qt import QtCore, QtQml, QApplication

app = QApplication(['ui'])
ui_main.apply_style()
app.setOrganizationName('wwb-test-v231')
app.setApplicationName('wwb_scanner')
ui_main.set_app_version(app, '23.0.0')
ui_main.setup_settings('wwb-test-v231', 'wwb_scanner')
engine = QtQml.QQmlApplicationEngine()
engine.addImportPath(str(ui_main.QML_PATH))
engine.addImportPath(qt.compat_qml_dir(ui_main.QML_PATH))
ui_main.register_qml_types()
engine.load(str(ui_main.QML_PATH / 'main.qml'))
win = engine.rootObjects()[0]
win.show()
end = time.time() + 0.5
while time.time() < end:
    app.processEvents(QtCore.QEventLoop.AllEvents, 50)
assert win.title() == 'wwb_scanner V23.0', win.title()

# an uninstalled copy: the name alone
ui_main.set_app_version(app, 'unknown')
end = time.time() + 0.3
while time.time() < end:
    app.processEvents(QtCore.QEventLoop.AllEvents, 50)
assert win.title() == 'wwb_scanner', win.title()
print('child ok')
'''
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software',
               WWB_SCANNER_DATA=str(tmpdir.join('data')),
               PYTHONPATH=os.pathsep.join([os.path.dirname(PKG), os.environ.get('PYTHONPATH', '')]))
    r = subprocess.run([sys.executable, '-c', code], cwd=str(tmpdir), env=env,
                       capture_output=True, text=True, timeout=240)
    assert r.returncode == 0 and 'child ok' in r.stdout, (r.returncode, r.stdout[-2000:], r.stderr[-3000:])


def test_no_version_is_never_an_empty_application_version():
    """An empty application version makes Qt on Windows and macOS fall back to
    the version of the executable (python.exe: "3.13.x"), which the window
    title then showed as if it were the program's version (CI, 02.12)."""
    pytest.importorskip('wwb_scanner.ui.pyside.qt')
    from wwb_scanner.ui.pyside.qt import QApplication
    ui_main = _ui_main()
    app = QApplication.instance() or QApplication(['ui'])
    ui_main.set_app_version(app, 'unknown')
    assert app.applicationVersion() != ''
    assert app.applicationVersion().strip() == ''
