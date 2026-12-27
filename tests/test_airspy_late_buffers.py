"""Deep test of 27.12.2026, C-2: after a pause of the program libairspy hands over the buffers it queued
meanwhile. They can hold the previous frequency, so more than the usual three are thrown away."""
import numpy as np
import pytest

from fake_airspy import BUFFER, QUEUED, FakeAirspyLib
from wwb_scanner.receivers.airspy import AirspyReceiver

RATE = 6000000
PERIOD = BUFFER / float(RATE)
OLD, NEW = .5, .1


class Stream(object):
    """A receiver whose buffers arrive when the test says: ``after`` is the time since the buffer before."""

    def __init__(self):
        self.lib = FakeAirspyLib(auto=False)
        self.rx = AirspyReceiver(lib=self.lib)
        self.now = 0.
        self.rx._clock = lambda: self.now
        self.rx.sample_rate = RATE
        self.rx.tune(100e6)
        self.push(OLD, 5)

    def push(self, value, count, after=PERIOD):
        for _ in range(count):
            self.now += after
            self.lib.push(np.full(BUFFER, value, dtype=np.complex64))

    def first_read(self):
        return sorted(set(np.round(self.rx.read(BUFFER).real, 3).tolist()))


@pytest.fixture
def stream():
    s = Stream()
    yield s
    s.rx.close()


def test_in_step_only_the_three_settling_buffers_go(stream):
    stream.rx.tune(200e6)
    stream.push(OLD, 3)
    stream.push(NEW, 1)
    assert stream.first_read() == [NEW]


def test_a_pause_over_the_retune(stream):
    stream.now += .100
    stream.rx.tune(200e6)
    stream.push(OLD, 1)
    stream.push(OLD, QUEUED, after=.001)
    stream.push(NEW, 3)
    assert stream.first_read() == [NEW]


def test_a_pause_seen_just_before_the_retune(stream):
    stream.push(OLD, 1, after=.100)                 # the callback runs again: the rest still waits
    stream.rx.tune(200e6)
    stream.push(OLD, QUEUED, after=.001)
    stream.push(NEW, 3)
    assert stream.first_read() == [NEW]


def test_a_pause_just_after_the_retune(stream):
    stream.rx.tune(200e6)
    stream.push(OLD, 1)
    stream.push(OLD, 1, after=.030)
    stream.push(OLD, QUEUED, after=.001)
    stream.push(NEW, 3)
    assert stream.first_read() == [NEW]


@pytest.mark.parametrize('after', [1.4 * PERIOD, .100])
def test_no_more_is_thrown_away_than_needed(stream, after):
    """A little late is in step; a pause after the settling buffers queued only fresh ones."""
    stream.rx.tune(200e6)
    stream.push(OLD, 3)
    stream.push(NEW, 1, after=after)
    assert stream.first_read() == [NEW]
