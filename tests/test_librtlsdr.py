"""receivers/librtlsdr.py (30.12.2026): the program's own way to the dongle library, instead of the
package pyrtlsdr (GPL v3, this program is GPL v2). A stand-in library written in Python; the real driver
on a USB model runs in test_v213.py, test_v2215_models.py and test_v23_driver_library.py."""
import ctypes
import io
import os
import re
import subprocess
import sys

import numpy as np
import pytest

from wwb_scanner.receivers import gate, librtlsdr
from wwb_scanner.scanner import sdrwrapper

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAINS = [0, 9, 14, 27, 338, 364, 496]


class Library(object):
    """librtlsdr as far as RtlSdr uses it. ``fail`` = {function: code}."""
    _name = 'stand-in'

    def __init__(self, serials=('00000001',), fail=None, short=0):
        self.serials, self.fail, self.short = list(serials), dict(fail or {}), short
        self.calls, self.opened, self.closed = [], [], []
        self.fc = self.rate = self.gain = self.ppm = 0
        self.data = None

    def __getattr__(self, name):
        if name not in librtlsdr.PROTOTYPES and name not in librtlsdr.OPTIONAL:
            raise AttributeError(name)

        def call(*args):
            self.calls.append(name[7:])
            if name in self.fail:
                return self.fail[name]
            return getattr(self, '_' + name[7:], lambda *a: 0)(*args)
        return call

    def _get_device_count(self):
        return len(self.serials)

    def _get_device_usb_strings(self, index, maker, product, serial):
        serial.value = self.serials[index].encode()
        return 0

    def _get_index_by_serial(self, serial):
        names = [s.encode() for s in self.serials]
        return names.index(serial) if serial in names else -3

    def _open(self, dev, index):
        if index >= len(self.serials):
            return -1
        dev._obj.value = 100 + index
        self.opened.append(100 + index)
        return 0

    def _close(self, dev):
        self.closed.append(dev.value)
        return 0

    def _set_center_freq(self, dev, hz):
        self.fc = hz
        return 0

    def _get_center_freq(self, dev):
        return self.fc

    def _set_sample_rate(self, dev, hz):
        self.rate = hz
        return 0

    def _get_sample_rate(self, dev):
        return self.rate

    def _set_freq_correction(self, dev, ppm):
        if ppm == self.ppm:
            return -2                   # as the driver
        self.ppm = ppm
        return 0

    def _get_freq_correction(self, dev):
        return self.ppm

    def _get_tuner_type(self, dev):
        return 6

    def _get_tuner_gains(self, dev, out):
        if out is not None:
            out[:] = GAINS
        return len(GAINS)

    def _set_tuner_gain(self, dev, gain):
        self.gain = gain
        return 0

    def _get_tuner_gain(self, dev):
        return self.gain

    def _read_sync(self, dev, address, size, got):
        block = (np.arange(size) % 256).astype(np.uint8) if self.data is None else self.data
        ctypes.memmove(address, block.ctypes.data, size)
        got._obj.value = size - self.short
        return 0


@pytest.fixture
def lib(monkeypatch):
    def use(**kw):
        one = Library(**kw)
        monkeypatch.setattr(librtlsdr, '_library', one)
        return one
    return use


# ----------------------------------------------------------------- opening

@pytest.mark.parametrize('kw, handle', [({}, 100), ({'device_index': 1}, 101), ({'serial_number': 'B'}, 101),
                                        ({'serial_number': None}, 100)])
def test_which_dongle_is_opened(lib, kw, handle):
    one = lib(serials=['A', 'B'])
    dev = librtlsdr.RtlSdr(**kw)
    assert one.opened == [handle] and dev.device_opened and dev.dev_p.value == handle
    dev.close()
    dev.close()
    assert one.closed == [handle] and not dev.device_opened


def test_the_window_opens_by_position(lib):
    one = lib(serials=['A', 'B'])
    librtlsdr.RtlSdr(1).close()
    assert one.opened == [101]


@pytest.mark.parametrize('kw, code', [({'serial_number': 'C'}, -3), ({'device_index': 4}, -1)])
def test_a_dongle_that_is_not_there(lib, kw, code):
    one = lib()
    with pytest.raises(IOError) as e:
        librtlsdr.RtlSdr(**kw)
    assert e.value.errno == code and one.opened == []


@pytest.mark.parametrize('function', ['get_tuner_gains', 'set_center_freq', 'set_sample_rate', 'reset_buffer'])
def test_a_constructor_that_fails_leaves_no_dongle_open(lib, function):
    one = lib(fail={'rtlsdr_' + function: -9})
    with pytest.raises(IOError) as e:
        librtlsdr.RtlSdr()
    assert e.value.errno == -9 and one.opened == one.closed == [100]


def test_it_is_tuned_before_the_sample_rate_is_set(lib):
    """The driver tunes again when the rate changes: at 0 Hz the PLL does not lock."""
    one = lib()
    dev = librtlsdr.RtlSdr()
    assert one.calls.index('set_center_freq') < one.calls.index('set_sample_rate') < one.calls.index('reset_buffer')
    dev.close()


def test_a_dongle_nobody_closed_is_closed_with_its_object(lib):
    one = lib()
    dev = librtlsdr.RtlSdr()
    del dev
    assert one.closed == [100]


def test_serial_numbers(lib):
    lib(serials=['A', '', 'A'])
    assert librtlsdr.RtlSdr.get_device_serial_addresses() == ['A', '', 'A']
    lib(fail={'rtlsdr_get_device_usb_strings': -3})
    with pytest.raises(IOError, match='access denied'):
        librtlsdr.RtlSdr.get_device_serial_addresses()


# ------------------------------------------------------------------ errors

@pytest.mark.parametrize('use, function', [
    (lambda d: d.set_center_freq(5e8), 'set_center_freq'),
    (lambda d: setattr(d, 'sample_rate', 2.4e6), 'set_sample_rate'),
    (lambda d: setattr(d, 'gain', 33.8), 'set_tuner_gain'),
    (lambda d: d.set_bandwidth(2400000), 'set_tuner_bandwidth'),
    (lambda d: setattr(d, 'freq_correction', 3), 'set_freq_correction'),
    (lambda d: d.read_samples(256), 'read_sync')])
def test_an_error_closes_the_dongle_and_says_what_failed(lib, use, function):
    one = lib()
    dev = librtlsdr.RtlSdr()
    one.fail['rtlsdr_' + function] = -9
    with pytest.raises(IOError) as e:
        use(dev)
    assert e.value.errno == -9 and sdrwrapper.usb_transfer_failed(e.value)
    assert one.closed == [100] and not dev.device_opened


def test_a_closed_dongle_never_reaches_the_library(lib):
    one = lib()
    dev = librtlsdr.RtlSdr()
    dev.close()
    n = len(one.calls)
    for use in (lambda: dev.set_center_freq(5e8), lambda: dev.sample_rate, lambda: dev.gain,
                lambda: dev.read_samples(256), dev.get_gains, dev.get_tuner_type):
        with pytest.raises(gate.DongleClosed):
            use()
    assert len(one.calls) == n


def test_a_short_reading_is_an_error(lib):
    one = lib(short=512)
    dev = librtlsdr.RtlSdr()
    with pytest.raises(IOError, match='of 2048 bytes'):
        dev.read_samples(1024)
    assert one.closed == [100]


# ------------------------------------------------------------------ values

@pytest.mark.parametrize('asked, step', [(33.8, 33.8), (34.5, 33.8), (0, 0.), (-5, 0.), (60, 49.6), (1.15, .9)])
def test_gain_takes_the_nearest_step(lib, asked, step):
    one = lib()
    dev = librtlsdr.RtlSdr()
    dev.gain = asked
    assert dev.gain == step and dev.get_gains() == dev.gain_values == GAINS
    assert one.calls.index('set_tuner_gain_mode') < one.calls.index('set_tuner_gain')
    dev.close()


def test_a_gain_that_is_no_number_does_not_close_the_dongle(lib):
    lib()
    dev = librtlsdr.RtlSdr()
    with pytest.raises(ValueError):
        dev.gain = float('nan')
    assert dev.device_opened
    dev.close()


def test_the_same_correction_twice_is_no_error(lib):
    lib()
    dev = librtlsdr.RtlSdr()
    dev.freq_correction = 3
    dev.freq_correction = 3
    assert dev.freq_correction == 3 and dev.device_opened
    dev.close()


@pytest.mark.parametrize('asked, real', [
    # recorded 30.12.2026 with pyrtlsdr 0.5.2 and driver scanner-v7 on the USB model
    (250e3, 250000.00041392114), (1.024e6, 1024000.0), (1.2e6, 1200000.0), (1.92e6, 1920000.0),
    (2.048e6, 2048000.0), (2.25e6, 2250000.1341104587), (2.4e6, 2400000.0), (2.5e6, 2500000.107619502),
    (2.56e6, 2560000.0), (2.8e6, 2800000.037087335), (3.2e6, 3200000.0)])
def test_the_exact_sample_rate(asked, real):
    assert librtlsdr.exact_sample_rate(int(asked)) == real
    assert librtlsdr.exact_sample_rate(0) == 0


def test_every_pair_of_bytes_gives_the_sample_the_scans_always_had():
    """Bit for bit the complex arithmetic used until 30.12.2026 (also tests/sim.py)."""
    v = np.arange(256, dtype=np.uint8)
    raw = np.stack([np.repeat(v, 256), np.tile(v, 256)], axis=1).ravel()
    pairs = raw.astype(np.float64).view(np.complex128)
    got = librtlsdr.to_complex(raw)
    assert got.dtype == np.complex128 and got.size == 65536
    assert np.array_equal(got, pairs / 127.5 - (1 + 1j))
    assert got.real.min() == -1. and got.real.max() == 1.


def test_every_reading_is_an_array_of_its_own(lib):
    one = lib()
    dev = librtlsdr.RtlSdr()
    a = dev.read_samples(256)
    kept = a.copy()
    one.data = np.zeros(512, dtype=np.uint8)
    b = dev.read_samples(256.)
    assert np.array_equal(a, kept) and np.all(b == -1 - 1j)
    dev.close()


# ----------------------------------------------------------------- library

def _files(tmp_path, monkeypatch, platform, *names):
    monkeypatch.setattr(librtlsdr.dllpath.sys, 'prefix', str(tmp_path))
    monkeypatch.setattr(librtlsdr.ctypes.util, 'find_library', lambda name: None)
    for name in names:
        p = tmp_path.joinpath(*name.split('/'))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b'not a library')
    return [str(tmp_path.joinpath(*n.split('/'))) for n in names]


@pytest.mark.parametrize('platform, name, system', [
    ('win32', 'Scripts/rtlsdr.dll', 'rtlsdr.dll'), ('win32', 'librtlsdr.dll', 'rtlsdr.dll'),
    ('linux', 'lib/rtlsdr-scanner/librtlsdr.so', 'librtlsdr.so'),
    ('darwin', 'lib/rtlsdr-scanner/librtlsdr.dylib', 'librtlsdr.dylib')])
def test_our_own_build_comes_before_the_one_of_the_system(tmp_path, monkeypatch, platform, name, system):
    own, = _files(tmp_path, monkeypatch, platform, name)
    found = librtlsdr.candidates(platform)
    assert found[:2] == [own, system]


def test_a_library_that_can_not_be_used_is_passed_over_and_not_remembered(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(librtlsdr, '_library', None)
    monkeypatch.setattr(librtlsdr, 'candidates', lambda: [str(tmp_path / 'broken'), 'old', 'good'])
    good = Library()

    class Old(object):              # lacks a function the scanner needs
        pass

    def cdll(name):
        if 'broken' in name:
            raise OSError('not a library')
        return Old() if name == 'old' else good
    monkeypatch.setattr(librtlsdr.ctypes, 'CDLL', cdll)
    monkeypatch.setattr(librtlsdr, '_declare', lambda lib: lib if lib is good else getattr(lib, 'rtlsdr_open'))
    assert librtlsdr.load() is good and librtlsdr.load() is good
    assert 'broken' in caplog.text
    monkeypatch.setattr(librtlsdr, '_library', None)
    monkeypatch.setattr(librtlsdr, 'candidates', lambda: ['old'])
    with pytest.raises(OSError, match='install_dll'):
        librtlsdr.load()
    assert librtlsdr._library is None


# ----------------------------------------------------------------- licence

def test_nothing_needs_pyrtlsdr():
    """pyrtlsdr is GPL v3 or later; this program is GPL v2 only."""
    code = ("import sys, wwb_scanner.scanner.main, wwb_scanner.receivers.librtlsdr as L\n"
            "try: L.load()\nexcept OSError: pass\nprint('LOADED', 'rtlsdr' in sys.modules)")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([ROOT] + [p for p in sys.path if p]))
    out = subprocess.run([sys.executable, '-c', code], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    assert b'LOADED False' in out.stdout, out.stdout
    for name in ('setup.cfg', 'requirements.txt', 'constraints.txt'):
        path = os.path.join(ROOT, name)
        if os.path.isfile(path):                    # qa-kit: no repository files
            with io.open(path, encoding='utf-8') as f:
                assert not re.search(r'^\s*pyrtlsdr\s*[=<>]', f.read(), re.M), name
