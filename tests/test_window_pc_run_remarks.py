"""Small things seen on the PC run of the redesign: the time left counted the
start of the dongle, the preset list kept the name after the range was typed,
the mouse wheel did not zoom, the export dialog had no file name, and a card
showed a span as "686.1-686.1"."""
from test_v2215_window import _child, _WINDOW

_CODE = _WINDOW + r'''
from wwb_scanner.ui.pyside.qt import QtGui

def ev(obj, code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(obj), obj, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), (code, expr.error().toString())
    return value

controls = named('presetCombo')[0]
while controls.metaObject().indexOfProperty('scanRunning') < 0:
    controls = controls.parent()
combo = named('presetCombo')[0]

# the preset list shows a name only while the range is that preset
ev(controls, 'config.scanRanges = ""; config.startFreq = 470; config.endFreq = 700'); pump(0.3)
assert combo.property('currentText') == 'UHF 470-700', combo.property('currentText')
ev(controls, 'config.endFreq = 650'); pump(0.3)
assert combo.property('currentText') == 'Preset...', combo.property('currentText')

# time left: the seconds before the first tile are not scan speed
controls.setProperty('scanRunning', True)
ev(controls, 'scanStartMs = Date.now() - 6000')
controls.setProperty('progress', 0.1)
controls.setProperty('progress', 0.55)
ev(controls, 'estimate(firstMs + 4000)')
assert controls.property('timeLeft') == '~4 s left', controls.property('timeLeft')
controls.setProperty('scanRunning', False); pump(0.2)

# a card: a span narrower than its printed digits is one frequency
cards = named('scanRemarks')[0] if named('scanRemarks') else None
assert cards is not None
assert ev(cards, 'where({spans: [[686.12, 686.14], [693.0, 694.0]], freqs: []})') == '686.1, 693.0-694.0'

with open('a.csv', 'w') as f:
    f.write(''.join('%.3f,%.1f\n' % (470 + 0.025 * i, -90 - i % 7) for i in range(400)))
js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('a.csv')).toString()))
pump(2.0)

# the mouse wheel zooms around the frequency under the cursor
view = named('graphViewController')[0]
area = named('chartMouse')[0]
def span():
    return view.property('viewMin').x(), view.property('viewMax').x()
def wheel(fx, delta):
    p = area.mapToScene(QtCore.QPointF(area.width() * fx, area.height() * 0.5))
    e = QtGui.QWheelEvent(p, p, QtCore.QPoint(0, 0), QtCore.QPoint(0, delta), QtCore.Qt.NoButton,
                          QtCore.Qt.NoModifier, QtCore.Qt.NoScrollPhase, False)
    app.sendEvent(win, e); pump(0.5)
lo0, hi0 = span()
wheel(0.75, 120); wheel(0.75, 120)
lo1, hi1 = span()
assert hi1 - lo1 < (hi0 - lo0) * 0.85, (lo0, hi0, lo1, hi1)
assert lo1 - lo0 > hi0 - hi1 >= 0, 'zoom goes to the cursor, right of the middle'
for i in range(8):
    wheel(0.5, -120)
lo2, hi2 = span()
assert abs(lo2 - lo0) < 1e-3 and abs(hi2 - hi0) < 1e-3, (lo0, hi0, lo2, hi2)

# export: the dialog gets a name, and a file it did not ask about is kept
export = named('exportDialog')[0]
name = ev(export, 'suggestName(new Date(2026, 11, 7, 19, 36).getTime() / 1000, 0.5, 1766.0)')
assert name == 'scan-2026-12-07-1936-0-1766MHz', name
assert ev(export, 'suggestName(0, 470.0, 480.0)') == 'scan-470-480MHz'
open('out.csv', 'w').write('old')
open('out-2.csv', 'w').write('old')
export.setProperty('graphData', js('activeSpectrum'))
url = QtCore.QUrl.fromLocalFile(os.path.abspath('out')).toString()
ev(export, 'doExport(%s, "Shure WWB CSV (*.csv)")' % json.dumps(url)); pump(1.0)
assert open('out.csv').read() == 'old' and open('out-2.csv').read() == 'old'
assert os.path.getsize('out-3.csv') > 100
# a name with the extension was confirmed by the dialog itself
ev(export, 'doExport(%s, "Shure WWB CSV (*.csv)")' % json.dumps(url + '.csv')); pump(1.0)
assert os.path.getsize('out.csv') > 100
print('child ok', flush=True)
'''


def test_pc_run_remarks(tmpdir):
    _child(_CODE, tmpdir)
