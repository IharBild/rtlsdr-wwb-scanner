"""V23.2 (owner's decision 07.12.2026, variant 1): the own oscillator of the dongle is
not an overload to measure again.

User's PC 07.12.2026, 50 ohm terminator, scan from 0.5 MHz: the first tile holds the leak of
the upconverter's oscillator at 0 MHz (up to 72 % of the samples clipped). With "Overload:
measure again with less gain" on, that tile was read again with 22 dB less gain, while the
floor calibration (taken without that re-measurement) knew it only clipped: the floor levelling
of 0.5-2.2 MHz raised the tile by 6-10 dB (a hump).

Decision: a tile whose kept part holds 0 MHz is not measured again, in a scan as in the
calibration. It is still named in the report, apart from the real overloads, and its data and
marks stay (a strong real signal in the same tile cannot be told from the leak; the text says so)."""
import logging

import sim
from wwb_scanner.scanner import sample_processing as sp

ADVICE = 'move the antenna away'


def _scan(monkeypatch, tmpdir, caplog, start, end, tones):
    air = sim.Air(noise=0.01)
    for f in tones:
        air.tone(f * 1e6, 1.5)                                     # clips the 8-bit ADC
    caplog.set_level(logging.INFO)
    sc, sdr, _ = sim.run_scan(monkeypatch, tmpdir, start, end,
                              sdr_kwargs={'air': air, 'gain_affects': True}, auto_gain=True)
    assert sc.error is None
    return sc.sample_collection, sdr


def _records(caplog):
    return [(r.levelno, r.getMessage()) for r in caplog.records
            if r.name.startswith('wwb_scanner.scanner.sample_processing')]


def test_tile_with_the_lo_leak_is_not_read_again(monkeypatch, tmpdir, caplog):
    coll, sdr = _scan(monkeypatch, tmpdir, caplog, 0.5, 2.0, [0.0])
    assert coll.overload, 'the simulator must clip the tile of 0 MHz'
    assert len(set(sdr.read_gains)) == 1, 'the tile was read again with less gain: %s' % (
        sorted(set(sdr.read_gains)),)
    assert not getattr(coll, 'remeasured', None)


def test_lo_leak_zone_is_named_apart_without_antenna_advice(monkeypatch, tmpdir, caplog):
    _scan(monkeypatch, tmpdir, caplog, 0.5, 2.0, [0.0])
    recs = _records(caplog)
    assert not [m for l, m in recs if l >= logging.WARNING and ADVICE in m], recs
    own = [(l, m) for l, m in recs if 'own lines of the dongle' in m]
    assert own and own[0][0] == logging.INFO, recs


def test_a_strong_signal_away_from_0_mhz_is_still_read_again(monkeypatch, tmpdir, caplog):
    coll, sdr = _scan(monkeypatch, tmpdir, caplog, 3.0, 6.0, [5.0])
    assert coll.remeasured, 'a real overload must still be measured again'
    assert len(set(sdr.read_gains)) > 1


def test_tile_holds_the_leak_only_when_0_mhz_is_in_its_kept_part():
    class Coll:
        @staticmethod
        def _keep_ratio():
            return 0.375

        @staticmethod
        def _sample_rate():
            return 2.4e6
    tile = object.__new__(sp.SampleSet)
    tile.collection = Coll()
    for center, expected in ((0.5e6, True), (0.9e6, True), (1.0e6, False), (1.3e6, False),
                             (30.0e6, False)):
        tile.center_frequency = center
        assert tile._holds_lo_leak() is expected, center
