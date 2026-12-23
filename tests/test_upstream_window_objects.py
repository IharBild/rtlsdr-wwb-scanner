"""Objects behind the window that only the smoke tests of the whole window touched
(mutation testing, 22.12.2026)."""
import numpy as np
import pytest

QtCore = pytest.importorskip('PySide6.QtCore')
from PySide6 import QtGui      # noqa: E402

from wwb_scanner.scan_objects.spectrum import Spectrum      # noqa: E402
from wwb_scanner.ui.pyside import graph      # noqa: E402
from wwb_scanner.ui.pyside.utils import IntervalTimer, QObjectThread      # noqa: E402


@pytest.fixture
def app():
    return QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])


def run_until(done, ms=3000):
    """Runs the event loop until ``done()``; False when that takes longer than ``ms``."""
    loop, poll, limit = QtCore.QEventLoop(), QtCore.QTimer(), QtCore.QTimer()
    poll.timeout.connect(lambda: loop.quit() if done() else None)
    limit.setSingleShot(True)
    limit.timeout.connect(loop.quit)
    poll.start(2)
    limit.start(ms)
    loop.exec()
    return bool(done())


def scan(name='hall'):
    sp = Spectrum(name=name)
    sp.add_sample_set(frequency=np.array([470., 470.025, 470.05]), dbFS=np.array([-90., -80., -70.]))
    return sp


@pytest.mark.parametrize('f, nearest', [
    (100., 470.), (470., 470.), (470.012, 470.), (470.013, 470.025), (470.025, 470.025),
    (470.05, 470.05), (900., 470.05)],
    ids=['far below', 'first', 'before the middle', 'after the middle', 'on a point', 'last', 'far above'])
def test_the_point_under_the_cursor(app, f, nearest):
    data = graph.SpectrumGraphData()
    data.spectrum = scan()
    p = data.get_nearest_by_x(f)
    level = {470.: -90., 470.025: -80., 470.05: -70.}[nearest]
    assert p.x() == nearest and p.y() == pytest.approx(level)


def test_no_point_under_the_cursor_of_an_empty_curve(app):
    assert graph.SpectrumGraphData().get_nearest_by_x(470.) == QtCore.QPointF(-1, -1)


@pytest.mark.parametrize('name, shown', [
    ('C:/Users/me/scans/hall 1.sdb2', 'hall 1.sdb2'),       # WWB and our files keep the path as the name
    ('C:\\scans\\hall 1.sdb2', 'hall 1.sdb2'),
    ('/home/me/hall 1.sdb2', 'hall 1.sdb2'),
    ('470/536 rehearsal', '470/536 rehearsal'),             # a slash alone is not a path
    ('hall 1', 'hall 1')])
def test_the_list_shows_the_file_name_of_a_scan_called_by_its_path(app, name, shown):
    data = graph.SpectrumGraphData()
    data.spectrum = scan(name)
    assert data.name == shown


def test_the_colour_chosen_in_the_window_is_the_colour_of_the_scan(app):
    """The WWB files take the colour from the scan."""
    data, sp = graph.SpectrumGraphData(), scan()
    data.spectrum = sp
    data.color = QtGui.QColor('#3366ff')
    assert sp.color.to_hex() == '#3366ff'


def test_a_scan_with_a_colour_of_its_own_brings_it_to_the_curve(app):
    sp = scan()
    sp.color.from_list([1., 0., 0., 1.])
    data = graph.SpectrumGraphData()
    data.spectrum = sp
    assert data.color.name() == '#ff0000'


def test_the_axes_cover_the_whole_curve(app):
    data = graph.SpectrumGraphData()
    data.spectrum = scan()
    lo, hi = data.minValue, data.maxValue
    assert (lo.x(), hi.x()) == (470., 470.05)
    assert (lo.y(), hi.y()) == (pytest.approx(-90.), pytest.approx(-70.))


def test_a_new_interval_takes_effect_while_the_timer_runs(app):
    """The live curve is slowed down while it is drawn (adaptive_interval)."""
    timer, ticks = IntervalTimer(interval_ms=60000), []
    timer.trigger.connect(lambda: ticks.append(1))
    timer.start.emit()
    assert timer.active
    timer.interval_ms = 5
    assert run_until(lambda: len(ticks) >= 2), 'still waiting for the old interval of a minute'
    timer.stop.emit()
    seen = len(ticks)
    assert not run_until(lambda: len(ticks) > seen, ms=60), 'ticks after stop'
    assert not timer.active


def test_the_live_curve_asks_for_its_interval_in_seconds(app):
    live = graph.LiveSpectrumGraphData()
    live.update_interval = 0.25
    assert live.update_timer.active and live.update_timer.interval_ms == 250
    live.update_interval = -1               # the scan ended
    assert not live.update_timer.active


def test_a_new_interval_does_not_start_a_stopped_timer(app):
    timer = IntervalTimer(interval_ms=60000)
    timer.interval_ms = 5
    assert not timer.active and timer.interval_ms == 5


def test_an_error_in_the_worker_reaches_the_window_and_the_thread_ends(app):
    boom, got, done = ValueError('boom'), [], []

    def work():
        raise boom
    thread = QObjectThread(target=work)
    thread.error.connect(got.append)
    thread.complete.connect(lambda: done.append(1))
    thread.start()
    # The end of the thread comes through the event loop too (`shutdown` -> QThread.quit in this thread). join() without
    # the loop waited for ever when the loop stopped between `complete` and `shutdown` (CI, macOS Intel, 23.12.2026).
    assert run_until(lambda: got and done and thread._thread.isFinished())
    thread.join()
    assert got == [boom]
