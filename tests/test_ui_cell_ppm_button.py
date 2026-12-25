"""The button "Measure ppm (4G/5G)" of the settings window: it is in the QML, it uses the dongle
like the frequency scale check (no scan meanwhile), closing the window stops it, and its texts
are translated."""
import os
import subprocess
import sys
import textwrap

import pytest

import wwb_scanner
from wwb_scanner.scanner import cell_ppm
from test_v2215_window import _child, _WINDOW
from wwb_scanner.ui.pyside import i18n

QML = os.path.join(os.path.dirname(os.path.abspath(wwb_scanner.__file__)), 'ui', 'pyside', 'qml')
BUTTON = 'Measure ppm (4G/5G)'
MESSAGES = [
    'Measuring the frequency error on 4G/5G cells (%d of %d, %.1f MHz)...',
    'Frequency error not measured: no 4G/5G cell found (antenna on, near a window helps).',
    'Frequency error not measured: the cells do not agree (%s ppm). Let the dongle warm up and measure again.',
    'Frequency error %+.2f ppm from one cell only: not saved, two are needed.',
    'Frequency error %+.2f ppm from %d cells (spread %.2f ppm). Saved for this receiver: correction %+.2f ppm.',
    'Frequency error not measured: %s',
    'Frequency correction %+.2f ppm of the 4G/5G measurement of %s.',
    cell_ppm.STOPPED_TEXT,
    cell_ppm.NOT_SUPPORTED_TEXT,
]


def test_the_button_is_in_the_settings_file():
    dlg = open(os.path.join(QML, 'ScanControlsDialog.qml'), encoding='utf-8').read()
    assert "objectName: 'measurePpmButton'" in dlg and 'qsTr("%s")' % BUTTON in dlg
    assert 'root.scanner.measureFrequencyError()' in dlg
    # off while a scan or a check runs; shown for every receiver
    block = dlg[dlg.index('// the ppm correction of this dongle'):dlg.index("objectName: 'measurePpmButton'")]
    assert "deviceDriver" not in block
    assert '!root.scanRunning && !root.scanner.scaleChecking' in dlg
    assert 'measurePpmBtn.enabled =' not in dlg             # an assignment would end the binding


@pytest.mark.parametrize('code', ['rus', 'pol', 'ukr', 'bel'])
def test_texts_are_translated(code):
    cat = i18n.catalog(code)
    assert cat.get(BUTTON) and cat[BUTTON] != BUTTON
    tips = [k for k in cat if k.startswith('Measures the frequency error of the receiver')]
    assert len(tips) == 1 and cat[tips[0]]
    msgs = i18n.messages(code)
    for m in MESSAGES:
        assert msgs.get(m), m


def test_a_message_keeps_its_numbers():
    got = i18n.translate_message('Frequency error +61.60 ppm from 3 cells (spread 0.16 ppm). '
                                 'Saved for this receiver: correction +61.60 ppm.', 'rus')
    assert got.count('+61.60') == 2 and 'Frequency' not in got


def test_the_measurement_and_the_scan_exclude_each_other():
    code = textwrap.dedent('''
        import sys, types, os, tempfile, threading
        os.environ['HOME'] = os.environ['USERPROFILE'] = tempfile.mkdtemp(prefix='ppm_')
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
        from wwb_scanner.scanner import cell_ppm
        s = ui.ScannerInterface()
        # without a dongle it says why, and does not start a thread
        s.measureFrequencyError()
        assert s.scaleChecking is False and s.scaleCheckText != '' and s._scale_thread is None
        # while it runs no scan starts, and closing the window stops it
        running = threading.Event()
        def fake(base, should_stop=None, on_progress=None, **kw):
            on_progress('Measuring the frequency error on 4G/5G cells (1 of 2, 793.5 MHz)...')
            running.set()
            while not should_stop():
                threading.Event().wait(0.01)
            return cell_ppm.Result('stopped', 0.0, None, [], cell_ppm.STOPPED_TEXT)
        cell_ppm.run = fake
        s.start_problem = lambda: ''
        s.user_scan_config = lambda: None
        s.measureFrequencyError()
        assert running.wait(10) and s.scaleChecking is True and '793.5' in s.scaleCheckText
        assert s._begin() is False
        assert s.shutdown(10.0) is True
        assert s.scaleChecking is False
        print('OK')
    ''')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
    r = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env=env, timeout=120)
    assert r.returncode == 0, r.stderr[-1500:]
    assert ('OK' in r.stdout) or ('NO_PYSIDE' in r.stdout), r.stdout + r.stderr[-800:]


_RESULT_CODE = _WINDOW.replace('engine = QtQml.QQmlApplicationEngine()', '''from wwb_scanner.ui.pyside import i18n
i18n.install(app, 'rus')
engine = QtQml.QQmlApplicationEngine()''') + r'''
win.setWidth(1920); win.setHeight(1030); pump(0.8)
si = [o for o in win.findChildren(QtCore.QObject)
      if o.metaObject().indexOfMethod('measureFrequencyError()') >= 0][0]
js('scanControlsDialog.open()'); pump(1.2)
text = i18n.translate_message('Frequency error +0.19 ppm from 4 cells (spread 0.36 ppm). '
                              'Saved for this dongle: correction +0 ppm.', 'rus')
si._set_scale_text(text, False); pump(0.8)
label = named('checkScaleLabel')[0]
assert label.isVisible() and label.property('text') == text and not label.property('truncated')
s = named('scanSettingsScroller')[0]
assert s.property('contentHeight') <= s.property('height') + 1, (s.property('contentHeight'), s.property('height'))
other = i18n.translate_message('Frequency error not measured: the cells do not agree (0.15, 6.34 ppm). '
                               'Let the dongle warm up and measure again.', 'rus')
si._set_scale_text(other, False); pump(0.8)
assert s.property('contentHeight') <= s.property('height') + 1, (s.property('contentHeight'), s.property('height'))
# the line "Gain now" makes room for the result, and comes back without one
assert not named('suggestGainLabel')[0].isVisible()
si._set_scale_text('', False); pump(0.5)
assert named('suggestGainLabel')[0].isVisible()
print('child ok', flush=True)
'''


def test_the_result_is_seen_without_scrolling(tmpdir):
    _child(_RESULT_CODE, tmpdir)


# Owner's PC, 25.12: after "Suggest gain" the note takes two lines, and the result of the measurement went
# under the lower edge of the tab.
_RESULT_AFTER_SUGGEST_CODE = _WINDOW.replace('engine = QtQml.QQmlApplicationEngine()', '''from wwb_scanner.ui.pyside import i18n
i18n.install(app, 'rus')
engine = QtQml.QQmlApplicationEngine()''') + r'''
win.setWidth(1920); win.setHeight(1030); pump(0.8)
si = [o for o in win.findChildren(QtCore.QObject)
      if o.metaObject().indexOfMethod('measureFrequencyError()') >= 0][0]
js('scanControlsDialog.open()'); pump(1.2)
note = ('Установлено: индекс 18: на 0.4 дБ ниже лучшей чувствительности, плиток в пределе 2 % · '
        'встроенный профиль Airspy Mini, Варшава, 12.2026, антенна у окна')
js('scanControlsDialog.suggestNote = "%s"' % note); pump(0.5)
text = i18n.translate_message('Frequency error -4.20 ppm from 4 cells (spread 0.28 ppm). '
                              'Saved for this receiver: correction -4.20 ppm.', 'rus')
si._set_scale_text(text, False); pump(0.8)
label = named('checkScaleLabel')[0]
assert label.isVisible() and label.property('text') == text and not label.property('truncated')
gain = named('suggestGainLabel')[0]
s = named('scanSettingsScroller')[0]
fits = lambda: s.property('contentHeight') <= s.property('height') + 1
# one of the two is shown, the newer one: both together do not fit
assert not gain.isVisible() and fits(), (s.property('contentHeight'), s.property('height'))
js('scanControlsDialog.suggestNote = ""'); js('scanControlsDialog.suggestNote = "%s"' % note); pump(0.5)
assert gain.isVisible() and gain.property('lineCount') == 2 and not label.isVisible() and fits()
si._set_scale_text(text + ' ', False); pump(0.8)
assert label.isVisible() and not gain.isVisible() and fits()
si._set_scale_text('', False); pump(0.5)
assert gain.isVisible() and gain.property('text') == note
print('child ok', flush=True)
'''


def test_the_result_is_seen_after_a_gain_suggestion(tmpdir):
    _child(_RESULT_AFTER_SUGGEST_CODE, tmpdir)
