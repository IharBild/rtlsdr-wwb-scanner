"""The window side of the driver installation: what is offered, and what is said afterwards."""
import logging
import os

import pytest

pytest.importorskip('PySide6')
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from wwb_scanner import usb_driver as ud                      # noqa: E402
from wwb_scanner.ui.pyside import i18n, usb_driver_qt as uq   # noqa: E402

NEW = [('USB\\VID_0BDA&PID_2838&REV_0100&MI_00', '')]


class FakeRun:
    """The helper: 'working' until the test gives it a code."""
    started = []

    def __init__(self, helper, log):
        self.helper, self.log, self.code = helper, log, None
        FakeRun.started.append(self)

    def poll(self):
        return self.code


@pytest.fixture
def box(monkeypatch, tmp_path):
    FakeRun.started = []
    state = {'devices': list(NEW), 'helper': str(tmp_path / 'wwb_usb_driver.exe')}
    monkeypatch.setattr(ud, 'helper_path', lambda: state['helper'])
    monkeypatch.setattr(ud, 'present_usb_devices', lambda: state['devices'])
    monkeypatch.setattr(ud, 'Run', FakeRun)
    from wwb_scanner import paths
    monkeypatch.setattr(paths, 'logs_dir', lambda create=False: str(tmp_path))
    obj = uq.UsbDriver()
    obj.check()
    return obj, state


def test_offered_only_with_a_helper_and_a_dongle_without_a_driver(box):
    obj, state = box
    assert obj.property('needed')
    state['devices'] = [('USB\\VID_0BDA&PID_2838&REV_0100&MI_00', 'WinUSB')]
    obj.check()
    assert not obj.property('needed')
    state['devices'], state['helper'] = list(NEW), None
    obj.check()
    assert not obj.property('needed')


def test_a_failing_enumeration_offers_nothing(box, monkeypatch):
    obj, _ = box

    def broken():
        raise OSError('setupapi')
    monkeypatch.setattr(ud, 'present_usb_devices', broken)
    obj.check()
    assert not obj.property('needed')


def test_one_run_at_a_time_and_the_window_is_told_when_it_ends(box, caplog):
    obj, state = box
    ends = []
    obj.finished.connect(lambda ok: ends.append(ok))
    obj.install()
    obj.install()                                    # a second click
    assert len(FakeRun.started) == 1 and obj.property('busy')
    assert FakeRun.started[0].log.endswith('usb_driver.log')
    obj._poll()
    assert obj.property('busy') and not ends
    state['devices'] = [('USB\\VID_0BDA&PID_2838&REV_0100&MI_00', 'WinUSB')]
    FakeRun.started[0].code = ud.OK
    with caplog.at_level(logging.INFO, logger='wwb_scanner'):
        obj._poll()
    assert ends == [True] and not obj.property('busy') and not obj.property('needed')
    assert 'is installed' in caplog.text


@pytest.mark.parametrize('code, level, words', [
    (ud.OK, logging.INFO, 'is installed'),
    (ud.ALREADY, logging.INFO, 'already has'),
    (ud.NO_DONGLE, logging.WARNING, 'no RTL-SDR dongle'),
    (ud.CANCELLED, logging.WARNING, 'administrator rights'),
    (ud.NOT_ADMIN, logging.ERROR, 'Zadig'),
    (ud.FAILED, logging.ERROR, 'Zadig'),
    (ud.USAGE, logging.ERROR, 'Zadig'),
    (0xC0000005, logging.ERROR, 'Zadig'),
])
def test_every_end_of_the_helper_is_told(box, caplog, code, level, words):
    obj, _ = box
    obj.install()
    FakeRun.started[0].code = code
    with caplog.at_level(logging.INFO, logger='wwb_scanner'):
        obj._poll()
    record = [r for r in caplog.records if r.name.startswith('wwb_scanner')][-1]
    assert record.levelno == level
    assert words in record.getMessage()


@pytest.mark.parametrize('lang', ['rus', 'pol', 'ukr', 'bel'])
def test_every_message_is_translated(box, caplog, lang):
    obj, _ = box
    for code in (ud.OK, ud.ALREADY, ud.NO_DONGLE, ud.CANCELLED, ud.FAILED):
        obj.install()
        FakeRun.started[-1].code = code
        with caplog.at_level(logging.INFO, logger='wwb_scanner'):
            obj._poll()
        text = [r for r in caplog.records if r.name.startswith('wwb_scanner')][-1].getMessage()
        assert i18n.translate_message(text, lang) != text, (lang, text)
