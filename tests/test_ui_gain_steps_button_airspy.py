"""The button "Calibrate..." of the gain steps is off while an Airspy is the chosen receiver
(the gain step calibration does not exist for it), also after a scan ended."""
import os
import subprocess
import sys

import pytest

import wwb_scanner

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(wwb_scanner.__file__)))

WINDOW = r'''
import os, sys
sys.path.insert(0, os.path.join(ROOT, 'tools'))
os.environ['QT_QUICK_BACKEND'] = 'software'
try:
    import qa_ui
    from wwb_scanner.ui.pyside import qt
except ImportError:
    print('NO_PYSIDE'); raise SystemExit(0)
from wwb_scanner.ui.pyside.qt import QtCore, QtQml, QApplication
from wwb_scanner.ui.pyside import main as ui_main
from wwb_scanner.ui.pyside.device_config import DeviceInfo

app = QApplication(sys.argv[:1])
app.setOrganizationName('wwb-gainbtn-test'); app.setApplicationName('wwb_scanner')
ui_main.setup_settings('wwb-gainbtn-test', 'wwb_scanner')
getattr(ui_main, 'apply_style', lambda: None)()
d = qa_ui.portable_qml_copy()
engine = QtQml.QQmlApplicationEngine()
engine.setBaseUrl(str(d)); engine.addImportPath(str(d)); engine.addImportPath(qt.compat_qml_dir(d))
ui_main.register_qml_types(); engine.load(str(d / 'main.qml'))
win = engine.rootObjects()[0]
pump = lambda s: qa_ui.pump(app, s)
win.show(); pump(1.0)
btn = win.findChildren(QtCore.QObject, 'calibrateGainsButton')[0]
other = win.findChildren(QtCore.QObject, 'calibrateButton')[0]
si = [o for o in win.findChildren(QtCore.QObject)
      if o.metaObject().indexOfMethod('calibrateGains()') >= 0][0]
rtl, air = DeviceInfo(), DeviceInfo()
air.driver = 'airspy'

def check(dev, enabled, what):
    si.setProperty('deviceInfo', dev); pump(0.4)
    assert btn.property('enabled') is enabled, what

check(rtl, True, 'RTL-SDR')
check(air, False, 'Airspy')
si.scannerRunState.emit(False); pump(0.4)
assert not btn.property('enabled'), 'Airspy, after a change of the run state'
assert other.property('enabled'), 'the floor calibration stays available'
check(rtl, True, 'back to the RTL-SDR')
print('OK')
'''


def test_gain_steps_button_is_off_for_the_airspy(tmp_path):
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', HOME=str(tmp_path),
               XDG_CONFIG_HOME=str(tmp_path / 'cfg'),
               PYTHONPATH=ROOT + os.pathsep + os.environ.get('PYTHONPATH', ''))
    run = subprocess.run([sys.executable, '-c', 'ROOT = %r\n' % ROOT + WINDOW],
                         env=env, capture_output=True, text=True, timeout=240)
    if 'NO_PYSIDE' in run.stdout:
        pytest.skip('no Qt binding')
    assert run.returncode == 0 and 'OK' in run.stdout, run.stdout[-800:] + run.stderr[-3000:]
