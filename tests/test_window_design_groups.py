"""07.12.2026: the rest of the redesign (three groups of the comparison with the mockups)."""
import numpy as np

from tests.test_v2215_window import _child, _WINDOW


class _Scan:
    def __init__(self, freqs, ranges):
        self.scan_config = {'scan_range': ranges}
        self.sample_data = {'frequency': np.asarray(freqs, float), 'dbFS': np.full(len(freqs), -100.)}


def test_scan_summary_pending_is_what_a_running_scan_has_not_read():
    from wwb_scanner import scan_summary
    assert scan_summary.pending(_Scan([], [470, 480])) == [(470., 480.)]
    (lo, hi), = scan_summary.pending(_Scan(470 + 0.025 * np.arange(201), [470, 480]))
    assert abs(lo - 475.0125) < 0.02 and hi == 480.


_CODE = _WINDOW + r'''
pump(0.5)
# a long report goes behind a button; a warning stays in sight
import logging
logging.getLogger('wwb_scanner.status').info('x' * 300); pump(0.3)
assert named('reportButton')[0].property('visible') and not named('statusLine')[0].property('visible')
logging.getLogger('wwb_scanner.status').warning('y' * 300); pump(0.3)
assert named('statusLine')[0].property('visible')
# the switches over the graph are the same settings as the View menu
for name, setting in (('ruleToggle', 'bandSettings.showRegulation'), ('spurToggle', 'uiSettings.showHiddenSpurMarks')):
    before = js(setting)
    QtCore.QMetaObject.invokeMethod(named(name)[0], 'click'); pump(0.3)
    assert js(setting) is (not before), name
# the receiver button names the gain where there is room; it never costs the tools
win.setWidth(1600); pump(0.4)
assert 'dB' in named('receiverButton')[0].property('text')
controls = named('scanControls')[0]
win.setWidth(int(controls.property('toolsNeed')) + 16); pump(0.4)
assert named('exportButton')[0].property('visible') and 'dB' not in named('receiverButton')[0].property('text')
win.setWidth(800); pump(0.3)
# translated: the first line of the presets and the names of the rules
js('language.select("rus")'); pump(0.6)
assert named('presetCombo')[0].property('displayText') != 'Preset...'
assert js('ruleText.of("no", "Not allowed")') != 'Not allowed'
js('language.select("eng")'); pump(0.3)
# dragging moves a zoomed view and stops at the ends of the data
with open('a.csv', 'w') as f:
    f.write(''.join('%.3f,%.1f\n' % (470 + 0.025 * i, -60 - i % 7) for i in range(400)))
js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('a.csv')).toString())); pump(0.8)
view = named('graphViewController')[0]
def vc(code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(view), view, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value
vc('zoomXBy(0.4)'); pump(0.2)
at = vc('viewMin.x')
vc('panBy(1)'); pump(0.2)
assert abs(vc('viewMin.x') - at - 1) < 1e-6
vc('panBy(-100)'); pump(0.2)
assert abs(vc('viewMin.x') - 470) < 1e-6
# "Scan these ranges" starts the scan
js('bandsDialog.info = ({count: 1, lo: 470, hi: 480, segments: "[]"})')
started = []
controls = named('scanControls')[0]
controls.scannerState.connect(lambda state: started.append(state))
js('bandsDialog.accept()'); pump(1.0)
assert started == [True], started
print('child ok', flush=True)
'''


def test_design_groups_window(tmpdir):
    _child(_CODE, tmpdir)


# a narrow window: Stop stays in sight while a scan runs, the settings fit
_NARROW = _WINDOW + r'''
win.setWidth(800); win.setHeight(600)
for code in ('rus', 'pol'):
    js('language.select("%s")' % code); pump(0.5)
    controls = named('scanControls')[0]
    controls.setProperty('scanRunning', True)
    controls.setProperty('progress', 0.5)
    controls.setProperty('timeLeft', '~1 min 20 s left')
    pump(0.5)
    button = named('scanButton')[0]
    right = button.mapToItem(win.contentItem(), QtCore.QPointF(button.property('width'), 0)).x()
    assert right <= win.width(), (code, right)
    controls.setProperty('scanRunning', False)
    dialog = named('scanControlsDialog')[0]
    js('scanControlsDialog.open()'); pump(0.6)
    assert dialog.property('width') <= win.width(), (code, dialog.property('width'))
    js('scanControlsDialog.close()'); pump(0.3)
print('child ok', flush=True)
'''


def test_design_groups_narrow_window(tmpdir):
    _child(_NARROW, tmpdir)
