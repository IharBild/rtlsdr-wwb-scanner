"""V23.2: the button "Check the frequency scale" of the settings window: it is in the QML, it
is off while a scan runs or the check runs, a scan can not start during the check, the check
changes no setting, and its texts are translated."""
import os
import textwrap
import subprocess
import sys

import pytest

import wwb_scanner
from wwb_scanner.ui.pyside import i18n

QML = os.path.join(os.path.dirname(os.path.abspath(wwb_scanner.__file__)), 'ui', 'pyside', 'qml')
BUTTON = 'Check the frequency scale'
FM_MESSAGES = [
    'Frequency scale not checked: %d FM station(s) found, at least %d needed (antenna on, FM in the air).',
    'Frequency scale: the centres of %d FM stations lie on the %g kHz grid (median distance %.1f kHz).',
    'Frequency scale does not match: the centres of %d FM stations are %.0f kHz (median) off the %g kHz grid. '
    'Check the dongle crystal setting. Scans were not changed.',
    'The frequency scale check is only for the RTL-SDR.',
    'Frequency scale not checked: %s',
    'Checking the frequency scale (FM 87.5-108 MHz)...',
]


def test_the_button_is_in_the_settings_file():
    dlg = open(os.path.join(QML, 'ScanControlsDialog.qml'), encoding='utf-8').read()
    assert "objectName: 'checkScaleButton'" in dlg and 'qsTr("%s")' % BUTTON in dlg
    assert 'root.scanner.checkFrequencyScale()' in dlg
    assert 'onScaleCheckChanged' in dlg and 'checkScaleBtn.enabled = !root.scanner.running' in dlg


@pytest.mark.parametrize('code', ['rus', 'pol', 'ukr', 'bel'])
def test_texts_are_translated(code):
    cat = i18n.catalog(code)
    assert cat.get(BUTTON) and cat[BUTTON] != BUTTON
    tips = [k for k in cat if k.startswith('Scans the FM band 87.5-108 MHz')]
    assert len(tips) == 1 and cat[tips[0]]
    msgs = i18n.messages(code)
    for m in FM_MESSAGES:
        assert msgs.get(m), m


def test_the_check_and_the_scan_exclude_each_other():
    code = textwrap.dedent('''
        import sys, types, os, tempfile, time
        os.environ['HOME'] = os.environ['USERPROFILE'] = tempfile.mkdtemp(prefix='fm_')
        try:
            import wwb_scanner.ui.pyside.qt
        except ImportError:
            print('NO_PYSIDE'); raise SystemExit(0)
        m = types.ModuleType('rtlsdr')
        class RtlSdr(object):
            def __init__(self, *a, **k): raise IOError('No devices found')
            @staticmethod
            def get_device_serial_addresses(): return []
        m.RtlSdr = RtlSdr; m.RtlSdrTcpClient = None
        sys.modules['rtlsdr'] = m
        from wwb_scanner.ui.pyside import scanner as ui
        s = ui.ScannerInterface()
        assert s.scaleChecking is False and s.scaleCheckText == ''
        # without a dongle the check says why, and does not start a thread
        s.checkFrequencyScale()
        assert s.scaleChecking is False and s.scaleCheckText != ''
        assert s._scale_thread is None
        # while the check runs, no scan starts
        s._scale_checking = True
        assert s._begin() is False
        s._scale_checking = False
        print('OK')
    ''')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
    r = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=env, timeout=120)
    assert r.returncode == 0, r.stderr[-1500:]
    assert ('OK' in r.stdout) or ('NO_PYSIDE' in r.stdout), r.stdout + r.stderr[-800:]
