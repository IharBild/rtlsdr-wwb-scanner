"""V23 stage 8: process one tile while the next one is received.

One worker thread takes the received tiles in order and calls their
``process_samples``; the scan thread goes on to the next tile. At most DEPTH
tiles are accepted at a time (one in work, one waiting), so the memory does
not grow when the computer is slower than the receiver. The order of the
tiles and every number are the same as without the worker.

The dongle is used by the scan thread only.
"""
import queue
import threading

import logging
logger = logging.getLogger(__name__)


class TilePipeline(object):
    DEPTH = 2
    THREAD_NAME = 'wwb-tile-processing'
    WAIT_S = 0.5          # how often a waiting submit looks at the worker

    def __init__(self, on_error):
        """``on_error(tile, exception)`` is called in the worker thread when
        the processing of a tile fails; the tiles behind it are still done."""
        self.on_error = on_error
        self._queue = queue.Queue()
        self._slots = threading.Semaphore(self.DEPTH)
        self._thread = threading.Thread(target=self._run, daemon=True, name=self.THREAD_NAME)
        self._thread.start()

    def submit(self, tile):
        """Hand a received tile over; waits while DEPTH tiles are pending."""
        while not self._slots.acquire(timeout=self.WAIT_S):
            if not self._thread.is_alive():
                raise RuntimeError('the thread that processes the tiles has ended')
        self._queue.put(tile)

    def drain(self):
        """Wait until every accepted tile is processed."""
        q = self._queue
        with q.all_tasks_done:
            while q.unfinished_tasks:
                if not self._thread.is_alive():
                    raise RuntimeError('the thread that processes the tiles has ended')
                q.all_tasks_done.wait(self.WAIT_S)

    def close(self):
        """Process what was accepted, then end the worker."""
        if self._thread.is_alive():
            self._queue.put(None)
            self._thread.join()

    def _run(self):
        while True:
            tile = self._queue.get()
            if tile is None:
                self._queue.task_done()
                return
            try:
                tile.process_samples(deferred=True)
            except BaseException as exc:      # the worker must never die: submit would wait for it
                try:
                    self.on_error(tile, exc)
                except Exception:
                    logger.exception('reporting a processing error failed')
            finally:
                tile.complete.set()
                self._slots.release()
                self._queue.task_done()
