"""The calibration line of the Airspy names its own lines; "spurs" and "outside"
are words of the RTL-SDR calibration (08.12.2026: "0 spurs - 120 outside")."""
import time

from wwb_scanner.scanner import cleanup
from wwb_scanner.ui.pyside.scanner import _floor_info


def profile(meta):
    return {'meta': dict({'created': time.strftime('%Y-%m-%d %H:%M:%S'), 'gain': 15.,
                          'device_key': 'airspy_mini'}, **meta),
            'spurs': [], 'external': [[480.0, 20.0]] * 120, 'floor_ref_db': -131.}


def info(monkeypatch, meta):
    monkeypatch.setattr(cleanup, 'find_profile', lambda *a, **k: (profile(meta), ''))
    return _floor_info(cleanup, 15., 6000000)


def test_own_lines_are_counted(monkeypatch):
    got = info(monkeypatch, {'own_lines_cal': [[504.0, [-106.0]]] * 7})
    assert got['floorState'] == 'ok' and '7 own lines' in got['floorText']
    for word in ('spurs', 'outside'):
        assert word not in got['floorText'] and word not in got['floorTip']


def test_an_older_calibration_asks_to_be_made_again(monkeypatch):
    got = info(monkeypatch, {})
    assert got['floorState'] == 'warn' and 'calibrate again' in got['floorText']
