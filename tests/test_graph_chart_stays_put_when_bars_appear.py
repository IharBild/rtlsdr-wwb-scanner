"""Freeze at the start and the end of a scan (owner, 16.12.2026: "fixed chart height"): the progress bar and
the verdict bar pushed the chart down and made it smaller, and QtCharts then rebuilt and redrew every curve
at the new size (lab: -25 % of the pause when the chart kept its place). The chart now keeps its place and
size; the bars appear in the band reserved above it."""
from tests.test_v2215_window import _WINDOW, _child

_CODE = _WINDOW + r'''
def jsc(code):          # in the context of Graph.qml (its ids are visible)
    ctrl = named('graphViewController')[0]
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(ctrl), ctrl, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value

def box():
    return json.loads(jsc("JSON.stringify((function(){ var r = chart.mapToItem(root, 0, 0); return [r.x, r.y, chart.width, chart.height]; })())"))

before = box()
jsc("root.scanRunning = true")
pump(0.3)
running = box()
jsc("root.scanRunning = false")
pump(0.3)
after = box()
assert before == running == after, (before, running, after)
print('child ok', flush=True)
'''


def test_chart_keeps_its_place_and_size_when_the_progress_bar_appears(tmpdir):
    _child(_CODE, tmpdir)
