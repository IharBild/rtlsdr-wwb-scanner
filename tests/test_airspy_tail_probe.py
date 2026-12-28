"""tools/airspy_tail_probe.py tells the samples of the frequency that was left
from the new ones by the shape of the spectrum, and from a burst in the air."""
import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import airspy_tail_probe as probe     # noqa: E402

B = probe.BLOCK


def air(kind, blocks, seed=0, level=1.):
    """Noise with carriers at places of their own for 'a' and 'b'; 'burst' has others."""
    rng = np.random.RandomState(seed)
    n = blocks * B
    x = (rng.randn(n) + 1j * rng.randn(n)) * 0.01
    t = np.arange(n)
    for f in {'a': (0.11, 0.27), 'b': (-0.31, -0.07), 'burst': (0.43, -0.45), 'flat': ()}[kind]:
        x += 0.08 * level * np.exp(2j * np.pi * f * t)
    return x


@pytest.fixture
def clf():
    return probe.Classifier(air('a', 256, 1), air('b', 256, 2))


@pytest.mark.parametrize('tail', [0, 8, 16, 72, 200])
def test_length_of_the_old_tail(clf, tail):
    x = np.concatenate([air('a', tail, 3)[:tail * B], air('b', 256 - tail, 4)])
    got = clf.look(x)
    assert abs(got.tail - tail * B) <= B and got.other == 0


def test_a_burst_late_in_the_read_is_not_a_tail(clf):
    x = np.concatenate([air('a', 16, 3), air('b', 100, 4), air('burst', 6, 5, 4.), air('b', 100, 6)])
    got = clf.look(x)
    assert abs(got.tail - 16 * B) <= B and got.other >= 4


@pytest.mark.parametrize('tail', [0, 16])
def test_neither_right_after_is_the_tuner_settling(clf, tail):
    parts = [air('a', tail, 3)[:tail * B], air('burst', 5, 5, 4.), air('b', 150, 6)]
    assert clf.look(np.concatenate(parts)).tail == (tail + 5) * B


def test_one_stray_block_is_not_a_tail(clf):
    x = np.concatenate([air('b', 100, 4), air('a', 1, 5), air('b', 100, 6)])
    assert clf.look(x).tail == 0


def test_a_tail_that_comes_back_late_is_counted(clf):
    x = np.concatenate([air('b', 100, 4), air('a', 8, 5), air('b', 50, 6)])
    assert clf.look(x).tail == 108 * B


def test_the_level_alone_does_not_matter(clf):
    assert clf.look(np.concatenate([air('b', 50, 4), 3 * air('b', 20, 5), air('b', 50, 6)])).tail == 0


def test_the_same_air_on_both_frequencies_is_refused():
    with pytest.raises(probe.NotConclusive):
        probe.Classifier(air('flat', 256, 1), air('flat', 256, 2))


@pytest.mark.parametrize('stale', [2, 6])
def test_on_the_stand_in_of_libairspy(stale):
    from fake_airspy import FakeAirspyLib

    class Air(object):
        def iq(self, fc, fs, n, seed):
            return air('a' if fc < 120e6 else 'b', -(-n // B), seed)[:n]

    rx = probe.open_raw(FakeAirspyLib(air=Air(), stale=stale))
    try:
        res = probe.direction(rx, 98e6, 150e6, trials=4)
    finally:
        rx.close()
    assert len(res.tails) == 4
    assert max(res.tails) <= (stale + 1) * 65536 + B
    assert max(res.tails) >= (stale - 1) * 65536


def test_late_buffers_are_not_thrown_away_by_the_measurement():
    """The program drops the buffers queued during a pause (C-2); the tool has to see them: on a slow computer
    every buffer is late and no old sample was left to measure (CI, macOS Intel, 28.12.2026)."""
    from fake_airspy import FakeAirspyLib
    rx = probe.open_raw(FakeAirspyLib())
    try:
        assert rx.late_after == float('inf')
    finally:
        rx.close()


def test_recommendation_is_the_longest_tail_and_a_buffer_on_top():
    assert probe.recommended([0, 65536, 115000]) == 3
    assert probe.recommended([0, 0]) == 1
    assert probe.recommended([700000]) == 12
