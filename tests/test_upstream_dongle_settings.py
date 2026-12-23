"""What SdrWrapper does with the settings the dongle rounds, and with a dongle that is already open
(mutation testing, 22.12.2026: neither had a test)."""
import types

import pytest

import sim
from wwb_scanner.scanner import main, sdrwrapper


class Dongle(object):
    """Rounds the sample rate the way a divider does and counts what is written to it."""
    def __init__(self):
        self.written = []
        self._rate, self._gain = 1.0e6, 0.

    @property
    def sample_rate(self):
        return self._rate

    @sample_rate.setter
    def sample_rate(self, v):
        self.written.append(('sample_rate', v))
        self._rate = v - 0.5

    @property
    def gain(self):
        return self._gain

    @gain.setter
    def gain(self, v):
        self.written.append(('gain', v))
        self._gain = 33.8 if v else 7.7     # 0 asks for the automatic gain: it reads back as something else

    freq_correction = 0


def apply(key, value):
    dongle = Dongle()
    scanner = types.SimpleNamespace(**{key: value})
    sdrwrapper.SdrWrapper._apply_value(dongle, scanner, key)
    return dongle, getattr(scanner, key)


def test_the_real_sample_rate_of_the_dongle_goes_back_to_the_settings():
    """The frequency axis is made of the rate in the settings: it must be the one the dongle runs at."""
    dongle, rate = apply('sample_rate', 2.4e6)
    assert dongle.written == [('sample_rate', 2.4e6)]
    assert rate == 2.4e6 - 0.5


def test_the_real_gain_goes_back_but_a_gain_of_0_stays_0():
    assert apply('gain', 34.)[1] == 33.8
    assert apply('gain', 0)[1] == 0


def test_a_rate_the_dongle_has_already_is_not_written_again():
    dongle, rate = apply('sample_rate', 1.0e6)
    assert dongle.written == [] and rate == 1.0e6


@pytest.mark.parametrize('ppm', [0, None])
def test_no_correction_leaves_the_dongle_alone(ppm):
    dongle, value = apply('freq_correction', ppm)
    assert value is ppm and 'freq_correction' not in vars(dongle)


def test_an_open_dongle_is_not_opened_a_second_time(monkeypatch):
    """A second open of the same USB device fails or takes it away from the scan that runs."""
    made = []

    def factory(serial_number=None, device_index=None):
        made.append(sim.FakeRtlSdr())
        return made[-1]
    monkeypatch.setattr(sdrwrapper, 'RtlSdr', factory)
    sc = main.Scanner(config={}, history=None)
    first = sc.sdr_wrapper.open_sdr()
    assert first is made[0]
    assert sc.sdr_wrapper.open_sdr() is first and len(made) == 1
    assert first.device_opened
    sc.sdr_wrapper.close_sdr()
    assert not first.device_opened and sc.sdr is None
    assert sc.sdr_wrapper.open_sdr() is made[1]         # after closing: a new one
    sc.sdr_wrapper.close_sdr()
