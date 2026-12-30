"""V23.2, plan 4.3 stage 2: the switch "Mark peaks seen by one tile only" of the settings window
reaches the scan (processing.mark_overlaps), is off by default, and its texts are translated."""
import os
import sys
import textwrap
import subprocess

import pytest

import wwb_scanner
from wwb_scanner.ui.pyside import i18n

QML = os.path.join(os.path.dirname(os.path.abspath(wwb_scanner.__file__)), 'ui', 'pyside', 'qml')
LABEL = 'Mark peaks seen by one tile only'


def test_the_switch_is_in_the_settings_files():
    conf = open(os.path.join(QML, 'ScanConfig.qml'), encoding='utf-8').read()
    assert conf.count('markOverlaps') == 4
    dlg = open(os.path.join(QML, 'ScanControlsDialog.qml'), encoding='utf-8').read()
    assert "objectName: 'markOverlapsSwitch'" in dlg and 'qsTr("%s")' % LABEL in dlg
    assert 'config.markOverlaps = root.markOverlaps;' in dlg and 'root.markOverlaps = config.markOverlaps;' in dlg


@pytest.mark.parametrize('code', ['rus', 'pol', 'ukr', 'bel'])
def test_label_tip_and_status_line_are_translated(code):
    texts = i18n.catalog(code)
    assert texts.get(LABEL) and texts[LABEL] != LABEL
    tips = [k for k in texts if k.startswith('The scan is read in overlapping tiles')]
    assert len(tips) == 1 and texts[tips[0]]
    msgs = i18n.messages(code)
    key = '%d peak(s) seen by one tile only (marked, possible artefact of the dongle)'
    assert msgs.get(key) and '%1' in msgs[key]


def test_the_switch_reaches_the_scan_config():
    code = textwrap.dedent('''
        import sys, types, os, tempfile
        os.environ['HOME'] = os.environ['USERPROFILE'] = tempfile.mkdtemp(prefix='ov_')
        try:
            import wwb_scanner.ui.pyside.qt
        except ImportError:
            print('NO_PYSIDE'); raise SystemExit(0)
        m = types.ModuleType('wwb_scanner.receivers.librtlsdr')
        class RtlSdr(object):
            def __init__(self, *a, **k): raise IOError('No devices found')
            @staticmethod
            def get_device_serial_addresses(): return []
        m.RtlSdr = RtlSdr; m.RtlSdrTcpClient = None
        sys.modules['wwb_scanner.receivers.librtlsdr'] = m
        from wwb_scanner import scan_dll
        scan_dll._cache['lib'] = None
        from wwb_scanner.ui.pyside.qt import QApplication, QtCore
        from wwb_scanner.ui.pyside import scanner as S
        app = QApplication([])
        class Dev(QtCore.QObject):
            device_serial = '00000001'
        si = S.ScannerInterface()
        si.scanConfig = S.ScanConfigData()
        si.scanConfig.startFreq, si.scanConfig.endFreq = 470., 474.
        si.gain = 33.8
        si.sampleRate = 2400.
        si.deviceInfo = Dev()
        assert si.scanConfig.markOverlaps is False
        assert si.build_scan_config().processing.mark_overlaps is False
        si.scanConfig.markOverlaps = True
        assert si.build_scan_config().processing.mark_overlaps is True
        si.calibrating = True
        assert si.build_scan_config().processing.mark_overlaps is False
        print('ALL_OK')
    ''')
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p), QT_QPA_PLATFORM='offscreen')
    r = subprocess.run([sys.executable, '-c', code], env=env, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=180)
    out = r.stdout.decode('utf-8', 'replace')
    if 'NO_PYSIDE' in out:
        pytest.skip('no Qt binding')
    assert r.returncode == 0 and 'ALL_OK' in out, out[-3000:]
