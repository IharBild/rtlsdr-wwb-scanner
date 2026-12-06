"""Audit 04.12.2026, items 4.11 and 4.13 (diagnostics only; nothing a scan does changes).

4.11: when ``gate.quiet`` gives up waiting, the log says how many calls are still inside the
dongle (the dongle then stays open: closing it under a live call stops the whole program).
4.13: the watchdog's warning must reach the log even when the stacks of the threads cannot
be taken (``thread_stacks()`` raising used to drop the whole message)."""
import logging
import threading
import time

from wwb_scanner.receivers import gate
from wwb_scanner.scanner import watchdog


class _Dev(object):
    device_opened = True


def test_quiet_that_gives_up_logs_how_many_calls_are_inside(caplog):
    dev = _Dev()
    inside, release = threading.Event(), threading.Event()

    def hold():
        with gate.call(dev):
            inside.set()
            release.wait(5)
    t = threading.Thread(target=hold, daemon=True)
    t.start()
    assert inside.wait(2)
    try:
        with caplog.at_level(logging.WARNING, logger=gate.logger.name):
            with gate.quiet(dev, wait_s=0.05) as ok:
                assert ok is False
        text = ' '.join(r.getMessage() for r in caplog.records)
        assert '1 call' in text
    finally:
        release.set()
        t.join(2)


def test_quiet_that_succeeds_logs_nothing(caplog):
    dev = _Dev()
    with caplog.at_level(logging.WARNING, logger=gate.logger.name):
        with gate.quiet(dev, wait_s=0.05) as ok:
            assert ok is True
    assert not caplog.records


def test_stall_warning_is_logged_when_the_stacks_cannot_be_taken(monkeypatch, caplog):
    def broken():
        raise RuntimeError('no frames')
    monkeypatch.setattr(watchdog, 'thread_stacks', broken)
    with caplog.at_level(logging.WARNING, logger='wwb_scanner.watchdog'):
        w = watchdog.Watchdog('scan', stall_s=0.05, check_s=0.02).start()
        try:
            time.sleep(0.4)
        finally:
            w.stop()
    text = ' '.join(r.getMessage() for r in caplog.records)
    assert 'has not moved' in text
    assert w.dumps == 1
