"""A USB error while a register of the dongle is written (deep test 27.12.2026, E-4).

librtlsdr goes on without a word: one failed write leaves for example the spectrum inversion off for the
whole scan. scanner-v10 counts the failed writes; the program opens the dongle anew when there are any.
The driver side is in test_dll_v10_bias_tee.py, here the simulator.
"""
import pytest

from wwb_scanner import scan_dll
from wwb_scanner.scanner import sdrwrapper
from sim import FakeRtlSdr
from test_sdrwrapper_open_faults import Dongle, Lib, open_wrapper


class CountingLib(Lib):
    def __init__(self):
        super(CountingLib, self).__init__()

        def writes(dev, n):
            n._obj.value = Dongle.by_dev[dev].write_failures
            return 0

        def i2c(dev, retries, failures):
            retries._obj.value, failures._obj.value = Dongle.by_dev[dev].i2c
            return 0
        self.rtlsdr_get_write_failures = writes
        self.rtlsdr_get_i2c_stats = i2c


class Counted(Dongle):
    """``at_open`` failed writes and ``i2c`` = (retried, failed) tuner transfers when it is opened;
    ``in_set_up`` writes fail while the program sets the sample rate (the driver raises nothing)."""

    def __init__(self, at_open=0, i2c=(0, 0), in_set_up=0, **kwargs):
        self.in_set_up, self.write_failures, self.i2c = in_set_up, 0, i2c
        super(Counted, self).__init__(**kwargs)
        self.write_failures = at_open

    @property
    def sample_rate(self):
        return self._fs

    @sample_rate.setter
    def sample_rate(self, v):
        self.write_failures += self.in_set_up
        self._fs = float(v)


@pytest.fixture
def opens(monkeypatch):
    made = []
    Dongle.by_dev.clear()
    monkeypatch.setattr(sdrwrapper, 'REOPEN_AFTER_FAULT_S', 0.)

    def use(*states):
        def factory(**kwargs):
            made.append(Counted(**states[min(len(made), len(states) - 1)]))
            return made[-1]
        monkeypatch.setattr(sdrwrapper, 'RtlSdr', factory)
        monkeypatch.setitem(scan_dll._cache, 'lib', CountingLib())
        return made
    return use


@pytest.mark.parametrize('fault', [dict(at_open=1), dict(i2c=(3, 1)), dict(in_set_up=1)])
def test_a_dongle_with_a_failed_write_is_opened_anew(opens, fault):
    made = opens(fault, dict())
    w = open_wrapper()
    assert w.open_sdr() is made[1]
    assert len(made) == 2 and not made[0].device_opened and made[1].device_opened
    w.close_sdr()


@pytest.mark.parametrize('fault, opened', [(dict(at_open=1), sdrwrapper.OPEN_ATTEMPTS),
                                           (dict(i2c=(0, 2)), sdrwrapper.OPEN_ATTEMPTS), (dict(in_set_up=1), 2)])
def test_writes_that_keep_failing_are_an_error_and_nothing_is_left_open(opens, fault, opened):
    made = opens(fault)
    w = open_wrapper()
    with pytest.raises(IOError, match='not written'):
        w.open_sdr()
    assert w.sdr is None and len(made) == opened
    assert not any(d.device_opened for d in made)


def test_retried_tuner_transfers_that_got_through_are_no_fault(opens):
    made = opens(dict(i2c=(20, 0)))
    w = open_wrapper()
    assert w.open_sdr() is made[0] and len(made) == 1
    w.close_sdr()
