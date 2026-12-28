"""One USB error while the dongle is opened (deep test 27.12.2026, E-1, E-2, E-3).

librtlsdr does not report it: the open succeeds, but the tuner was not found (the whole scan is then read
without retuning) or a Blog V4 is taken for another R828D dongle (16 MHz crystal: every frequency wrong).
The program looks at both and opens the dongle anew. The library itself was checked on the USB model
(audit), these tests use the simulator.
"""
import ctypes

import pytest

from wwb_scanner import scan_dll, models
from wwb_scanner.scanner import main, sdrwrapper
from sim import FakeRtlSdr, make_config


class Lib(object):
    """The two calls of the library the check needs; the strings are read all right."""
    def __init__(self, product=b'Blog V4'):
        self.product = product
        self.closed = []

        def strings(dev, man, prod, ser):
            man.value, prod.value, ser.value = b'RTLSDRBlog', self.product, b'00000001'
            return 0

        def xtal(dev, rtl, tuner):
            obj = Dongle.by_dev[dev]
            if rtl is not None:
                rtl._obj.value = 28800000
            tuner._obj.value = obj.crystal
            return 0

        def lock(dev, late, unlocks):
            return 1
        self.rtlsdr_get_usb_strings = strings
        self.rtlsdr_get_xtal_freq = xtal
        self.rtlsdr_get_tuner_pll_lock = lock


class Dongle(FakeRtlSdr):
    """A simulated dongle as the driver left it: tuner type and tuner crystal."""
    by_dev = {}

    def __init__(self, tuner=models.TUNER_R828D, crystal=28800000, **kwargs):
        super(Dongle, self).__init__(**kwargs)
        self.tuner, self.crystal = tuner, crystal
        self.dev_p = 1000 + len(Dongle.by_dev)
        Dongle.by_dev[self.dev_p] = self

    def get_tuner_type(self):
        return self.tuner


@pytest.fixture
def opens(monkeypatch):
    """opens(a, b, ...) - what the driver gives at the first, second... open (the last repeats)."""
    made = []
    Dongle.by_dev.clear()
    monkeypatch.setattr(sdrwrapper, 'REOPEN_AFTER_FAULT_S', 0.)

    def use(*states, **lib_kwargs):
        def factory(**kwargs):
            d = Dongle(**states[min(len(made), len(states) - 1)])
            made.append(d)
            return d
        monkeypatch.setattr(sdrwrapper, 'RtlSdr', factory)
        monkeypatch.setitem(scan_dll._cache, 'lib', Lib(**lib_kwargs))
        return made
    return use


def open_wrapper():
    scanner = main.Scanner(config=make_config(470., 472.))
    return scanner.sdr_wrapper


NO_TUNER = dict(tuner=0)
WRONG_CRYSTAL = dict(crystal=16000000)
GOOD = dict()
GOOD_WITH_PPM = dict(crystal=28800864)          # a correction of +30 ppm


@pytest.mark.parametrize('fault', [NO_TUNER, WRONG_CRYSTAL])
def test_a_dongle_the_driver_set_up_wrong_once_is_opened_anew(opens, fault):
    made = opens(fault, GOOD)
    w = open_wrapper()
    assert w.open_sdr() is made[1]
    assert len(made) == 2 and not made[0].device_opened and made[1].device_opened
    w.close_sdr()


@pytest.mark.parametrize('fault, words', [(NO_TUNER, 'tuner'), (WRONG_CRYSTAL, 'crystal')])
def test_a_fault_that_stays_is_an_error_and_nothing_is_left_open(opens, fault, words):
    made = opens(fault)
    w = open_wrapper()
    with pytest.raises(IOError, match=words):
        w.open_sdr()
    assert w.sdr is None and len(made) == sdrwrapper.OPEN_ATTEMPTS
    assert not any(d.device_opened for d in made)


@pytest.mark.parametrize('state', [GOOD, GOOD_WITH_PPM, dict(tuner=models.TUNER_R820T)])
def test_a_dongle_set_up_right_is_opened_once(opens, state):
    made = opens(state)
    w = open_wrapper()
    assert w.open_sdr() is made[0] and len(made) == 1
    w.close_sdr()


def test_another_r828d_dongle_keeps_its_16_mhz_crystal(opens):
    """Not a Blog V4 by its strings: 16 MHz is what the driver should use. One more open makes sure it was not
    a failed read of the strings; then the dongle is used, with the warning about it (models.py)."""
    made = opens(WRONG_CRYSTAL, product=b'Something else')
    w = open_wrapper()
    assert w.open_sdr() is made[-1] and len(made) == 2
    assert made[-1].device_opened and w.model.key == models.R828D
    w.close_sdr()


class HalfOpen(object):
    """pyrtlsdr: rtlsdr_open succeeded, a later call of the constructor raised - nobody closes the handle."""
    device_opened = False
    handle = 77

    def __init__(self, fail_after_open):
        self.dev_p = ctypes.c_void_p(self.handle if fail_after_open else None)
        raise IOError('Could not reset buffer')


@pytest.mark.parametrize('after_open, closed', [(True, [77]), (False, [])])
def test_the_handle_of_a_failed_open_is_closed(monkeypatch, after_open, closed):
    seen = []
    monkeypatch.setattr(sdrwrapper, '_close_handle', lambda dev_p: seen.append(dev_p.value))
    with pytest.raises(IOError, match='reset buffer'):
        sdrwrapper._construct(HalfOpen, dict(fail_after_open=after_open))
    assert seen == closed


class FailsToSetUp(Dongle):
    """One USB error while the program sets the sample rate (deep test E-6)."""
    failures = 0

    @property
    def sample_rate(self):
        return self._fs

    @sample_rate.setter
    def sample_rate(self, v):
        if FailsToSetUp.failures:
            FailsToSetUp.failures -= 1
            self.device_opened = False      # pyrtlsdr closes it on a failed call
            raise IOError(-1, 'Could not set sample rate')        # as pyrtlsdr's LibUSBError
        self._fs = float(v)


@pytest.mark.parametrize('failures, works, opened', [(1, True, 2), (2, False, 2)])
def test_one_usb_error_in_the_set_up_does_not_end_the_scan(monkeypatch, failures, works, opened):
    made = []

    def factory(**kwargs):
        made.append(FailsToSetUp())
        return made[-1]
    monkeypatch.setattr(sdrwrapper, 'RtlSdr', factory)
    monkeypatch.setattr(sdrwrapper, 'REOPEN_AFTER_FAULT_S', 0.)
    monkeypatch.setattr(FailsToSetUp, 'failures', failures)
    scanner = main.Scanner(config=make_config(470., 472.))
    if works:
        assert scanner.sdr_wrapper.open_sdr() is made[1]
        scanner.sdr_wrapper.close_sdr()
    else:
        with pytest.raises(IOError, match='sample rate'):
            scanner.sdr_wrapper.open_sdr()
    assert len(made) == opened and not any(d.device_opened for d in made if d is not made[-1])


class FailsLater(Dongle):
    """The write of the sample rate that fails: 1 is the set-up, 2 the step of the tiles, asked before
    the first tile."""
    fail_at = 0
    writes = 0

    @property
    def sample_rate(self):
        return self._fs

    @sample_rate.setter
    def sample_rate(self, v):
        self._check_open()
        FailsLater.writes += 1
        if FailsLater.writes == FailsLater.fail_at:
            self.device_opened = False
            raise IOError(-1, 'Could not set sample rate')        # as pyrtlsdr's LibUSBError
        self._fs = float(v)


@pytest.mark.parametrize('fail_at', [1, 2])
def test_a_scan_survives_one_usb_error_before_its_first_tile(monkeypatch, fail_at):
    made = []

    def factory(**kwargs):
        made.append(FailsLater())
        return made[-1]
    monkeypatch.setattr(sdrwrapper, 'RtlSdr', factory)
    monkeypatch.setattr(sdrwrapper, 'REOPEN_AFTER_FAULT_S', 0.)
    monkeypatch.setattr(FailsLater, 'fail_at', fail_at)
    monkeypatch.setattr(FailsLater, 'writes', 0)
    scanner = main.Scanner(config=make_config(470., 472.))
    scanner.run_scan()
    assert not scanner.error and len(made) == 2
    assert scanner.spectrum.sample_data['frequency'].size > 0
