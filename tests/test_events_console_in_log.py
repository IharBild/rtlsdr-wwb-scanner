"""V23.4 (expert review ARCH-3): the console lines of the core (dongle model, I2C repeats, export) were only printed;
they are in wwb_scanner.log now, with the time. The line for every tile stays out of the log (thousands per scan)."""
import logging

from wwb_scanner import events


def _records(caplog, text):
    with caplog.at_level(logging.DEBUG, logger='wwb_scanner.console'):
        events.console(text)
    return [r for r in caplog.records if r.name == 'wwb_scanner.console']


def test_a_console_line_is_logged(caplog, capsys):
    got = _records(caplog, 'export done: a.csv, 120 bytes')
    assert len(got) == 1 and got[0].levelno == logging.INFO and 'export done: a.csv' in got[0].getMessage()
    assert 'export done: a.csv' in capsys.readouterr().out          # and printed as before


def test_the_line_of_each_tile_is_only_debug(caplog):
    got = _records(caplog, 'scan tile 3/80 at 470.000 MHz')
    assert [r.levelno for r in got] == [logging.DEBUG]


def test_a_console_line_does_not_reach_the_status_line(caplog):
    seen = []
    token = events.bus.subscribe(seen.append, kinds=('status',))
    try:
        events.install_log_bridge()
        events.console('a line for the log only')
    finally:
        events.bus.unsubscribe(token)
    assert not [e for e in seen if 'a line for the log only' in e['text']]
