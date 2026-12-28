"""V23, stage 7: the Airspy backend on a stand-in for libairspy
(tests/fake_airspy.py). No Airspy was used."""
import ctypes
import threading
import time

import numpy as np
import pytest

import sim
import test_receiver_contract as contract
from fake_airspy import BUFFER, SERIAL, FakeAirspyLib
from wwb_scanner.receivers import SamplesDropped, airspy, as_receiver, gate
from wwb_scanner.receivers.profile import AIRSPY_MINI
from wwb_scanner.scanner import sample_processing as sp

SETTLE = AIRSPY_MINI.settle_samples


@pytest.fixture
def opened():
    made = []

    def make(**kw):
        wait = kw.pop('wait_s', None)
        args = {k: kw.pop(k) for k in ('serial_number', 'device_index') if k in kw}
        lib = FakeAirspyLib(**kw)
        rx = airspy.AirspyReceiver(lib=lib, **args)
        if wait is not None:
            rx.wait_s = wait
        made.append(rx)
        return rx, lib
    yield make
    for rx in made:
        rx.close()


def ramp(start, n):
    """Samples that name their place in the stream."""
    k = np.arange(start, start + n)
    return ((k % 1000) / 2000. + 1j * (k // 1000 % 1000) / 2000.).astype(np.complex64)


def feed(rx, lib, buffers, dropped_at=None, delay=0.02):
    """Push ``buffers`` ramp buffers from another thread, as libairspy would."""
    def run():
        time.sleep(delay)
        for i in range(buffers):
            lib.push(ramp(i * BUFFER, BUFFER), dropped=123 if i == dropped_at else 0)
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


# --- opening -------------------------------------------------------------------

def test_order_of_the_calls(opened):
    rx, lib = opened()
    assert lib.names() == ['airspy_list_devices', 'airspy_list_devices', 'airspy_open_sn',
                           'airspy_set_sample_type', 'airspy_get_samplerates',
                           'airspy_get_samplerates', 'airspy_set_rf_bias',
                           'airspy_set_samplerate', 'airspy_set_sensitivity_gain']
    assert dict((n, a) for n, a in lib.calls)['airspy_set_sample_type'] == 0     # float32 I/Q
    assert ('airspy_set_rf_bias', 0) in lib.calls                                # bias tee off
    assert ('airspy_set_samplerate', 6000000) in lib.calls
    assert ('airspy_set_sensitivity_gain', 15) in lib.calls
    assert rx.serial == '%016X' % SERIAL and rx.profile is AIRSPY_MINI
    assert as_receiver(rx) is rx
    del lib.calls[:]
    rx.tune(475e6)
    rx.read(1000)
    rx.close()
    names = [n for n in lib.names()]
    assert names[:2] == ['airspy_set_freq', 'airspy_start_rx']
    assert names[-2:] == ['airspy_stop_rx', 'airspy_close']
    assert lib.open_handles == 0


def test_serial_numbers_and_the_chosen_device(opened):
    two = (SERIAL, SERIAL + 1)
    lib = FakeAirspyLib(serials=two)
    assert airspy.serial_numbers(lib) == ['%016X' % s for s in two]
    rx, lib = opened(serials=two, serial_number='%016X' % two[1])
    assert ('airspy_open_sn', two[1]) in lib.calls and rx.serial == '%016X' % two[1]
    rx, lib = opened(serials=two, device_index=1)
    assert ('airspy_open_sn', two[1]) in lib.calls


def test_no_device_is_an_io_error(opened):
    with pytest.raises(IOError):
        opened(serials=())


@pytest.mark.parametrize('name', ['airspy_set_sample_type', 'airspy_get_samplerates',
                                  'airspy_set_samplerate', 'airspy_set_sensitivity_gain',
                                  'airspy_set_rf_bias'])
def test_a_failed_setting_closes_the_device(name):
    lib = FakeAirspyLib(fail={name: -1000})
    with pytest.raises(airspy.AirspyError) as err:
        airspy.AirspyReceiver(lib=lib)
    assert name in str(err.value) and lib.open_handles == 0


def test_sample_rates_of_the_device_and_the_profile(opened):
    rx, lib = opened(rates=(10000000, 2500000, 3000000))
    assert rx.sample_rates == (3000000,) and rx.sample_rate == 3000000
    with pytest.raises(airspy.AirspyError):
        rx.sample_rate = 6000000
    lib = FakeAirspyLib(rates=(10000000, 2500000))
    with pytest.raises(airspy.AirspyError) as err:
        airspy.AirspyReceiver(lib=lib)
    assert '10 MS/s' in str(err.value) and lib.open_handles == 0


def test_a_new_sample_rate_restarts_the_stream(opened):
    rx, lib = opened()
    rx.tune(475e6)
    del lib.calls[:]
    rx.sample_rate = 3000000
    assert lib.names()[:2] == ['airspy_stop_rx', 'airspy_set_samplerate']
    rx.read(1000)
    assert 'airspy_start_rx' in lib.names()


# --- reading -------------------------------------------------------------------

def test_settle_samples_are_thrown_away_and_n_are_returned(opened):
    rx, lib = opened(auto=False)
    rx._clock = lambda: 0.          # the buffers come in step: a slow feed() is no pause
    rx.tune(475e6)
    t = feed(rx, lib, 12)
    x = rx.read(5000)
    y = rx.read(70000)
    t.join()
    assert x.dtype == np.complex128 and x.size == 5000 and y.size == 70000
    assert np.array_equal(x, ramp(SETTLE, 5000))                  # copied, in order
    assert np.array_equal(y, ramp(SETTLE + 5000, 70000))          # one stream, no gap


def test_tune_drops_what_was_received_before(opened):
    rx, lib = opened(auto=False)
    rx._clock = lambda: 0.          # the buffers come in step: the delay of feed() is no pause
    rx.tune(475e6)
    for i in range(4):
        lib.push(np.full(BUFFER, 0.5 + 0j))
    rx.tune(520e6)
    t = feed(rx, lib, 11)
    x = rx.read(1000)
    t.join()
    assert np.array_equal(x, ramp(SETTLE, 1000))


def test_a_new_gain_drops_what_was_received_before(opened):
    rx, lib = opened(auto=False)
    rx._clock = lambda: 0.          # the buffers come in step: the delay of feed() is no pause
    rx.tune(475e6)
    for i in range(12):
        lib.push(np.full(BUFFER, 0.5 + 0j))
    rx.gain = 12
    t = feed(rx, lib, 11)
    assert np.array_equal(rx.read(1000), ramp(SETTLE, 1000))
    t.join()


def test_a_buffer_received_across_a_retune_is_not_used(opened, monkeypatch):
    rx, lib = opened(auto=False)
    rx.tune(475e6)
    real = ctypes.string_at

    def slow(*args):
        data = real(*args)
        monkeypatch.setattr(airspy.ctypes, 'string_at', real)
        rx._new_generation()                        # a retune while this buffer is copied
        return data
    monkeypatch.setattr(airspy.ctypes, 'string_at', slow)
    lib.push(np.full(BUFFER, 0.5 + 0j))
    assert rx.buffered == 0


def test_the_buffer_does_not_grow_without_a_reader(opened):
    rx, lib = opened(auto=False)
    rx.tune(475e6)
    for i in range(200):
        lib.push(ramp(i * BUFFER, BUFFER))
    assert rx.buffered <= airspy.RING_SAMPLES + BUFFER
    x = rx.read(1000)
    assert x.size == 1000 and np.all(np.abs(x) <= 1)


def test_lost_samples_fail_the_read(opened):
    rx, lib = opened(auto=False)
    rx.tune(475e6)
    t = feed(rx, lib, 12, dropped_at=10)
    t.join()
    with pytest.raises(SamplesDropped) as err:
        rx.read(100000)
    assert '123' in str(err.value)
    t = feed(rx, lib, 3)                   # the next try gets samples after the gap
    assert rx.read(1000).size == 1000
    t.join()


@pytest.mark.parametrize('first', ['tune', 'read'])
def test_the_stream_survives_the_thread_that_started_it(opened, first):
    """The scan calls tune and read in a short-lived thread each
    (run_with_timeout); on Windows the first USB transfers die with it."""
    rx, lib = opened(wait_s=0.5)
    call = (lambda: rx.tune(100e6)) if first == 'tune' else (lambda: rx.read(1000))
    sp.run_with_timeout(call, 10)
    assert sp.run_with_timeout(rx.read, 10, 4 * BUFFER).size == 4 * BUFFER
    assert lib.names().count('airspy_start_rx') == 1


def in_a_thread_that_ends(fn, *args):
    t = threading.Thread(target=fn, args=args)
    t.start()
    t.join()


@pytest.mark.parametrize('command', ['tune', 'gain'])
def test_a_command_from_a_short_thread_does_not_end_the_stream(opened, command):
    """PC, 22.12.2026: set_freq from a run_with_timeout thread put a buffer back
    into the queue; the thread ended, Windows cancelled it and the stream stopped."""
    rx, lib = opened(wait_s=0.5)
    rx.tune(100e6)
    rx.read(1000)
    if command == 'tune':
        in_a_thread_that_ends(rx.tune, 101e6)
    else:
        in_a_thread_that_ends(setattr, rx, 'gain', 10)
    assert rx.read(4 * BUFFER).size == 4 * BUFFER
    assert rx.is_open
    assert lib.names().count('airspy_start_rx') == 1


def test_no_thread_is_left_behind(opened):
    def owners():
        return [t for t in threading.enumerate() if t.name == 'wwb-airspy-stream']
    rx, lib = opened()
    before = len(owners())
    rx.tune(100e6)
    rx.sample_rate = 3000000            # stops the stream
    assert len(owners()) == before
    rx.tune(100e6)
    rx.close()
    assert len(owners()) == before


def test_a_start_that_fails_raises_and_leaves_no_thread(opened):
    rx, lib = opened(fail={'airspy_start_rx': -1000})
    before = threading.active_count()
    with pytest.raises(airspy.AirspyError, match='airspy_start_rx'):
        rx.tune(100e6)
    assert threading.active_count() == before


def test_no_samples_in_time(opened):
    rx, lib = opened(auto=False, wait_s=0.2)
    rx.tune(475e6)
    t0 = time.monotonic()
    with pytest.raises(sp.SdrTimeout):
        rx.read(1000)
    assert time.monotonic() - t0 < 2.


def test_a_stream_that_stopped_closes_the_receiver(opened):
    rx, lib = opened(auto=False)
    rx.tune(475e6)
    lib.streaming = False                  # unplugged: libairspy stops its threads
    with pytest.raises(airspy.AirspyError):
        rx.read(1000)
    assert not rx.is_open
    rx.close()
    assert lib.open_handles == 0


def test_close_during_a_read(opened):
    rx, lib = opened(auto=False)
    rx.tune(475e6)
    got = []

    def read():
        try:
            rx.read(1000)
        except IOError as exc:
            got.append(exc)
    t = threading.Thread(target=read, daemon=True)
    t.start()
    time.sleep(0.1)
    assert gate.active(rx) == 1
    with gate.quiet(rx, 0.01):             # as SdrWrapper closes it
        pass
    rx.close()
    t.join(2)
    assert not t.is_alive() and isinstance(got[0], gate.DongleClosed)
    assert lib.open_handles == 0 and lib.names()[-2:] == ['airspy_stop_rx', 'airspy_close']


def test_the_callback_reference_is_kept(opened):
    rx, lib = opened()
    rx.tune(475e6)
    assert lib._callback is rx._callback


def test_an_error_in_the_callback_stops_the_stream(opened, monkeypatch):
    rx, lib = opened(auto=False)
    rx.tune(475e6)

    def broken(*args):
        raise MemoryError('no room')
    monkeypatch.setattr(airspy.ctypes, 'string_at', broken)
    assert lib.push(np.zeros(10, complex)) != 0
    with pytest.raises(airspy.AirspyError) as err:
        rx.read(10)
    assert 'no room' in str(err.value)


# --- the library ---------------------------------------------------------------

def test_library_paths():
    assert airspy.library_candidates('linux', {}) == ['libairspy.so', 'libairspy.so.0']
    mac = airspy.library_candidates('darwin', {})
    assert mac[:2] == ['/opt/homebrew/lib/libairspy.dylib', '/usr/local/lib/libairspy.dylib']
    win = airspy.library_candidates('win32', {})
    assert win[-1] == 'airspy.dll' and win[0].endswith('airspy.dll') and len(win) == 2
    for p in ('linux', 'darwin', 'win32'):
        assert airspy.library_candidates(p, {'WWB_AIRSPY_LIB': '/x/my.so'}) == ['/x/my.so']


def test_without_the_library(monkeypatch, tmpdir):
    monkeypatch.setenv('WWB_AIRSPY_LIB', str(tmpdir.join('nothing.so')))
    with pytest.raises(airspy.AirspyNotAvailable) as err:
        airspy.load_library()
    text = str(err.value)
    assert 'libairspy' in text and 'drivers/README' in text and 'nothing.so' in text
    assert airspy.available_serial_numbers() == []


def test_a_library_without_a_needed_function(monkeypatch):
    class Half(object):
        def airspy_open(self):
            pass
    monkeypatch.setattr(airspy.ctypes, 'CDLL', lambda path: Half())
    with pytest.raises(airspy.AirspyNotAvailable) as err:
        airspy.load_library()
    assert 'airspy_' in str(err.value)


# --- the contract of every receiver, on this backend ----------------------------

def _backend(air=None, faults=()):
    lib = FakeAirspyLib(air=air if air is not None else sim.Air(), faults=faults)
    return airspy.AirspyReceiver(lib=lib), lib


@pytest.mark.parametrize('check', [
    contract.test_samples_are_normalised,
    contract.test_no_old_samples_after_a_retune,
    contract.test_clipping_by_the_level_of_the_profile,
    contract.test_a_closed_receiver_fails_with_an_error,
    contract.test_a_hanging_read_ends_in_a_timeout,
    contract.test_gain_steps_are_sorted_and_can_be_set,
], ids=lambda f: f.__name__[5:])
def test_contract(check):
    made = []

    def make(**kw):
        made.append(_backend(**kw))
        return made[-1]
    try:
        check(make)
    finally:
        for rx, _ in made:
            rx.close()
