"""Deep test of 27.12.2026, C-1: a reading that measured nothing (the tuner did not lock, a dead buffer) is not
"nothing on the air" in Watch and Narrow check, and it does not spoil the later rounds. Failed on 777bb1f."""
import numpy as np
import pytest

import sim
from wwb_scanner import scan_dll
from wwb_scanner.scanner import config, recheck, sdrwrapper

MIC = 600.0125
DEAD = (127 / 127.5 - 1) * (1 + 1j)


class Unlocked(sim.FakeRtlSdr):
    """The driver returns 0, the PLL is not locked: the tuner stays on the old frequency."""
    def _set_center_freq(self, f):
        old = self._fc
        super()._set_center_freq(f)
        self._fc, self.locked = old, False


class Dead(sim.FakeRtlSdr):
    dead_rounds = None          # None: all; a round is two reads (settle, samples)

    def _read_samples(self, n):
        x = super()._read_samples(n)
        turn = (self.calls['read_samples'] - 1) // 2 + 1
        return np.full(n, DEAD) if self.dead_rounds is None or turn in self.dead_rounds else x


@pytest.fixture
def listen(monkeypatch, tmpdir):
    def go(cls, mic=True, rounds=3):
        air = sim.Air(noise=.01)
        if mic:
            air.tone(MIC * 1e6, .1)
        dongle = cls(air=air)
        monkeypatch.setattr(sdrwrapper, 'RtlSdr', lambda **kw: dongle)
        monkeypatch.setitem(scan_dll._cache, 'lib', sim.FakeLockLib())
        monkeypatch.setenv('HOME', str(tmpdir))
        monkeypatch.setenv('USERPROFILE', str(tmpdir))
        base, seen = config.ScanConfig(sim.make_config(599, 602)), []
        if not rounds:
            return recheck.run(base, [dict(f=MIC, why='marker')]), seen
        return recheck.watch(base, [dict(f=MIC, name='mic', why='own')], should_stop=lambda: len(seen) >= rounds,
                             on_pass=lambda rows, n, s: seen.append(rows[0]['verdict'])), seen
    return go


def test_the_helper_hears_the_microphone(listen):
    assert listen(sim.FakeRtlSdr)[1] == ['carrier'] * 3
    assert listen(sim.FakeRtlSdr, rounds=0)[0].rows[0]['verdict'] == 'carrier'


@pytest.mark.parametrize('dongle', [Unlocked, Dead])
@pytest.mark.parametrize('rounds', [0, 3], ids=['narrow check', 'watch'])
def test_a_reading_without_a_measurement_is_not_nothing(listen, dongle, rounds):
    result, seen = listen(dongle, rounds=rounds)
    verdicts = seen + [r['verdict'] for r in result.rows]
    assert result.status == 'error' or (verdicts and 'nothing' not in verdicts), verdicts


def test_one_dead_buffer_does_not_change_the_later_rounds(listen):
    one = type('OneDead', (Dead,), {'dead_rounds': (3,)})
    result, seen = listen(one, mic=False, rounds=6)
    if result.status != 'error':
        assert seen[:2] + seen[3:] == ['nothing'] * 5 and seen[2] != 'nothing', seen
