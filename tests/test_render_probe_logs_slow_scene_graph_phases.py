"""14.12.2026: on the owner's PC the window freezes for 7-35 s at the first scan, and the Python stack ends
in app.exec() (inside Qt). RenderProbe says which phase of a frame is slow: the synchronisation (the GUI
thread waits for it), the rendering, or the swap, and which graphics API is used."""
import logging
import time

import pytest

from wwb_scanner.ui.pyside.qt import QtCore, QtQuick, QApplication

QML = 'import QtQuick 2.0\nRectangle { width: 100; height: 80; color: "red" }\n'


def _view(tmp_path):
    qml = tmp_path / 'probe.qml'
    qml.write_text(QML)
    view = QtQuick.QQuickView()
    view.setSource(QtCore.QUrl.fromLocalFile(str(qml)))
    return view


def _pump(seconds):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def test_render_probe_logs_the_graphics_api(tmp_path, caplog):
    from wwb_scanner.ui.pyside.stall_watch import RenderProbe
    app = QApplication.instance() or QApplication(['t'])
    view = _view(tmp_path)
    with caplog.at_level(logging.INFO, logger='wwb_scanner.ui.stall'):
        probe = RenderProbe(view, threshold=0.3)
        view.show()
        _pump(0.8)
    view.close()
    text = '\n'.join(r.getMessage() for r in caplog.records)
    assert 'graphics API' in text, text
    assert probe is not None


def test_render_probe_logs_a_slow_synchronisation(tmp_path, caplog):
    from wwb_scanner.ui.pyside.stall_watch import RenderProbe
    app = QApplication.instance() or QApplication(['t'])
    view = _view(tmp_path)
    probe = RenderProbe(view, threshold=0.3)
    slow = {'done': False}

    def block():
        if not slow['done']:
            slow['done'] = True
            time.sleep(0.5)
    view.beforeSynchronizing.connect(block, QtCore.Qt.ConnectionType.DirectConnection)   # after the probe's own
    with caplog.at_level(logging.INFO, logger='wwb_scanner.ui.stall'):
        view.show()
        _pump(1.2)
    view.close()
    text = '\n'.join(r.getMessage() for r in caplog.records)
    assert 'synchronisation took' in text, text
    assert probe is not None


def test_render_probe_is_quiet_when_frames_are_fast(tmp_path, caplog):
    from wwb_scanner.ui.pyside.stall_watch import RenderProbe
    app = QApplication.instance() or QApplication(['t'])
    view = _view(tmp_path)
    probe = RenderProbe(view, threshold=0.3)
    with caplog.at_level(logging.WARNING, logger='wwb_scanner.ui.stall'):
        view.show()
        _pump(0.6)
    view.close()
    assert not [r for r in caplog.records if 'took' in r.getMessage()]
    assert probe is not None


def test_render_probe_main_run_attaches_it():
    import inspect
    from wwb_scanner.ui.pyside import main as ui_main
    assert 'RenderProbe(win)' in inspect.getsource(ui_main.run)
