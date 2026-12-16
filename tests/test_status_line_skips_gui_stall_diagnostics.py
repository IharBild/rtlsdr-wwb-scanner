"""Owner, 16.12.2026: "GUI thread answered again after a pause of about 0.6 s" stood in the status line of the
window in place of the real messages. The stall watch writes to the log (file and console) for the one
who looks for freezes; the status line of the window keeps the messages meant for the user."""
import logging

from wwb_scanner import events


def _status_texts(logger_name, level, text):
    got = []

    def on_status(event):
        got.append(event.get('text'))

    bridge = events.StatusBridge(logging.INFO)
    token = events.bus.subscribe(on_status, kinds=('status',))
    try:
        record = logging.LogRecord(logger_name, level, __file__, 1, text, None, None)
        bridge.emit(record)
    finally:
        events.bus.unsubscribe(token)
    return got


def test_gui_stall_warnings_do_not_reach_the_status_line():
    assert _status_texts('wwb_scanner.ui.stall', logging.WARNING,
                         'GUI thread answered again after a pause of about 0.6 s') == []


def test_other_warnings_still_reach_the_status_line():
    assert _status_texts('wwb_scanner.scanner.sample_processing', logging.WARNING,
                         'Overload: 3 tile(s)') == ['Overload: 3 tile(s)']


def test_errors_of_the_stall_logger_still_reach_the_status_line():
    assert _status_texts('wwb_scanner.ui.stall', logging.ERROR, 'scene graph error: x') == ['scene graph error: x']
