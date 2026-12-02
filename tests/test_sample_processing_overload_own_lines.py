"""V23.1: the overload warning names the zones of the dongle's own lines apart.

User's PC 02.12.2026: every scan, with antenna, with the open input and with a
50 ohm terminator, said "Overload ... at 0.5-1.4, 27.5-29.3 MHz, up to 74 %
clipped: lower the gain or move the antenna away from transmitters". Those zones
hold the own lines of the dongle (28.8 MHz and others, known from the floor
calibration); the advice fits none of them, and the warning always burning hid
the zones that really were overloaded (FM, TV, LTE).

Decision (owner, 02.12.2026): the zones with own lines are named apart and get
no advice about the antenna; they are not hidden (the data and the marks of the
graph stay as they were; a strong real signal in the same tile cannot be told
apart and the text says so)."""
import logging

import pytest

import sim
from wwb_scanner.scanner import cleanup
from wwb_scanner.scanner import sample_processing as sp

ADVICE = 'move the antenna away'
# the simulator clips three tiles around a strong tone (0.5, 1.3 and 2.05 MHz), the dongle
# one tile: two lines keep every clipped tile of the 0.9 MHz tone inside the kept part
OWN = [0.9, 1.9]


def _records(caplog):
    return [(r.levelno, r.getMessage()) for r in caplog.records
            if r.name.startswith('wwb_scanner.scanner.sample_processing')]


def _scan(monkeypatch, tmpdir, caplog, lines, start, end, tones):
    air = sim.Air(noise=0.01)
    for f in tones:
        air.tone(f * 1e6, 1.5)                                # clips the 8-bit ADC
    monkeypatch.setattr(sp.SampleCollection, '_own_lines_mhz', lambda self: list(lines))
    caplog.set_level(logging.INFO)
    sc, sdr, _ = sim.run_scan(monkeypatch, tmpdir, start, end, sdr_kwargs={'air': air},
                              auto_gain=False)
    return sc.sample_collection


def test_without_known_lines_the_text_is_as_before(monkeypatch, tmpdir, caplog):
    coll = _scan(monkeypatch, tmpdir, caplog, [], 0.5, 2.0, [0.9])
    msgs = [m for l, m in _records(caplog) if m.startswith('Overload (signal too strong')]
    assert msgs and msgs[0].endswith('lower the gain or move the antenna away from transmitters')
    assert not [m for l, m in _records(caplog) if 'own lines' in m]
    assert coll.overload


def test_zone_of_an_own_line_gets_no_antenna_advice(monkeypatch, tmpdir, caplog):
    coll = _scan(monkeypatch, tmpdir, caplog, OWN, 0.5, 2.0, [0.9])
    recs = _records(caplog)
    assert coll.overload                                   # the data and the marks stay
    assert not [m for l, m in recs if l >= logging.WARNING and ADVICE in m], recs
    own = [(l, m) for l, m in recs if 'own lines of the dongle' in m]
    assert own and own[0][0] == logging.INFO, recs
    assert 'MHz' in own[0][1] and 'real signal' in own[0][1], own


def test_zones_apart_when_both_kinds_clip(monkeypatch, tmpdir, caplog):
    coll = _scan(monkeypatch, tmpdir, caplog, OWN, 0.5, 6.0, [0.9, 5.0])
    recs = _records(caplog)
    warn = [m for l, m in recs if l >= logging.WARNING and 'Overload' in m]
    own = [m for l, m in recs if 'own lines of the dongle' in m]
    assert warn and ADVICE in warn[0], recs
    assert own, recs
    # the warning names the zone around 5.0 MHz and not the zone of the own lines
    assert 'at 3.4-6.0 MHz,' in warn[0], warn
    assert '0.5-' not in warn[0], warn
    assert 'at 0.5-3.0 MHz' in own[0], own
    # nothing was dropped from the data
    assert any(lo < 0.9 < hi for lo, hi, r in coll.overload)
    assert any(lo < 5.0 < hi for lo, hi, r in coll.overload)


def test_own_lines_come_from_the_calibration(monkeypatch):
    prof = {'hf_lines': [[8.35, 27.0], [28.8, 52.0]], 'spurs': [[86.4, 9.0]]}
    seen = []

    def fake(gain, sample_rate, period_bins=None):
        seen.append((gain, sample_rate))
        return prof, ''
    monkeypatch.setattr(cleanup, 'find_profile', fake)

    class Scanner:
        gain = 49.6
        sample_rate = 2.4e6
    coll = object.__new__(sp.SampleCollection)
    coll.scanner = Scanner()
    assert coll._own_lines_mhz() == [8.35, 28.8]           # below 31 MHz only
    assert seen == [(49.6, 2.4e6)]


def test_no_calibration_no_lines(monkeypatch):
    monkeypatch.setattr(cleanup, 'find_profile', lambda *a, **k: (None, 'no calibration'))

    class Scanner:
        gain = 33.8
        sample_rate = 2.4e6
    coll = object.__new__(sp.SampleCollection)
    coll.scanner = Scanner()
    assert coll._own_lines_mhz() == []
    coll.scanner = None                                    # a scan without settings
    assert coll._own_lines_mhz() == []
