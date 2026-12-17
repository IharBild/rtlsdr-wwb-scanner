"""Where the window stops answering (14.12.2026).

A timer in the GUI thread sets a heartbeat. A small thread of its own looks at it: when the GUI thread has
not answered for ``threshold`` seconds, the log gets one warning with the stack of the GUI thread (the line
it is stuck in), and one line when it answers again. Nothing else is done, no data is touched.
"""
import logging
import os
import sys
import threading
import time
import traceback

from wwb_scanner.ui.pyside.qt import QtCore

logger = logging.getLogger('wwb_scanner.ui.stall')


class StallWatch(object):
    def __init__(self, threshold=0.5, tick_ms=100, max_reports=30):
        self.threshold = float(threshold)
        self.tick_ms = int(tick_ms)
        self.max_reports = int(max_reports)
        self.reports = 0
        self._beat = time.monotonic()
        self._main_id = threading.get_ident()      # start() runs in the GUI thread
        self._stop = threading.Event()
        self._thread = None
        self._timer = None

    def start(self):
        self._main_id = threading.get_ident()
        self._beat = time.monotonic()
        self._timer = QtCore.QTimer()
        self._timer.setInterval(self.tick_ms)
        self._timer.timeout.connect(self._on_beat)
        self._timer.start()
        self._thread = threading.Thread(target=self._watch, daemon=True, name='wwb-stall-watch')
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._timer is not None:
            self._timer.stop()
        if self._thread is not None:
            self._thread.join(2)

    def _on_beat(self):
        self._beat = time.monotonic()

    def _watch(self):
        reported_at = None
        while not self._stop.wait(self.tick_ms / 2000.):
            late = time.monotonic() - self._beat
            if reported_at is None and late > self.threshold and self.reports < self.max_reports:
                frame = sys._current_frames().get(self._main_id)
                stack = ''.join(traceback.format_stack(frame, limit=12)) if frame is not None else '(no stack)'
                self.reports += 1
                reported_at = self._beat
                logger.warning('GUI thread did not answer for %.1f s, stuck in:\n%s', late, stack.rstrip())
            elif reported_at is not None and self._beat != reported_at:
                logger.warning('GUI thread answered again after a pause of about %.1f s',
                               self._beat - reported_at)
                reported_at = None


class RenderProbe(object):
    """Times the phases of a frame of a Qt Quick window and logs the slow ones (14.12.2026).

    The stack of StallWatch ends in app.exec() when the GUI thread waits inside Qt, so it cannot say why.
    The three phases: synchronisation (the GUI thread is blocked in it), rendering (the render thread),
    swap (the wait for the screen or the GPU). Only a phase longer than ``threshold`` seconds is logged,
    and the graphics API once, when the scene graph starts. The slots run in the render thread and only
    read the clock; nothing is touched."""

    def __init__(self, window, threshold=0.3, max_reports=30):
        self.window = window
        self.threshold = float(threshold)
        self.max_reports = int(max_reports)
        self.reports = 0
        self._t = {}
        direct = QtCore.Qt.ConnectionType.DirectConnection
        window.sceneGraphInitialized.connect(self._on_initialized, direct)
        window.sceneGraphError.connect(self._on_error, direct)
        window.beforeSynchronizing.connect(lambda: self._mark('sync'), direct)
        window.afterSynchronizing.connect(lambda: self._done('sync', 'synchronisation'), direct)
        window.beforeRendering.connect(lambda: self._mark('render'), direct)
        window.afterRendering.connect(self._after_render, direct)
        window.frameSwapped.connect(lambda: self._done('swap', 'swap'), direct)
        self._api_logged = False
        if window.rendererInterface() is not None:      # the scene graph may have started already
            self._on_initialized()

    def _mark(self, key):
        self._t[key] = time.perf_counter()

    def _done(self, key, name):
        start = self._t.pop(key, None)
        if start is None:
            return
        took = time.perf_counter() - start
        if took > self.threshold and self.reports < self.max_reports:
            self.reports += 1
            logger.warning('scene graph %s took %.2f s', name, took)

    def _after_render(self):
        self._done('render', 'rendering')
        self._mark('swap')

    def _on_initialized(self):
        if self._api_logged:
            return
        self._api_logged = True
        try:
            api = self.window.rendererInterface().graphicsApi()
            name = getattr(api, 'name', str(api))
        except Exception as e:      # a diagnostic must not break the window
            name = 'unknown (%s)' % e
        logger.info('graphics API of the window: %s', name)

    def _on_error(self, *args):
        logger.error('scene graph error: %s', args[-1] if args else '')


def render_probe_wanted(environ=None):
    """17.12.2026 (expert review ARCH-1): RenderProbe runs Python code in the render thread of Qt, five
    times a frame, and each call needs the GIL. Under a threaded render loop (the default of Qt 6 with
    Direct3D 11 on Windows) a Python slot there made ``grabWindow()`` and ``app.quit()`` wait for ever in the
    test, and with two busy Python threads (a scan) cost a quarter of the frames. It is for a diagnostic
    run only: set WWB_RENDER_PROBE=1 (Qt's own QSG_RENDER_TIMING=1 needs no Python)."""
    env = os.environ if environ is None else environ
    return str(env.get('WWB_RENDER_PROBE', '')).strip().lower() in ('1', 'true', 'yes', 'on')


class _GraphicsApiLog(QtCore.QObject):
    """Writes the graphics API of the window, in the thread of this object (the GUI thread)."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self._done = False

    @QtCore.Slot()
    def log(self):
        if self._done:
            return
        self._done = True
        try:
            api = self.window.rendererInterface().graphicsApi()
            name = getattr(api, 'name', str(api))
        except Exception as e:      # a diagnostic must not break the window
            name = 'unknown (%s)' % e
        logger.info('graphics API of the window: %s', name)


def log_graphics_api(window):
    """The graphics API of the window into the log, without Python code in the render thread: the scene
    graph signal is delivered as a queued call to a slot of the GUI thread. Returns the object (keep it)."""
    obj = _GraphicsApiLog(window)
    window.sceneGraphInitialized.connect(obj.log, QtCore.Qt.ConnectionType.QueuedConnection)
    try:
        started = window.rendererInterface() is not None
    except Exception:
        started = False
    if started:                     # the scene graph may have started already
        obj.log()
    return obj
