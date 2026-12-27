"""PC check of the audit fixes, 22.12.2026: a zoomed graph and a new scan of another range.

A-3 made the data extents follow the data, but they hold every scan, so the view stayed where it was and the new
scan was added out of sight - also with all the other scans hidden, because hidden scans were counted too.
Now: a new scan wholly outside the view moves the view to it, and a hidden scan is not part of the extents.
"""
import os

from test_v2215_window import _child, _WINDOW

TESTS = os.path.dirname(os.path.abspath(__file__))

_TOOLS = _WINDOW + r'''
def ev(obj, code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(obj), obj, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value
def controller(code):
    return ev(named('graphViewController')[0], code)
def view():
    return (controller('viewController.viewMin.x'), controller('viewController.viewMax.x'))
def axis():
    return (controller('axisX.min'), controller('axisX.max'))
def near(got, want, tol=0.1):
    return abs(got[0] - want[0]) <= tol and abs(got[1] - want[1]) <= tol
def load(name, lo, hi, level=-100):
    with open(name, 'w') as f:
        n = int(round((hi - lo) / 0.025)) + 1
        f.write(''.join('%.3f,%.1f\n' % (lo + 0.025 * i, level - i % 3) for i in range(n)))
    js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath(name)).toString()))
    pump(1.0)
def show(name, state):
    js('spectrumGraphs.filter(function(g) { return g && g.name.indexOf(%s) >= 0 })[0]'
               '.graphVisible = %s' % (json.dumps(name), 'true' if state else 'false'))
    pump(0.5)
def zoom(at, factor):
    controller('viewController.zoomXAt(%r, %r)' % (factor, at))
    pump(0.5)
'''

_OUTSIDE = _TOOLS + r'''
load('low.csv', 470.0, 700.0)
zoom(500.0, 0.2)
zoomed = view()
assert zoomed[1] - zoomed[0] < 60, zoomed

load('near.csv', 490.0, 520.0)                  # partly in view: the view stays
assert near(view(), zoomed, 1e-6), (view(), zoomed)

load('far.csv', 823.0, 832.0)                   # wholly outside: the view goes to it
assert near(view(), (823.0, 832.0)), view()
assert near(axis(), (823.0, 832.0), 0.3), axis()
assert controller('viewController.isDefault') is False

# only a new scan moves the view: later changes of the data leave it where the user put it
controller('viewController.panBy(-300)'); pump(0.5)
panned = view()
show('near', False)
assert near(view(), panned, 1e-6), (view(), panned)
show('near', True)
assert near(view(), panned, 1e-6), (view(), panned)

controller('viewController.reset()'); pump(0.5)
assert near(view(), (470.0, 832.0)), view()
load('other.csv', 600.0, 610.0)                 # not zoomed: all of the data stays in view
assert near(view(), (470.0, 832.0)), view()
assert controller('viewController.isDefault') is True
print('child ok', flush=True)
'''

_HIDDEN = _TOOLS + r'''
load('wide.csv', 470.0, 700.0)
load('far.csv', 823.0, 832.0, level=-60)
assert near(axis(), (470.0, 832.0), 0.5), axis()
top = controller('axisY.max')

show('far', False)                              # not drawn: not part of the graph's range
assert near(axis(), (470.0, 700.0), 0.5), axis()
assert controller('axisY.max') < top - 30, (controller('axisY.max'), top)
show('far', True)
assert near(axis(), (470.0, 832.0), 0.5), axis()

zoom(828.0, 0.05)                               # zoomed on the scan that is then hidden
show('far', False)
lo, hi = view()
assert 470.0 - 0.1 <= lo and hi <= 700.0 + 0.1, (lo, hi)

show('wide', False)                             # nothing shown: the axes stay as they are
before = axis()
assert near(axis(), before, 1e-6)

# the case of the PC: zoomed, the other scans hidden, a new scan of another range
load('next.csv', 823.0, 832.0)
assert near(view(), (823.0, 832.0)), view()
assert near(axis(), (823.0, 832.0), 0.5), axis()
print('child ok', flush=True)
'''

_LIVE = _TOOLS + r'''
sys.path.insert(0, TESTS_DIR)
import sim
from wwb_scanner.scanner import sdrwrapper
from wwb_scanner.ui.pyside import scanner as ui
air = sim.Air(noise=0.01).tone(603.0e6, 0.003)
sdrwrapper.RtlSdr = lambda **kw: sim.FakeRtlSdr(air=air, read_delay=0.02)
from wwb_scanner import scan_dll
scan_dll._cache['lib'] = None    # the simulator's handle must not reach librtlsdr
ui.ScannerInterface.start_problem = lambda self: ''

controls = [o for o in win.findChildren(QtCore.QObject)
            if o.metaObject().indexOfProperty('rangeCount') >= 0
            and o.metaObject().indexOfSignal('openBands()') >= 0][0]

load('low.csv', 470.0, 560.0)
zoom(480.0, 0.25)
assert view()[1] < 540, view()
ev(controls, "config.scanRanges = ''; config.startFreq = 600.0; config.endFreq = 606.0"); pump(0.3)
ev(controls, 'toggleScan()')
count = 'spectrumGraphs.filter(function(g){ return !!g }).length'
for _ in range(600):
    pump(0.1)
    if js(count) == 2 and not js('hasRunningScan()'):
        break
assert js(count) == 2 and not js('hasRunningScan()')
pump(1.0)
assert near(view(), (600.0, 606.0), 0.3), view()
print('child ok', flush=True)
'''.replace('TESTS_DIR', repr(TESTS))


def test_a_new_scan_outside_the_view_is_shown(tmpdir):
    _child(_OUTSIDE, tmpdir)


def test_a_hidden_scan_is_not_part_of_the_graph_range(tmpdir):
    _child(_HIDDEN, tmpdir)


def test_a_live_scan_outside_the_view_is_shown(tmpdir):
    _child(_LIVE, tmpdir)
