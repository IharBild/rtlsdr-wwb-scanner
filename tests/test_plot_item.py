"""The graph without Qt Charts (30.12.2026: that module is GPL v3, this program GPL v2): plot_item.py and
PlotView.qml."""
import os
import re

import numpy as np
import pytest

from tests.test_v2215_window import _WINDOW, _child

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def plot():
    pytest.importorskip('PySide6')
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from wwb_scanner.ui.pyside import plot_item
    return plot_item


def test_no_module_of_qt_that_is_only_gpl3():
    """Qt Charts, Qt Graphs and the others below: GPL v3 or commercial (doc.qt.io/qt-6/licensing.html)."""
    only_gpl3 = ('QtCharts', 'QtGraphs', 'QtDataVisualization', 'QtQuick3D', 'QtQuick.Timeline',
                 'QtQuick.VirtualKeyboard', 'QtNetworkAuth', 'QtHttpServer', 'QtQuick3DPhysics')
    found = []
    for folder, _, names in os.walk(os.path.join(ROOT, 'wwb_scanner')):
        for name in names:
            if name.endswith(('.py', '.qml')):
                with open(os.path.join(folder, name), encoding='utf-8') as f:
                    for line in f:
                        m = re.match(r'\s*(?:import|from)\s+(.*)', line)
                        if m and any(re.search(r'\b%s\b' % re.escape(q), m.group(1)) for q in only_gpl3):
                            found.append((name, line.strip()))
    assert not found


# ------------------------------------------------------------------- ticks

def test_ticks_are_round_numbers_inside_the_range(plot):
    assert [v for v, _ in plot.ticks(470, 800, 50)] == [500, 550, 600, 650, 700, 750, 800]
    got = plot.ticks(-120, -100, 10, 1)
    assert got == [(-120, False), (-115, True), (-110, False), (-105, True), (-100, False)]


@pytest.mark.parametrize('case', [(0, 1700, .01), (5, 5, 1), (0, 1, 0), (0, float('nan'), 1), (1, 0, 1)])
def test_no_ticks_for_a_range_that_does_not_fit_the_interval(plot, case):
    assert plot.ticks(*case) == []


def test_the_texts_of_the_ticks(plot):
    axis = plot.PlotAxis()
    axis.setRange(-1, 1)
    axis.tickInterval = .5
    axis.labelFormat = '%.1f'
    assert [t['text'] for t in axis.ticks] == ['-1.0', '-0.5', '0.0', '0.5', '1.0']
    axis.labelFormat = '%.0f'
    axis.setRange(-.2, .2)
    assert [t['text'] for t in axis.ticks] == ['0']                 # not "-0"


def test_an_axis_changes_once_and_never_upside_down(plot):
    axis = plot.PlotAxis()
    seen = []
    axis.rangeChanged.connect(lambda: seen.append((axis.min, axis.max)))
    axis.setRange(470, 800)
    axis.setRange(470, 800)
    axis.setRange(800, 470)
    axis.setRange(float('nan'), 5)
    assert seen == [(470, 800)]
    axis.min = 900
    assert (axis.min, axis.max) == (900, 900)
    axis.max = 100
    assert (axis.min, axis.max) == (100, 100)


# ------------------------------------------------------------------ curves

def test_a_point_is_painted_where_its_frequency_and_level_are(plot):
    from wwb_scanner.ui.pyside.qt import QtGui
    x = np.linspace(470, 480, 401)
    y = np.full(401, -100.)
    y[200] = -40.                                   # 475 MHz
    px, py = plot.curve_pixels(x, y, (470, 480), (-120, -20), 1000, 500)
    assert px[200] == pytest.approx(500) and py[200] == pytest.approx(100) and py[0] == pytest.approx(400)
    image, left, top = plot.paint_curve(px, py, 1000, 500, 2., QtGui.QColor('#ff0000'))
    assert left == 0 and 96 <= top <= 100 and image.width() == 1000

    def alpha(at_x, at_y):
        return image.pixelColor(at_x - left, at_y - top).alpha()
    assert alpha(500, 101) > 200 and alpha(100, 400) > 100          # the peak, the floor
    assert alpha(100, 300) == alpha(470, 101) == 0                  # nothing where nothing was measured


def test_only_the_view_and_one_point_beyond_it_is_painted(plot):
    x = np.arange(0., 100.)
    px, _ = plot.curve_pixels(x, x, (40.5, 50.5), (0, 100), 100, 100)
    assert px.size == 12 and px[0] < 0 and px[-1] > 100


def test_a_gap_is_never_bridged(plot):
    """Points without a level split the line; a gap marked with GAP_Y leaves the plot."""
    from wwb_scanner.ui.pyside.qt import QtGui
    x = np.arange(0., 100.)
    for hole in (np.nan, -300.):
        y = np.full(100, 50.)
        y[40:60] = hole
        px, py = plot.curve_pixels(x, y, (0, 99), (0, 100), 990, 100)
        image, left, top = plot.paint_curve(px, py, 990, 100, 2., QtGui.QColor('#ffffff'))
        row = [image.pixelColor(k - left, 50 - top).alpha() for k in range(420, 580)]
        assert not any(row), hole


def test_nothing_to_paint(plot):
    from wwb_scanner.ui.pyside.qt import QtGui
    white = QtGui.QColor('#ffffff')
    for x, y in (([], []), ([1.], [np.nan]), ([1., 2.], [500., 500.])):
        px, py = plot.curve_pixels(x, y, (0, 10), (0, 100), 100, 100)
        assert plot.paint_curve(px, py, 100, 100, 2., white)[0] is None
    px, py = plot.curve_pixels([5.], [50.], (0, 10), (0, 100), 100, 100)
    assert plot.paint_curve(px, py, 100, 100, 2., white)[0] is not None           # one point is a dot


def _series(plot, x, y):
    s = plot.PlotSeries()
    s.axisX, s.axisY = plot.PlotAxis(s), plot.PlotAxis(s)
    s.axisX.setRange(0, 10)
    s.axisY.setRange(0, 100)
    s.plotWidth, s.plotHeight = 200., 100.
    pts = np.zeros(len(x), dtype=[('x', float), ('y', float)])
    pts['x'], pts['y'] = x, y
    s.replace(pts)
    return s


def test_a_series_has_an_image_while_it_is_visible(plot):
    s = _series(plot, [0, 5, 10], [50, 60, 50])
    s.pixelRatio = 2.
    s.paint_now()
    first = s.source
    assert first.startswith('image://wwbplot/') and s.count == 3
    assert plot._images[s._id].width() == 400 and s.imageRect.width() == 200       # sharp at 200 %
    s.paint_now()
    assert s.source != first                        # the window asks for the new image
    s.visible = False
    s.paint_now()
    assert s.source == '' and s._id not in plot._images


def test_a_weak_line_is_painted_in_full_and_shown_weaker(plot):
    from wwb_scanner.ui.pyside.qt import QtGui
    s = _series(plot, [0, 10], [50, 50])
    c = QtGui.QColor('#ff0000')
    c.setAlphaF(.6)
    s.color = c
    s.paint_now()
    assert s.strength == pytest.approx(.6, abs=.01)
    image = plot._images[s._id]
    assert max(image.pixelColor(100, k).alpha() for k in range(image.height())) == 255


def test_the_distance_of_a_click_from_a_curve(plot):
    s = _series(plot, [0, 5, 10], [50, 50, 50])
    assert s.distanceTo(60, 53) == pytest.approx(3)
    s.visible = False
    assert s.distanceTo(60, 50) == -1


# --------------------------------------------------------------- the window

_CODE = _WINDOW + r'''
def jsc(code):          # in the context of Graph.qml (its ids are visible)
    ctrl = named('graphViewController')[0]
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(ctrl), ctrl, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value

def load(name, level):
    with open(name, 'w') as f:
        f.write(''.join('%.3f,%.1f\n' % (470 + 0.025 * i, level - i % 7) for i in range(400)))
    js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath(name)).toString()))
    pump(1.2)

load('a.csv', -100); load('b.csv', -60)
# a place on the screen and its value are the same both ways
there = json.loads(jsc("""JSON.stringify((function() {
    var at = chart.mapToPosition(Qt.point(473, -80)), v = chart.mapToValue(at);
    return [v.x, v.y, at.x, at.y, chart.plotArea.x, chart.plotArea.y, chart.plotArea.width, chart.plotArea.height];
})())"""))
assert abs(there[0] - 473) < 1e-6 and abs(there[1] + 80) < 1e-6, there
assert there[4] < there[2] < there[4] + there[6] and there[5] < there[3] < there[5] + there[7], there
def curve_items():
    return [i for i in below(win.contentItem()) if i.objectName() == 'curve']

curves = curve_items()
assert len(curves) == 2 and all(c.property('width') > 50 for c in curves)

# a click on the weaker line selects its scan
from PySide6.QtTest import QTest
assert js('activeSpectrum.name') == 'b.csv', js('activeSpectrum.name')
at = json.loads(jsc("""JSON.stringify((function() {
    var p = activeSpectrum.get_nearest_by_x(0), g = root.spectrumGraphs[0], v = g.get_nearest_by_x(475);
    var at = chart.mapToPosition(v), q = chart.mapToItem(null, at.x, at.y); return [q.x, q.y];
})())"""))
QTest.mouseClick(win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, QtCore.QPoint(round(at[0]), round(at[1])))
pump(0.5)
assert js('activeSpectrum.name') == 'a.csv', js('activeSpectrum.name')

# a scan taken off the graph takes its curve along
jsc('root.removeSpectrum(root.activeSpectrum)')
pump(0.5)
assert len(curve_items()) == 1 and jsc('chart.seriesList.length') == 1
print('child ok', flush=True)
'''


def test_the_curves_in_the_window(tmpdir):
    _child(_CODE, tmpdir)
