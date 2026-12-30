"""Where the libraries of the receivers are (rtlsdr.dll / librtlsdr, airspy.dll).

Since Python 3.8, Windows ctypes no longer searches PATH for a DLL given by
name; it searches the folder of python.exe (for a virtual environment that
is the base installation, not the venv), System32 and folders added with
os.add_dll_directory(). ``prepare()`` adds the ``Scripts`` folder of the
environment (and the folder of the environment itself) when it holds the
dongle DLL. It is called by ``wwb_scanner/__init__.py``.

Nothing happens on Windows when no DLL is there.

Linux and macOS: a library built from our sources
(drivers/rtlsdr-scanner-v8/CMakeLists.txt) and installed into
``<environment>/lib/rtlsdr-scanner`` comes before the one of the system.

30.12.2026: ``own_libraries()`` gives the files of our own builds in the
order receivers/librtlsdr.py tries them (before, pyrtlsdr did the search).
"""
import logging
import os
import sys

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


def own_libraries(platform=None):
    """Full paths of the builds of ours that are installed, the first one first."""
    platform = platform or sys.platform
    # V23.2: in a frozen program the files are in sys._MEIPASS (macOS: Contents/Frameworks)
    frozen = getattr(sys, '_MEIPASS', None)
    if platform == 'win32':
        folders = candidate_dirs() + ([frozen] if frozen else [])
        names = DLL_NAMES
    else:
        name = UNIX_LIBRARY_NAMES.get('linux' if platform.startswith('linux') else platform)
        if name is None:
            return []
        folders = [os.path.join(base, UNIX_LIBRARY_DIR) for base in (sys.prefix, frozen) if base]
        names = (name,)
    paths = [os.path.join(folder, name) for folder in folders for name in names]
    return [p for p in dict.fromkeys(paths) if os.path.isfile(p)]


def prepare():
    """Windows (Python 3.8+): add the folder with the DLL to the DLL search
    path. Returns the folder of our library, or None."""
    if sys.platform != 'win32':
        own = own_libraries()
        return os.path.dirname(own[0]) if own else None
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
