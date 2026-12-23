"""Airspy: the stream stopped twice on the PC (08.12.2026), cause not found.
The error says what was seen, and a second stop does not end the scan."""
import logging

import numpy as np

import sim
from fake_airspy import FakeAirspyLib
from profile_scan import home_fixture
from test_sdrwrapper_airspy_scan import run
from wwb_scanner.receivers import airspy
from wwb_scanner.scanner import sample_processing as sp

__all__ = ['home_fixture']


class Stops(FakeAirspyLib):
    """The stream ends by itself right after these tunings."""
    def __init__(self, at, **kw):
        FakeAirspyLib.__init__(self, **kw)
        self.at, self.tunings, self.dead = set(at), 0, False

    def airspy_set_freq(self, device, hz):
        self.tunings += 1
        self.dead = self.tunings in self.at
        return FakeAirspyLib.airspy_set_freq(self, device, hz)

    def airspy_is_streaming(self, device):
        return -1003 if self.dead else FakeAirspyLib.airspy_is_streaming(self, device)


def test_two_stops_in_one_scan_do_not_end_it(monkeypatch, home, caplog):
    monkeypatch.setattr(sp, 'REOPEN_PAUSE_S', 0.01)
    monkeypatch.setattr(airspy, 'RING_SAMPLES', 1)
    lib = Stops((3, 7), air=sim.Air(noise=0.002))
    with caplog.at_level(logging.ERROR):
        sc, backend = run(monkeypatch, lib, hi=500.)
    assert sc.error is None, sc.error
    f, y = sim.spectrum_arrays(sc)
    assert f[-1] >= 499.95 and np.allclose(np.diff(f), 0.025, atol=2e-6)
    assert len(backend.made) == 3
    assert sp.MAX_REOPENS == 1 and sp.MAX_REOPENS_OTHER == 3       # RTL as before
    text = caplog.text
    assert 'stopped sending samples' in text and 'status -1003' in text
    assert 'stream ended' in text and 'transfers' in text and 'MHz' in text


def test_stops_with_good_tiles_between_them_do_not_add_up(monkeypatch, home, caplog):
    """17.12.2026: 4 stops in one scan ended it with the false "unplug and replug" although each
    time the next tile read well. Only stops in a row (no tile measured between) count."""
    monkeypatch.setattr(sp, 'REOPEN_PAUSE_S', 0.01)
    monkeypatch.setattr(airspy, 'RING_SAMPLES', 1)
    lib = Stops((3, 8, 13, 18, 23), air=sim.Air(noise=0.002))
    with caplog.at_level(logging.INFO):
        sc, backend = run(monkeypatch, lib, hi=600.)
    assert sc.error is None, sc.error
    f, y = sim.spectrum_arrays(sc)
    assert f[-1] >= 599.95 and len(backend.made) >= 5 > sp.MAX_REOPENS_OTHER
    assert 'stopping the scan' not in caplog.text


def test_stops_in_a_row_end_the_scan(monkeypatch, home, caplog):
    monkeypatch.setattr(sp, 'REOPEN_PAUSE_S', 0.01)
    monkeypatch.setattr(airspy, 'RING_SAMPLES', 1)
    lib = Stops(set(range(3, 40)), air=sim.Air(noise=0.002))
    with caplog.at_level(logging.ERROR):
        run(monkeypatch, lib, hi=500.)
    assert 'stopping the scan' in caplog.text


def test_the_count_of_reopens_is_in_the_status_line(monkeypatch, home, caplog):
    monkeypatch.setattr(sp, 'REOPEN_PAUSE_S', 0.01)
    monkeypatch.setattr(airspy, 'RING_SAMPLES', 1)
    lib = Stops((3, 7), air=sim.Air(noise=0.002))
    with caplog.at_level(logging.INFO, logger='wwb_scanner.status'):
        run(monkeypatch, lib, hi=500.)
    done = [r.getMessage() for r in caplog.records if r.name == 'wwb_scanner.status' and 'done in' in r.getMessage()]
    assert done and 'USB reopened 2 time(s)' in done[-1]


def test_a_scan_without_stops_has_no_reopen_note(monkeypatch, home, caplog):
    lib = FakeAirspyLib(air=sim.Air(noise=0.002))
    with caplog.at_level(logging.INFO, logger='wwb_scanner.status'):
        run(monkeypatch, lib, hi=500.)
    assert not any('reopened' in r.getMessage() for r in caplog.records)
