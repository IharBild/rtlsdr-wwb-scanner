"""V21.3: where pyrtlsdr finds the dongle DLL on Windows.

Since Python 3.8, Windows ctypes no longer searches PATH for a DLL given by
name; it searches the folder of python.exe (for a virtual environment that
is the base installation, not the venv), System32 and folders added with
os.add_dll_directory(). pyrtlsdr 0.4+ asks for ``rtlsdr.dll`` by name, so
a DLL put into the ``Scripts`` folder of a venv is not found. This module
adds that folder (and the folder of the environment itself) when it holds
the DLL. It is called by ``wwb_scanner/__init__.py``, before anything
imports ``rtlsdr``.

Nothing happens on Windows when no DLL is there.

V23: Linux and macOS. pyrtlsdr searches the system for librtlsdr there. A
library built from our sources (drivers/rtlsdr-scanner-v8/CMakeLists.txt)
and installed into ``<environment>/lib/rtlsdr-scanner`` comes first: it is
offered to pyrtlsdr through the loader it asks before its own search (the
``pyrtlsdrlib`` module). Without that library nothing changes.
"""
import ctypes
import logging
import os
import sys
import types

logger = logging.getLogger(__name__)

DLL_NAMES = ('rtlsdr.dll', 'librtlsdr.dll')
UNIX_LIBRARY_NAMES = {'linux': 'librtlsdr.so', 'darwin': 'librtlsdr.dylib'}
UNIX_LIBRARY_DIR = os.path.join('lib', 'rtlsdr-scanner')

_added = []          # keep the handles: closing one removes the folder again


def candidate_dirs(prefix=None):
    prefix = sys.prefix if prefix is None else prefix
    return [os.path.join(prefix, 'Scripts'), prefix]


def find_dll_dir(prefix=None):
    """The first candidate folder that holds rtlsdr.dll or librtlsdr.dll."""
    for d in candidate_dirs(prefix):
        for name in DLL_NAMES:
            if os.path.isfile(os.path.join(d, name)):
                return d
    return None


def _offer_unix_library():
    """Linux and macOS: make pyrtlsdr load our library when it is installed.
    Returns its folder, or None (not installed, or pyrtlsdr already loaded)."""
    name = UNIX_LIBRARY_NAMES.get(sys.platform)
    if name is None or 'rtlsdr.librtlsdr' in sys.modules:
        return None
    # V23.2: in the frozen macOS app the files are in sys._MEIPASS (Contents/Frameworks)
    for base in (sys.prefix, getattr(sys, '_MEIPASS', None)):
        if not base:
            continue
        folder = os.path.join(base, UNIX_LIBRARY_DIR)
        path = os.path.join(folder, name)
        if os.path.isfile(path):
            break
    else:
        return None

    def load_librtlsdr():
        try:
            return ctypes.CDLL(path)
        except OSError as exc:
            logger.warning('%s can not be loaded (%s): looking for a system librtlsdr', path, exc)
            return None

    if 'pyrtlsdrlib' in sys.modules:
        # V23.2 (audit 04.12.2026): said in the log, what happens stays as before (ours replaces it)
        logger.warning('pyrtlsdrlib was already imported: it is replaced by the loader of %s', path)
    loader = types.ModuleType('pyrtlsdrlib')
    loader.load_librtlsdr = load_librtlsdr
    sys.modules['pyrtlsdrlib'] = loader
    return folder


def prepare():
    """Make the dongle library findable: on Windows (Python 3.8+) add the
    folder with the DLL to the DLL search path, on Linux and macOS offer our
    library to pyrtlsdr. Returns the folder, or None."""
    if sys.platform != 'win32':
        return _offer_unix_library()
    if not hasattr(os, 'add_dll_directory'):
        return None
    d = find_dll_dir()
    if d is None:
        logger.info('no folder with rtlsdr.dll found next to the program (looked in %s): '
                    'the system search path is used', ', '.join(candidate_dirs()))
        return None
    if any(p == d for p, _ in _added):
        return d
    try:
        _added.append((d, os.add_dll_directory(d)))
    except OSError as exc:
        logger.warning('the DLL folder %s could not be added with add_dll_directory (%s)', d, exc)
        return None
    logger.info('dongle library folder: %s', d)          # V23.4 (expert review ARCH-12)
    return d
