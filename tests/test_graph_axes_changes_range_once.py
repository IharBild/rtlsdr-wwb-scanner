"""Freeze while scanning (owner, 16.12.2026, py-spy of the GUI thread).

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

# the first extents, then a scan growing the level range, then the same again
r = counts('Qt.point(470, -120), Qt.point(800, -70)')
assert r[0] <= 2 and r[1] <= 2, r      # was [6, 2]
assert (r[2], r[3], r[4], r[5]) == (470, 800, -120, -70), r
r = counts('Qt.point(470, -120), Qt.point(800, -60)')      # only the top moved
assert r[0] == 0 and r[1] == 1, r
assert (r[4], r[5]) == (-120, -60), r
r = counts('Qt.point(470, -120), Qt.point(800, -60)')      # nothing moved
assert r[0] == 0 and r[1] == 0, r
# a scan moves the bottom of the level axis by hundredths of a dB with every tile (simulator, 16.12.2026:
# about two range changes per tile, each one rebuilding every curve) - a few pixels of the plot at most
r = counts('Qt.point(470, -120.2), Qt.point(800, -59.8)')      # 0.3 % of the span
assert r[0] == 0 and r[1] == 0, r
assert (r[4], r[5]) == (-120, -60), r                  # the axis stays where it is
r = counts('Qt.point(470, -125), Qt.point(800, -55)')      # both ends of the level axis
assert r[0] == 0 and r[1] <= 2, r
assert (r[4], r[5]) == (-125, -55), r
print('child ok', flush=True)
'''


def test_new_data_extents_change_each_axis_range_once(tmpdir):
    _child(_COUNT, tmpdir)
