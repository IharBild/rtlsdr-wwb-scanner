"""Audit 04.12.2026 (4.1, 4.4): receiver close goes through the gate;
SdrWrapper works as a context manager."""
import threading
import time

from wwb_scanner.receivers import gate
from wwb_scanner.receivers.rtlsdr import RtlSdrReceiver
from wwb_scanner.scanner.sdrwrapper import SdrWrapper


class _Dev(object):
    device_opened = True

    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True
        self.device_opened = False


def _rx(dev):
    rx = object.__new__(RtlSdrReceiver)
    rx.dev = dev
    return rx


def test_close_waits_for_running_call():
    dev = _Dev()
    inside = threading.Event()

    def worker():
        with gate.call(dev):
            inside.set()
            time.sleep(0.3)
            assert not dev.closed
    t = threading.Thread(target=worker)
    t.start()
    assert inside.wait(2)
    _rx(dev).close()
    t.join()
    assert dev.closed


def test_close_leaves_dongle_open_when_call_hangs(monkeypatch):
    dev = _Dev()
    monkeypatch.setattr(gate, 'CLOSE_WAIT_S', 0.1)
    release = threading.Event()
    inside = threading.Event()

    def worker():
        with gate.call(dev):
            inside.set()
            release.wait(5)
    t = threading.Thread(target=worker)
    t.start()
    assert inside.wait(2)
    _rx(dev).close()
    assert not dev.closed
    release.set()
    t.join()


def test_sdrwrapper_enter_returns_self(monkeypatch):
    w = SdrWrapper()
    monkeypatch.setattr(w, 'open_sdr', lambda: None)
    monkeypatch.setattr(w, 'close_sdr', lambda: None)
    with w as got:
        assert got is w
