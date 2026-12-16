"""The chart draws about one point per pixel of its width, not 15 000 per line.

QtCharts strokes every line on the CPU, with antialiasing (kept on). On a 4K
screen at 200 % a few lines of 15 000 points made every frame take over a
second. Only what is drawn changes: the scan data, the export and the history
keep all points, the strongest point of each group is drawn (peaks stay), and
a hole of the scan is still a hole."""
import os

import numpy as np
import pytest


@pytest.fixture
def g():
    pytest.importorskip('PySide6')
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from wwb_scanner.ui.pyside import graph
    return graph


class FakeModel:
    bulk_series = None

    def set_from_graph_dtype(self, pts):
        raise AssertionError('the points must go straight to the series')


class FakeSeries:
    def __init__(self):
        self.points = []

    def replace(self, pts):
        self.points = [(p.x(), p.y()) for p in pts]


def _graph(g, n, step=0.025, planned_span=None):
    gd = g.SpectrumGraphData()
    a = np.zeros(n, dtype=g.GRAPH_DTYPE)
    a['x'] = 470. + np.arange(n) * step
    a['y'] = -100.
    a['y'][n // 3] = -40.                        # one carrier
    gd.xy_data = a
    gd._decim_span = planned_span or n * step
    gd._decim_k = g.group_size_for(n)
    gd._decim_checked = True
    gd._series = FakeSeries()
    gd._mapper_detached = True
    return gd


def _drawn(gd):
    gd._model = FakeModel()                      # _set_series_from_data returns early without a model
    gd._set_series_from_data()
    return gd._series.points


def test_without_a_known_width_nothing_changes(g):
    gd = _graph(g, 13200)
    assert len(_drawn(gd)) == 13200              # as before: 13 200 <= 15 000


def test_points_follow_the_width_of_the_chart(g):
    gd = _graph(g, 13200)
    gd.set_view(1700, 0., 0.)
    pts = _drawn(gd)
    assert 1000 <= len(pts) <= 1800


def test_peak_survives_the_reduction(g):
    gd = _graph(g, 13200)
    gd.set_view(1700, 0., 0.)
    pts = _drawn(gd)
    assert max(y for _, y in pts) == -40.
    x_peak = 470. + (13200 // 3) * 0.025
    assert [x for x, y in pts if y == -40.] == [x_peak]


def test_data_of_the_scan_is_untouched(g):
    gd = _graph(g, 13200)
    before = gd.xy_data.copy()
    gd.set_view(1700, 0., 0.)
    _drawn(gd)
    assert gd.xy_data.size == 13200 and np.array_equal(gd.xy_data, before)


def test_zoom_brings_the_detail_back(g):
    gd = _graph(g, 13200)
    gd.set_view(1700, 0., 0.)
    whole = len(_drawn(gd))
    gd.set_view(1700, 500., 505.)                # 5 MHz = 200 points
    zoomed = _drawn(gd)
    xs = [x for x, _ in zoomed if x > -1]
    assert min(xs) < 500. and max(xs) > 505.     # the view and a margin are there
    assert len(zoomed) < whole                   # only the view, not the whole scan
    inside = [x for x in xs if 500. <= x <= 505.]
    assert len(inside) in (200, 201)                  # every point of the view


def test_a_hole_stays_a_hole(g):
    gd = _graph(g, 13200)
    x = gd.xy_data['x']
    keep = (x < 520.) | (x > 530.)               # nothing measured in 520-530 MHz
    gd.xy_data = gd.xy_data[keep]
    gd.set_view(1700, 0., 0.)
    pts = _drawn(gd)
    assert any(y < -200 for _, y in pts)


def test_groups_do_not_move_while_the_scan_grows(g):
    """Same planned scan, more data: the points drawn so far stay the same."""
    gd = _graph(g, 13200)
    gd.set_view(1700, 0., 0.)
    full = _drawn(gd)
    part = _graph(g, 13200)
    part.set_view(1700, 0., 0.)
    part.xy_data = part.xy_data[:6600]
    half = _drawn(part)
    assert half[:len(half) - 2] == full[:len(half) - 2]


def test_tiny_width_still_gives_a_usable_line(g):
    gd = _graph(g, 13200)
    gd.set_view(50, 0., 0.)
    assert len(_drawn(gd)) >= 500
