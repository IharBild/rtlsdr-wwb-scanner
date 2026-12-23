"""Audit 22.12.2026, faults of the window (A-2 ... A-5, B-2).

A-2  F5 with a Start / End typed and not confirmed scanned the old range.
A-3  a zoomed graph did not follow new data: a peak or a whole new scan stayed out of sight.
A-4  a second scan a little wider than the first was cut off at the edge of the axis.
A-5  the list at the cursor showed levels of scans that did not measure that frequency.
B-2  File > Quit ends the program the way the close button does.
"""
from test_v2215_window import _child, _WINDOW

_TOOLS = _WINDOW + r'''
def ev(obj, code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(obj), obj, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value
def controller(code):          # in the context of Graph.qml: its ids are visible
    return ev(named('graphViewController')[0], code)
def load(name, lo, hi):
    with open(name, 'w') as f:
        n = int(round((hi - lo) / 0.025)) + 1
        f.write(''.join('%.3f,%.1f\n' % (lo + 0.025 * i, -100 - i % 3) for i in range(n)))
    js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath(name)).toString()))
    pump(0.8)
'''

_TYPED = _TOOLS + r'''
controls = [o for o in win.findChildren(QtCore.QObject)
            if o.metaObject().indexOfProperty('rangeCount') >= 0
            and o.metaObject().indexOfSignal('openBands()') >= 0][0]
def cfg(code):
    return ev(controls, code)
def text_of(name):
    item = [i for i in below(controls) if i.property('name') == name
            and i.metaObject().indexOfProperty('textValue') >= 0][0]
    return [i for i in below(item) if i.metaObject().indexOfSignal('editingFinished()') >= 0][0]

started = []                                   # the range of the settings when the scan is asked for
controls.scannerState.connect(lambda state: started.append((cfg('config.startFreq'), cfg('config.endFreq'),
                                                            cfg('config.scanRanges'))))
for how, name, typed, want in (('toggleScan()', 'End Freq', '476', (470., 476.)),
                               ('pressStart()', 'Start Freq', '471,5', (471.5, 536.))):
    cfg('config.startFreq = 470.0; config.endFreq = %s' % ('472.0' if name == 'End Freq' else '536.0'))
    pump(0.3)
    field = text_of(name)
    field.forceActiveFocus()
    field.setProperty('text', typed)            # typed, not confirmed by Enter or another field
    del started[:]
    cfg(how)
    pump(0.3)
    assert started and started[0][:2] == want, (how, started)

# nothing typed: a value finer than the field shows stays, and chosen Bands ranges stay
cfg("config.startFreq = 470.0125; config.endFreq = 500.0")
cfg("config.scanRanges = '[[470.0125, 480], [490, 500]]'")
pump(0.3)
text_of('Start Freq').forceActiveFocus()
del started[:]
cfg('toggleScan()')
pump(0.3)
assert started and started[0] == (470.0125, 500.0, '[[470.0125, 480], [490, 500]]'), started
# and leaving the field later changes nothing either
text_of('Start Freq').editingFinished.emit()
pump(0.2)
assert cfg('config.startFreq') == 470.0125 and cfg('config.scanRanges') != ''
print('child ok', flush=True)
'''


def test_a_range_typed_and_not_confirmed_is_the_one_that_is_scanned(tmpdir):
    _child(_TYPED, tmpdir)


_ZOOMED = _TOOLS + r'''
def view():
    return (controller('viewController.viewMin.x'), controller('viewController.viewMax.x'))
def axes():
    return tuple(controller('[axisX.min, axisX.max, axisY.min, axisY.max].join(",")').split(','))

controller('viewController.setDataExtents(Qt.point(470, -110), Qt.point(700, -60))')
pump(0.3)
controller('viewController.zoomXAt(0.2, 500)')
pump(0.3)
zoomed = view()
assert zoomed[1] - zoomed[0] < 60, zoomed

# a stronger peak arrives: the level axis takes it, the frequencies in view stay
controller('viewController.setDataExtents(Qt.point(470, -110), Qt.point(700, -30))')
pump(0.3)
assert float(axes()[3]) >= -30, axes()
assert abs(view()[0] - zoomed[0]) < 1e-6 and abs(view()[1] - zoomed[1]) < 1e-6, (view(), zoomed)
assert controller('viewController.isZoomed') is True

# a scan of another range: the view moves into it
controller('viewController.setDataExtents(Qt.point(823, -115), Qt.point(900, -40))')
pump(0.3)
lo, hi = view()
assert lo >= 823 - 1e-6 and hi <= 900 + 1e-6 and abs((hi - lo) - (zoomed[1] - zoomed[0])) < 1e-6, (lo, hi)
x0, x1 = (float(v) for v in axes()[:2])
assert x0 >= 823 - 0.3 and x1 <= 900 + 0.3, axes()

# a range narrower than the zoomed view: all of it is shown, and the graph is not "zoomed" any more
controller('viewController.setDataExtents(Qt.point(500, -115), Qt.point(502, -40))')
pump(0.3)
assert abs(view()[0] - 500) < 1e-6 and abs(view()[1] - 502) < 1e-6, view()
assert controller('viewController.isDefault') is True
print('child ok', flush=True)
'''


def test_a_zoomed_graph_follows_new_data(tmpdir):
    _child(_ZOOMED, tmpdir)


_WIDER = _TOOLS + r'''
controller('viewController.setDataExtents(Qt.point(470, -110), Qt.point(700, -60))')
pump(0.3)
controller('viewController.setDataExtents(Qt.point(470, -110), Qt.point(701, -60))')
pump(0.3)
assert controller('axisX.max') >= 701 - 1e-6, controller('axisX.max')
controller('viewController.setDataExtents(Qt.point(469.2, -110), Qt.point(701, -60))')
pump(0.3)
assert controller('axisX.min') <= 469.2 + 1e-6, controller('axisX.min')
print('child ok', flush=True)
'''


def test_a_slightly_wider_scan_is_not_cut_off(tmpdir):
    _child(_WIDER, tmpdir)


_CURSOR = _TOOLS + r'''
load('far.csv', 823.0, 832.0)
load('wide.csv', 470.0, 700.0)                 # the active one
def others(f):
    js('placeCursor(%r, 0)' % f)
    pump(0.3)
    return js('cursorOtherLevels().map(function(o) { return o.name }).join(",")')
assert others(600.0) == '', others(600.0)      # far.csv did not measure 600 MHz
load('same.csv', 590.0, 610.0)
js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('wide.csv')).toString()))
pump(0.8)
assert 'same' in others(600.0) and 'far' not in others(600.0), others(600.0)
assert 'same' in others(609.99) and 'same' not in others(640.0), (others(609.99), others(640.0))
print('child ok', flush=True)
'''


def test_the_cursor_lists_only_scans_that_measured_the_frequency(tmpdir):
    _child(_CURSOR, tmpdir)


_QUIT = _TOOLS + r'''
assert win.isVisible()
menu_bar = win.property('menuBar')
quit_action = named('quitAction')[0]
ev(quit_action, 'trigger()')
pump(0.5)
assert not win.isVisible(), 'the window is still open after File > Quit'
print('child ok', flush=True)
'''


def test_file_quit_closes_the_window(tmpdir):
    _child(_QUIT, tmpdir)
