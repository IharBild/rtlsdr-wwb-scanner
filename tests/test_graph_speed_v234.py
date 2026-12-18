"""V23.4 (expert review 17.12.2026): GFX-4 the crosshair is two rectangles, not a canvas that is painted on the CPU on
every mouse move (15.5 ms against 0.9 ms at 200 %); GFX-5 the live update follows its measured cost."""
import os

import pytest

from wwb_scanner.ui.pyside import graph as G

QML = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'wwb_scanner', 'ui', 'pyside', 'qml')


def test_the_crosshair_is_not_a_canvas():
    src = open(os.path.join(QML, 'Crosshair.qml'), encoding='utf-8').read()
    assert 'Canvas' not in src and 'getContext' not in src
    assert src.count('Rectangle') >= 2


@pytest.mark.parametrize('base,cost,want', [(0.1, 0.0, 0.1), (0.1, 0.01, 0.1), (0.1, 0.05, 0.2), (0.1, 0.2, 0.8),
                                            (0.1, 5.0, 1.0), (0.5, 0.01, 0.5)])
def test_the_update_interval_follows_the_cost_of_an_update(base, cost, want):
    assert G.adaptive_interval(base, cost) == pytest.approx(want)


def test_a_live_graph_slows_down_when_updates_are_expensive(monkeypatch):
    from wwb_scanner.ui.pyside.qt import QApplication
    QApplication.instance() or QApplication(['t'])
    live = G.LiveSpectrumGraphData.__new__(G.LiveSpectrumGraphData)
    live._update_interval = None
    live._base_interval = 0.1
    seen = []
    monkeypatch.setattr(G.LiveSpectrumGraphData, 'update_interval',
                        property(lambda s: s._update_interval, lambda s, v: seen.append(v) or setattr(s, '_update_interval', v)),
                        raising=False)
    live._update_interval = 0.1
    live._follow_cost(0.3)
    assert seen and seen[-1] > 0.5
    n = len(seen)
    live._follow_cost(0.3)            # the same cost: the timer is not touched again
    assert len(seen) == n
