"""Stricter than test_graph_axes_changes_range_once: ONE range change per axis.

Freeze at the start and the end of a scan (lab, 16.12.2026): min and max were assigned one after the other,
so every axis moved twice and QtCharts rebuilt the outline of every curve twice. QValueAxis.setRange moves
both ends in one go.

Freeze while scanning (owner, 16.12.2026, py-spy of the GUI thread).

26 % of the GUI thread went to LineChartItem::updateGeometry (the stroke
outline of every curve), called from the axis range change. One new set of
data extents changed the axes up to eight times (min and max of both axes,
each pair twice: the minimum and the maximum of the data arrived separately),
and each change made QtCharts rebuild every curve. The extents now arrive
together and an axis value is set only when it differs. Only the view: no
level is changed."""
from tests.test_v2215_window import _WINDOW, _child

_COUNT = _WINDOW + r'''
def jsc(code):          # in the context of Graph.qml (its ids are visible), as test_graph_view_stays_inside_data
    ctrl = named('graphViewController')[0]
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(ctrl), ctrl, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value

def counts(extents):
    return json.loads(jsc("""JSON.stringify((function() {
        var nx = 0, ny = 0;
        var fx = function() { nx++ }, fy = function() { ny++ };
        viewController.axisX.rangeChanged.connect(fx);
        viewController.axisY.rangeChanged.connect(fy);
        viewController.setDataExtents(%s);
        viewController.axisX.rangeChanged.disconnect(fx);
        viewController.axisY.rangeChanged.disconnect(fy);
        return [nx, ny, viewController.axisX.min, viewController.axisX.max, viewController.axisY.min, viewController.axisY.max];
    })())""" % extents))

# a scan start: the first extents move both ends of both axes
r = counts('Qt.point(470, -120), Qt.point(800, -70)')
assert r[0] == 1 and r[1] == 1, r
assert (r[2], r[3], r[4], r[5]) == (470, 800, -120, -70), r
# only the top of the level axis moves: still one change
r = counts('Qt.point(470, -120), Qt.point(800, -50)')
assert r[0] == 0 and r[1] == 1, r
assert (r[4], r[5]) == (-120, -50), r
# both ends of the level axis
r = counts('Qt.point(470, -140), Qt.point(800, -30)')
assert r[0] == 0 and r[1] == 1, r
assert (r[4], r[5]) == (-140, -30), r
print('child ok', flush=True)
'''


def test_each_axis_changes_its_range_once(tmpdir):
    _child(_COUNT, tmpdir)
