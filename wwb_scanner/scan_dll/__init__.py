"""Extra functions of the scanner build of rtlsdr.dll ("scanner-v4").

The scanner-v4 build (RTL-SDR Blog aed0ea1 + osmocom fast retune + scanner
patches) and those after it are installed by replacing the rtlsdr.dll that the
program loads (see drivers/README.md). This module only detects it and uses
its extra functions; with the stock library everything here returns None
and the scanner works as before.

* rtlsdr_get_build_info()      - which library is loaded
* rtlsdr_get_tuner_pll_lock()  - did the tuner PLL lock after the last
  retune (the stock library reports success even when it did not)
* rtlsdr_set_tuner_gain_ext() - LNA, mixer and VGA set separately (only the
  trial build scanner-v9; used by tools/vga_probe.py, not by the scanner)
"""
from wwb_scanner import events
import ctypes
import logging

logger = logging.getLogger(__name__)

_cache = {}


def _lib():
    """The dongle library if it is the scanner build, else None.
    V22.14 (drv-04): only an answer of a loaded library is remembered - a load
    that failed once (the file in use) switched the PLL check off until the
    program was closed."""
    if 'lib' in _cache:
        return _cache['lib']
    lib = None
    try:
        from wwb_scanner.receivers.librtlsdr import load
        librtlsdr = load()
        if hasattr(librtlsdr, 'rtlsdr_get_tuner_pll_lock'):
            f = librtlsdr.rtlsdr_get_tuner_pll_lock
            f.restype = ctypes.c_int
            f.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32),
                          ctypes.POINTER(ctypes.c_uint32)]
            if hasattr(librtlsdr, 'rtlsdr_get_build_info'):
                g = librtlsdr.rtlsdr_get_build_info
                g.restype = ctypes.c_char_p
                g.argtypes = []
            if hasattr(librtlsdr, 'rtlsdr_get_i2c_stats'):      # scanner-v5
                h = librtlsdr.rtlsdr_get_i2c_stats
                h.restype = ctypes.c_int
                h.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32),
                              ctypes.POINTER(ctypes.c_uint32)]
            if hasattr(librtlsdr, 'rtlsdr_set_tuner_gain_ext'):  # scanner-v9
                s = librtlsdr.rtlsdr_set_tuner_gain_ext
                s.restype = ctypes.c_int
                s.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int]
                t = librtlsdr.rtlsdr_get_tuner_gain_ext
                t.restype = ctypes.c_int
                t.argtypes = [ctypes.c_void_p] + [ctypes.POINTER(ctypes.c_int)] * 3
            lib = librtlsdr
    except Exception as exc:
        logger.debug('the dongle library could not be loaded: %s', exc)
        return None
    _cache['lib'] = lib
    return lib


def _dev(sdr):
    dev_p = getattr(sdr, 'dev_p', None)
    if dev_p is None:
        return None
    return getattr(dev_p, 'value', dev_p)


def identify(sdr):
    """V22.15: the dongle model (wwb_scanner/models.py) of an open device,
    or None when the library can not say (also with the stock library)."""
    from wwb_scanner import models
    lib = _lib()
    dev = _dev(sdr)
    if lib is None or dev is None or not getattr(sdr, 'device_opened', True) \
            or not hasattr(lib, 'rtlsdr_get_usb_strings'):
        return None
    try:
        strings = lib.rtlsdr_get_usb_strings
        strings.restype = ctypes.c_int
        strings.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p]
        # the driver writes up to 256 bytes into each
        man, prod, ser = (ctypes.create_string_buffer(257) for _ in range(3))
        if strings(dev, man, prod, ser) != 0:
            return None
        tuner = int(sdr.get_tuner_type())
        return models.classify(tuner, man.value.decode('utf-8', 'replace'),
                               prod.value.decode('utf-8', 'replace'))
    except Exception as exc:
        logger.warning('the dongle model could not be read: %s', exc)
        return None


def tuner_xtal(sdr):
    """The crystal of the tuner in Hz as the driver assumes it (with its ppm correction), or None."""
    lib = _lib()
    dev = _dev(sdr)
    if lib is None or dev is None or not hasattr(lib, 'rtlsdr_get_xtal_freq'):
        return None
    try:
        get = lib.rtlsdr_get_xtal_freq
        get.restype = ctypes.c_int
        get.argtypes = [ctypes.c_void_p] + [ctypes.POINTER(ctypes.c_uint32)] * 2
        rtl, tuner = ctypes.c_uint32(0), ctypes.c_uint32(0)
        if get(dev, ctypes.byref(rtl), ctypes.byref(tuner)) != 0:
            return None
        return tuner.value or None
    except Exception as exc:
        logger.warning('the tuner crystal could not be read: %s', exc)
        return None


# a Blog V4 has the 28.8 MHz crystal for its R828D; other R828D dongles 16 MHz
V4_XTAL_HZ = 28.8e6


def open_fault(sdr):
    """What is wrong with a dongle just opened, or None. The driver does not report a USB error while it
    opens: the open succeeds, but the tuner is not found, or the strings of a Blog V4 are not read and it
    is tuned with the 16 MHz crystal of another R828D dongle - then every frequency is wrong."""
    from wwb_scanner import models
    get_type = getattr(sdr, 'get_tuner_type', None)
    if get_type is None:
        return None
    try:
        tuner = int(get_type())
    except Exception as exc:
        logger.warning('the tuner type could not be read: %s', exc)
        return None
    if tuner == 0:
        return 'tuner'
    i2c = i2c_stats(sdr)
    if write_failures(sdr) or (i2c is not None and i2c[1]):
        return 'setup'
    if tuner == models.TUNER_R828D:
        xtal = tuner_xtal(sdr)
        if xtal is not None and abs(xtal - V4_XTAL_HZ) > 1e5:
            return 'crystal'
    return None


def build_info():
    lib = _lib()
    if lib is None:
        return None
    if not hasattr(lib, 'rtlsdr_get_build_info'):
        return 'scanner build (no build info)'
    return lib.rtlsdr_get_build_info().decode('ascii', 'replace')


def is_scanner_build():
    return _lib() is not None


STOCK_WARNING = ('The dongle library is not the scanner build: tuning errors (PLL not locked) are not '
                 'checked and tiles may be measured on a wrong frequency without a word. Install it: '
                 'python drivers\\rtlsdr-scanner-v10\\install_dll.py')


def warn_stock_once(platform=None):
    """V22.13 (DLL audit 12.11, item 4): with the stock library the check
    of the PLL is gone - say so in the window (status line, once per run),
    not only in the console. Only on Windows, where our DLL is expected."""
    import sys
    if (platform or sys.platform) != 'win32' or _cache.get('stock_warned'):
        return False
    _cache['stock_warned'] = True
    import logging
    logging.getLogger('wwb_scanner.status').warning(STOCK_WARNING)
    return True


def configure(sdr):
    """Report which library is in use. Returns True for the scanner build."""
    info = build_info()
    if info is None:
        events.console('rtlsdr library: stock (no PLL lock check)')
        warn_stock_once()
        return False
    events.console('rtlsdr library: %s' % info)
    return True


def _call(sdr):
    lib = _lib()
    dev = _dev(sdr)
    if lib is None or dev is None or not getattr(sdr, 'device_opened', True):
        return None
    late = ctypes.c_uint32(0)
    unlocks = ctypes.c_uint32(0)
    r = lib.rtlsdr_get_tuner_pll_lock(dev, ctypes.byref(late), ctypes.byref(unlocks))
    return r, late.value, unlocks.value


def tuner_locked(sdr):
    """True / False after the last retune, None if the library cannot tell."""
    res = _call(sdr)
    if res is None or res[0] < 0:
        return None
    return bool(res[0])


def write_failures(sdr):
    """scanner-v10: register writes that failed since the device was opened, or None with an older
    library. The driver itself goes on without them: the dongle is then not set up as asked."""
    lib = _lib()
    dev = _dev(sdr)
    if lib is None or dev is None or not getattr(sdr, 'device_opened', True) \
            or not hasattr(lib, 'rtlsdr_get_write_failures'):
        return None
    get = lib.rtlsdr_get_write_failures
    get.restype = ctypes.c_int
    get.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
    failures = ctypes.c_uint32(0)
    if get(dev, ctypes.byref(failures)) != 0:
        return None
    return failures.value


def i2c_stats(sdr):
    """scanner-v5: (retried, failed) tuner I2C transfers since the device
    was opened, or None with an older library."""
    lib = _lib()
    dev = _dev(sdr)
    if lib is None or dev is None or not getattr(sdr, 'device_opened', True) \
            or not hasattr(lib, 'rtlsdr_get_i2c_stats'):
        return None
    retries = ctypes.c_uint32(0)
    failures = ctypes.c_uint32(0)
    if lib.rtlsdr_get_i2c_stats(dev, ctypes.byref(retries), ctypes.byref(failures)) < 0:
        return None
    return retries.value, failures.value


def pll_stats(sdr):
    """(late_locks, unlocks) since the device was opened, or None."""
    res = _call(sdr)
    if res is None or res[0] < 0:
        return None
    return res[1], res[2]


def _ext(sdr):
    """(library, device) when the library has the scanner-v9 gain control."""
    lib = _lib()
    dev = _dev(sdr)
    if lib is None or dev is None or not getattr(sdr, 'device_opened', True) \
            or not hasattr(lib, 'rtlsdr_set_tuner_gain_ext'):
        return None
    return lib, dev


def get_gain_ext(sdr):
    """scanner-v9: the (LNA, mixer, VGA) codes of the tuner, or None."""
    found = _ext(sdr)
    if found is None:
        return None
    lib, dev = found
    codes = [ctypes.c_int(0) for _ in range(3)]
    if lib.rtlsdr_get_tuner_gain_ext(dev, *(ctypes.byref(c) for c in codes)) != 0:
        return None
    return tuple(c.value for c in codes)


def set_gain_ext(sdr, lna, mix, vga=-1):
    """scanner-v9: set the codes (vga -1 keeps it). True, False when the
    library refused, None without scanner-v9. Setting sdr.gain afterwards
    puts the VGA back to the code of the 29 gain steps."""
    found = _ext(sdr)
    if found is None:
        return None
    lib, dev = found
    return lib.rtlsdr_set_tuner_gain_ext(dev, lna, mix, vga) == 0
