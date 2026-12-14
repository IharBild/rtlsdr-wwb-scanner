"""The owner's window did not redraw for a while during a scan (14.12.2026) and nothing in the log said where.
StallWatch logs, from its own thread, that the GUI thread did not answer, with the line it is stuck in."""
import logging
import time

from wwb_scanner.ui.pyside.qt import QtCore, QApplication


def _blocked_here_for_the_test(seconds):
    time.sleep(seconds)


def _run(app, watch, seconds):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(150, lambda: _blocked_here_for_the_test(seconds))
    QtCore.QTimer.singleShot(int(seconds * 1000) + 600, loop.quit)
    loop.exec()


def test_a_blocked_gui_thread_is_logged_with_its_stack(caplog):
    from wwb_scanner.ui.pyside.stall_watch import StallWatch
    app = QApplication.instance() or QApplication(['t'])
    watch = StallWatch(threshold=0.3, tick_ms=50)
    watch.start()
    with caplog.at_level(logging.WARNING, logger='wwb_scanner.ui.stall'):
        _run(app, watch, 0.9)
    watch.stop()
    text = '\n'.join(r.getMessage() for r in caplog.records)
    assert 'GUI thread did not answer' in text, text
    assert '_blocked_here_for_the_test' in text, text          # where it was stuck
    assert 'answered again' in text, text


def test_a_short_pause_is_not_logged(caplog):
    from wwb_scanner.ui.pyside.stall_watch import StallWatch
    app = QApplication.instance() or QApplication(['t'])
    watch = StallWatch(threshold=0.5, tick_ms=50)
    watch.start()
    with caplog.at_level(logging.WARNING, logger='wwb_scanner.ui.stall'):
        _run(app, watch, 0.15)
    watch.stop()
    assert not [r for r in caplog.records if r.name == 'wwb_scanner.ui.stall']
