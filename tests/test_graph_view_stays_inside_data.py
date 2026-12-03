"""V23.1: the graph can not be scrolled or zoomed out of the scanned range.

Owner (03.12.2026, screenshot): with the slider at the left end of a zoomed
graph the axis ran from -40 MHz; there is no use for negative frequencies.
The view must stay inside the data (its centre was free, so half a window
stuck out at each end; zoom out was not limited at all)."""
from tests.test_v2215_window import _WINDOW, _child

_VIEW = _WINDOW + r'''
def js(code):          # in the context of Graph.qml: its ids are visible
    ctrl = named('graphViewController')[0]
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(ctrl), ctrl, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value

js('viewController.setDataExtents(Qt.point(0.5, -100), Qt.point(1766, 0))')
pump(0.3)

def view():
    return (js('viewController.viewMin.x'), js('viewController.viewMax.x'))

def inside(tag):
    lo, hi = view()
    assert lo >= 0.5 - 1e-6 and hi <= 1766 + 1e-6, (tag, lo, hi)

# zoom in four times, the slider to both ends, the arrow buttons past the ends
for _ in range(4):
    js('viewController.zoomXBy(1 - viewController.defaultZoomIncr)')
pump(0.2)
inside('zoomed in')
js('hViewControls.scrollToFraction(0)')
pump(0.2)
inside('slider left')
assert abs(view()[0] - 0.5) < 1e-6, view()
js('hViewControls.scrollToFraction(1)')
pump(0.2)
inside('slider right')
assert abs(view()[1] - 1766) < 1e-6, view()
for _ in range(40):
    js('viewController.scrollLeft()')
inside('arrow left')

# zoom out as far as the button goes: the whole range, never more
for _ in range(40):
    js('viewController.zoomXBy(1 + viewController.defaultZoomIncr)')
pump(0.2)
inside('zoomed out')
lo, hi = view()
assert abs(lo - 0.5) < 1e-6 and abs(hi - 1766) < 1e-6, view()
print('child ok', flush=True)
'''


def test_the_graph_view_never_leaves_the_scanned_range(tmpdir):
    _child(_VIEW, tmpdir)
