"""Where the window stops answering (14.12.2026).

A timer in the GUI thread sets a heartbeat. A small thread of its own looks at it: when the GUI thread has
not answered for ``threshold`` seconds, the log gets one warning with the stack of the GUI thread (the line
it is stuck in), and one line when it answers again. Nothing else is done, no data is touched.
"""
import logging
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
