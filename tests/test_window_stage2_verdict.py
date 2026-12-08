"""Redesign stage 2: first steps on the empty graph, the verdict above the graph,
the cards of what to check, the age of the scans."""
import os

from test_v2215_window import _child, _WINDOW

_CODE = _WINDOW + r'''
def drawn(name):
    # items of a Repeater are children of the drawn tree, not of the objects
    return [i for i in below(win.contentItem()) if i.objectName() == name] or named(name)

def one(name):
    found = drawn(name)
    assert found, name
    return found[0]

def shown(name):
    return any(i.property('visible') for i in drawn(name))

assert not shown('startGuide') and not shown('scanVerdict')   # the card is off for now
with open('a.csv', 'w') as f:
    f.write(''.join('%.3f,%.1f\n' % (470 + 0.025 * i, -90 - i % 7) for i in range(2000)
                    if not 800 <= i < 960))
js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('a.csv')).toString()))
pump(1.5)
assert shown('scanVerdict')
assert one('verdictText').property('text') == 'Parts of the range were not measured'
# an imported file has no time of its own scan
assert one('verdictWhen').property('text') == ''
assert shown('remarkCard_not_measured')

before = js('scanSummary.remarks[0].spans[0]')
assert abs(before[0] - 490) < 0.1 and abs(before[1] - 494) < 0.1, before
action = one('remarkAction_not_measured')
action.clicked.emit()
pump(0.5)
axis = [o for o in win.findChildren(QtCore.QObject, 'graphViewController')][0]
lo, hi = axis.property('viewMin').x(), axis.property('viewMax').x()
assert lo <= before[0] and hi >= before[1] and hi - lo < 20, (lo, hi)

# the texts follow the language
expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(win), win, "language.select('rus')")
expr.evaluate()
pump(0.8)
assert one('verdictText').property('text') != 'Parts of the range were not measured'
expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(win), win, "language.select('eng')")
expr.evaluate()
pump(0.8)

# deleting the last scan brings the first steps back
js('removeSpectrum(activeSpectrum)')
pump(0.8)
assert not shown('startGuide') and not shown('scanVerdict') and not shown('scanRemarks')
print('child ok', flush=True)
'''


def test_stage2_window(tmpdir):
    _child(_CODE, tmpdir)


_AGE = _WINDOW + r'''
comp = QtQml.QQmlComponent(engine, QtCore.QUrl.fromLocalFile(str(ui_main.QML_PATH / 'AgeText.qml')))
probe = comp.create()
assert probe is not None, comp.errorString()
def of(when, now):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(probe), probe, 'of(%d, %d)' % (when, now))
    value = qt.js_value(expr.evaluate())
    return value[0] if isinstance(value, tuple) else value

now = 2000000000
assert of(0, now) == ''
assert of(now - 30, now) == 'just now'
assert of(now - 600, now) == '10 min ago'
assert of(now - 3 * 3600 - 5, now) == '3 h ago'
assert of(now - 5 * 86400, now) == '5 days ago'
print('child ok', flush=True)
'''


def test_age_of_a_scan(tmpdir):
    _child(_AGE, tmpdir)


# a real scan in the window (the simulator), whole and stopped half way
_LIVE = _WINDOW.replace('from wwb_scanner.ui.pyside import qt, main as ui_main', """sys.path[:0] = [TOOLS, TESTS]
import qa_ui                    # the fake dongle of the window checks
from wwb_scanner.ui.pyside import qt, main as ui_main""") + r'''
controls = [o for o in win.findChildren(QtCore.QObject)
            if o.metaObject().indexOfProperty('rangeCount') >= 0
            and o.metaObject().indexOfSignal('openBands()') >= 0][0]
def cfg(code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(controls), controls, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value
button = named('scanButton')[0]
text = named('verdictText')[0]

def running():
    return button.property('text') == 'Stop'

def finish():
    end = time.time() + 120
    while running() and time.time() < end:
        pump(0.2)
    assert not running()
    pump(1.5)

cfg('config.startFreq = 470'); cfg('config.endFreq = 480')
button.clicked.emit()
pump(0.3)
finish()
assert named('scanVerdict')[0].property('visible')
assert js('scanSummary.ours') and js('scanSummary.state') in ('clean', 'remarks'), js('scanSummary')
assert text.property('text').startswith('Scan done'), text.property('text')
assert named('verdictWhen')[0].property('text').startswith('just now')

cfg('config.startFreq = 470'); cfg('config.endFreq = 1700')
button.clicked.emit()
end = time.time() + 60
while js('activeSpectrum.series.count') < 500 and time.time() < end:
    pump(0.1)
pump(0.3)
assert running()
assert not named('scanVerdict')[0].property('visible')      # no verdict while it runs
button.clicked.emit()
finish()
assert js('scanSummary.state') == 'gaps', js('scanSummary')
assert text.property('text') == 'Parts of the range were not measured'
print('child ok', flush=True)
'''


def test_stage2_live_scan(tmpdir):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    paths = 'import sys\nTOOLS = %r\nTESTS = %r\n' % (os.path.join(root, 'tools'), os.path.join(root, 'tests'))
    _child(paths + _LIVE, tmpdir)
