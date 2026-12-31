"""The dongle library (librtlsdr) for Python: the calls the scanner needs, and no more.

30.12.2026: takes the place of the package pyrtlsdr. That package is GPL v3 or later, this program is
GPL v2, and the two can not go into one build. Written from the C interface of the library
(``include/rtl-sdr.h`` of rtl-sdr-blog, GPL v2 or later) and from what the scanner asks of a receiver.

``load()`` finds the library; it runs when a dongle is listed or opened, not when this module is imported:
the core, its tests and the file tools work on a computer without the library. Where it looks:

1. our own build: Windows - the ``Scripts`` folder of the environment and the environment itself (the
   portable build: its ``_internal`` folder); Linux and macOS - ``lib/rtlsdr-scanner`` (see dllpath.py);
2. the libraries of the system, by name.

What the rest of the program relies on:

* a call that the library refuses raises ``IOError`` with the code of the library in ``errno`` (the codes of
  libusb: -1 input/output, -7 time limit, -9 pipe; sdrwrapper.USB_TRANSFER_ERRORS);
* after such an error the dongle is closed (``device_opened`` is False): the scan opens it again;
* a call on a closed dongle raises ``gate.DongleClosed`` and never reaches the library;
* a constructor that raises leaves no dongle open.
"""
import ctypes
import ctypes.util
import logging
import math
import os
import sys
import threading

import numpy as np

from wwb_scanner import dllpath
from wwb_scanner.receivers.gate import DongleClosed

logger = logging.getLogger(__name__)

RTL_XTAL_HZ = 28800000          # crystal of the RTL2832U on every dongle the scanner knows
# A dongle just opened is tuned here before its sample rate is set: the driver tunes again when the rate
# changes, and without a frequency that would be 0 Hz, where the tuner can not lock.
FIRST_CENTER_HZ = 100000000
FIRST_SAMPLE_RATE = 2400000

SYSTEM_NAMES = {
    'win32': ('rtlsdr.dll', 'librtlsdr.dll'),
    'darwin': ('librtlsdr.dylib',),
    'linux': ('librtlsdr.so', 'librtlsdr.so.2', 'librtlsdr.so.0'),
}
# folders of Homebrew and MacPorts: a Python that did not come from there does not search them
MAC_FOLDERS = ('/opt/homebrew/lib', '/usr/local/lib', '/opt/local/lib')

_dev = ctypes.c_void_p
_u32 = ctypes.c_uint32
_int = ctypes.c_int
_text = ctypes.c_char_p

# name: (result, arguments), as in rtl-sdr.h
PROTOTYPES = {
    'rtlsdr_get_device_count': (_u32, ()),
    'rtlsdr_get_device_usb_strings': (_int, (_u32, _text, _text, _text)),
    'rtlsdr_get_index_by_serial': (_int, (_text,)),
    'rtlsdr_open': (_int, (ctypes.POINTER(_dev), _u32)),
    'rtlsdr_close': (_int, (_dev,)),
    'rtlsdr_set_center_freq': (_int, (_dev, _u32)),
    'rtlsdr_get_center_freq': (_u32, (_dev,)),
    'rtlsdr_set_freq_correction': (_int, (_dev, _int)),
    'rtlsdr_get_freq_correction': (_int, (_dev,)),
    'rtlsdr_get_tuner_type': (_int, (_dev,)),
    'rtlsdr_get_tuner_gains': (_int, (_dev, ctypes.POINTER(_int))),
    'rtlsdr_set_tuner_gain': (_int, (_dev, _int)),
    'rtlsdr_get_tuner_gain': (_int, (_dev,)),
    'rtlsdr_set_tuner_gain_mode': (_int, (_dev, _int)),
    'rtlsdr_set_sample_rate': (_int, (_dev, _u32)),
    'rtlsdr_get_sample_rate': (_u32, (_dev,)),
    'rtlsdr_reset_buffer': (_int, (_dev,)),
    'rtlsdr_read_sync': (_int, (_dev, ctypes.c_void_p, _int, ctypes.POINTER(_int))),
}
# not in every librtlsdr: without it the dongle works, only the IF filter stays as wide as the driver sets it
OPTIONAL = {'rtlsdr_set_tuner_bandwidth': (_int, (_dev, _u32))}

USB_ERRORS = {
    -1: 'input/output error', -2: 'invalid parameter', -3: 'access denied', -4: 'the dongle is gone',
    -5: 'not found', -6: 'the dongle is in use', -7: 'time limit', -8: 'overflow', -9: 'pipe error',
    -10: 'interrupted', -11: 'out of memory', -12: 'not supported (no WinUSB driver?)',
}

_library = None
_load_lock = threading.Lock()


# ------------------------------------------------------------------ library

def candidates(platform=None):
    """What load() tries, in this order: full paths of our own build, then names for the system search."""
    platform = platform or sys.platform
    key = 'linux' if platform.startswith('linux') else platform
    out = dllpath.own_libraries(platform)
    names = SYSTEM_NAMES.get(key, SYSTEM_NAMES['linux'])
    out.extend(names)
    if key == 'darwin':
        out.extend(os.path.join(d, n) for d in MAC_FOLDERS for n in names if os.path.isfile(os.path.join(d, n)))
    for name in ('rtlsdr', 'librtlsdr'):
        found = ctypes.util.find_library(name)
        if found:
            out.append(found)
    return list(dict.fromkeys(out))


def _declare(lib):
    """The C types of the functions; AttributeError when ``lib`` lacks one the scanner needs."""
    for name, (result, arguments) in PROTOTYPES.items():
        f = getattr(lib, name)
        f.restype, f.argtypes = result, list(arguments)
    for name, (result, arguments) in OPTIONAL.items():
        f = getattr(lib, name, None)
        if f is not None:
            f.restype, f.argtypes = result, list(arguments)
    return lib


def load():
    """The library (loaded once). Raises OSError when there is none; only a library that was found is
    remembered, so a file that was in use can be found the next time."""
    global _library
    with _load_lock:
        if _library is not None:
            return _library
        tried = []
        for name in candidates():
            try:
                lib = _declare(ctypes.CDLL(name))
            except (OSError, AttributeError) as exc:
                tried.append('%s (%s)' % (name, exc))
                if os.path.isabs(name):
                    logger.warning('%s can not be used (%s): looking for another librtlsdr', name, exc)
                continue
            logger.info('dongle library: %s', name)
            _library = lib
            return lib
        logger.debug('no dongle library: %s', '; '.join(tried))
        raise OSError('The dongle library (librtlsdr) was not found. Windows: python '
                      'drivers\\rtlsdr-scanner-v10\\install_dll.py; macOS and Linux: see docs/INSTALL.md')


class _DlInfo(ctypes.Structure):
    _fields_ = [('file', ctypes.c_char_p), ('base', ctypes.c_void_p),
                ('symbol', ctypes.c_char_p), ('address', ctypes.c_void_p)]


def loaded_path(lib=None):
    """The file of the loaded library ('' when the system does not say)."""
    lib = load() if lib is None else lib
    if sys.platform == 'win32':
        kernel = ctypes.WinDLL('kernel32')
        kernel.GetModuleFileNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint32]
        buf = ctypes.create_unicode_buffer(32768)
        if kernel.GetModuleFileNameW(lib._handle, buf, len(buf)):
            return buf.value
        return ''
    try:                            # POSIX: which file holds this function
        info = _DlInfo()
        address = ctypes.cast(lib.rtlsdr_open, ctypes.c_void_p)
        find = ctypes.CDLL(None).dladdr
        find.argtypes = [ctypes.c_void_p, ctypes.POINTER(_DlInfo)]
        if find(address, ctypes.byref(info)) and info.file:
            return os.fsdecode(info.file)
    except Exception:
        logger.debug('the file of the dongle library is not known', exc_info=True)
    return getattr(lib, '_name', None) or ''


def usb_error(code, what):
    exc = IOError('%s: %s (%d)' % (what, USB_ERRORS.get(code, 'error of the dongle library'), code))
    exc.errno = code
    return exc


# ------------------------------------------------------------------ numbers

def exact_sample_rate(rate):
    """The rate the RTL2832U really runs at when it is asked for ``rate`` Hz: its resampler divides the
    crystal by a number with 22 bits after the point whose last two bits are 0. The library gives the
    result cut to whole Hz."""
    if not rate:
        return 0.
    scaled = RTL_XTAL_HZ * 2. ** 22
    ratio = int(scaled / rate) & 0x0ffffffc
    return scaled / (ratio | (ratio & 0x08000000) << 1)


def to_complex(raw):
    """Bytes of the dongle (I, Q, I, Q ...; 0 ... 255, the middle is 127.5) as complex128, full scale 1."""
    out = np.empty(raw.size // 2, dtype=np.complex128)
    parts = out.view(np.float64)
    # times 1 / 127.5, not divided by 127.5: the last bit is then the same as in the scans before 30.12.2026
    np.multiply(raw, 1 / 127.5, out=parts)
    parts -= 1.
    return out


# ------------------------------------------------------------------- dongle

class RtlSdr(object):
    """One open dongle: the first one, the one with ``device_index`` or the one with ``serial_number``."""

    device_opened = False
    dev_p = None

    def __init__(self, device_index=None, serial_number=None):
        self._lib = lib = load()
        if serial_number is not None:
            device_index = lib.rtlsdr_get_index_by_serial(str(serial_number).encode('utf-8'))
            if device_index < 0:
                exc = IOError('No dongle with the serial number %s' % serial_number)
                exc.errno = device_index
                raise exc
        index = int(device_index or 0)
        handle = _dev()
        code = lib.rtlsdr_open(ctypes.byref(handle), index)
        if code < 0 or not handle.value:
            raise usb_error(code, 'The dongle %d could not be opened' % index)
        self.dev_p = handle
        self.device_opened = True
        # from here on an error closes the dongle (_checked)
        self.gain_values = self.get_gains()
        self.set_center_freq(FIRST_CENTER_HZ)
        self.sample_rate = FIRST_SAMPLE_RATE
        self._checked('reset of the USB buffer', lib.rtlsdr_reset_buffer)

    # ----------------------------------------------------------- the list

    @staticmethod
    def get_device_serial_addresses():
        """Serial numbers of the connected dongles; the place in the list is the device index."""
        lib = load()
        out = []
        for index in range(lib.rtlsdr_get_device_count()):
            # the library writes up to 256 bytes into each
            maker, product, serial = (ctypes.create_string_buffer(257) for _ in range(3))
            code = lib.rtlsdr_get_device_usb_strings(index, maker, product, serial)
            if code != 0:
                raise usb_error(code, 'The serial number of the dongle %d could not be read' % index)
            out.append(serial.value.decode('utf-8', 'replace'))
        return out

    # -------------------------------------------------------------- calls

    def _handle(self):
        if not self.device_opened:
            raise DongleClosed('the dongle is closed')
        return self.dev_p

    def _checked(self, what, function, *args):
        """``function(dongle, *args)``; a negative answer closes the dongle and raises."""
        code = function(self._handle(), *args)
        if code < 0:
            self.close()
            raise usb_error(code, what)
        return code

    def close(self):
        """Closing twice does nothing."""
        if not self.device_opened:
            return
        self.device_opened = False
        self._lib.rtlsdr_close(self.dev_p)

    def __del__(self):
        # a dongle nobody closed would stay "in use" until the program ends
        try:
            self.close()
        except Exception:
            pass

    # ------------------------------------------------------------- tuning

    def set_center_freq(self, freq_hz):
        self._checked('tuning to %.3f MHz' % (freq_hz / 1e6), self._lib.rtlsdr_set_center_freq, int(freq_hz))

    def get_center_freq(self):
        return self._lib.rtlsdr_get_center_freq(self._handle())

    center_freq = property(get_center_freq, set_center_freq)

    @property
    def sample_rate(self):
        """Hz, with the part after the point (exact_sample_rate)."""
        return exact_sample_rate(self._lib.rtlsdr_get_sample_rate(self._handle()))

    @sample_rate.setter
    def sample_rate(self, hz):
        self._checked('sample rate %.0f Hz' % hz, self._lib.rtlsdr_set_sample_rate, int(hz))

    @property
    def freq_correction(self):
        return self._lib.rtlsdr_get_freq_correction(self._handle())

    @freq_correction.setter
    def freq_correction(self, ppm):
        ppm = int(ppm)
        if ppm != self.freq_correction:         # the library calls the value it already has an error
            self._checked('frequency correction %d ppm' % ppm, self._lib.rtlsdr_set_freq_correction, ppm)

    def set_bandwidth(self, hz):
        """IF filter of the tuner; 0: as wide as the sample rate."""
        self._checked('IF filter %d Hz' % hz, self._lib.rtlsdr_set_tuner_bandwidth, int(hz))
        self._bandwidth = int(hz)

    def get_bandwidth(self):
        """The filter last asked for (the library does not tell)."""
        return getattr(self, '_bandwidth', 0)

    # --------------------------------------------------------------- gain

    def get_tuner_type(self):
        return self._lib.rtlsdr_get_tuner_type(self._handle())

    def get_gains(self):
        """The gain steps of the tuner in tenths of a dB."""
        n = self._checked('gain steps', self._lib.rtlsdr_get_tuner_gains, None)
        steps = (_int * max(n, 1))()
        n = self._checked('gain steps', self._lib.rtlsdr_get_tuner_gains, steps)
        return list(steps[:n])

    @property
    def gain(self):
        """dB"""
        return self._lib.rtlsdr_get_tuner_gain(self._handle()) / 10

    @gain.setter
    def gain(self, db):
        """The step nearest to ``db`` (of two equally near ones the lower)."""
        db = float(db)
        if not math.isfinite(db):
            raise ValueError('gain %r' % db)
        steps = self.gain_values or [0]
        step = min(steps, key=lambda s: (abs(s - 10 * db), s))
        self._checked('manual gain', self._lib.rtlsdr_set_tuner_gain_mode, 1)
        self._checked('gain %.1f dB' % (step / 10), self._lib.rtlsdr_set_tuner_gain, step)

    # ------------------------------------------------------------ samples

    def read_samples(self, count):
        """``count`` complex samples, full scale 1."""
        count = int(count)
        raw = np.empty(2 * count, dtype=np.uint8)
        got = _int(0)
        self._checked('reading %d samples' % count, self._lib.rtlsdr_read_sync, raw.ctypes.data, raw.size,
                      ctypes.byref(got))
        if got.value != raw.size:
            self.close()
            raise usb_error(-1, 'reading %d samples: %d of %d bytes came' % (count, got.value, raw.size))
        return to_complex(raw)
