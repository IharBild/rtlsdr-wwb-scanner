"""V23 stage 9: the dongle library on Linux and macOS.

- wwb_scanner.dllpath: a library built from our sources into
  <environment>/lib/rtlsdr-scanner is the one the program loads; without it
  the system is searched (receivers/librtlsdr.py).
- drivers/rtlsdr-scanner-v8/CMakeLists.txt builds that library from the same
  sources as the Windows DLL.
"""
import io
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

from wwb_scanner import dllpath
from wwb_scanner.receivers import librtlsdr

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
UNIX = [('linux', 'librtlsdr.so'), ('darwin', 'librtlsdr.dylib')]


@pytest.fixture(autouse=True)
def no_system_dialogs():
    """Windows: loading a file that is not a library with the real CDLL (the test
    of the broken library) opens the modal "Bad Image" window and the run waits
    for a click. SEM_FAILCRITICALERRORS | SEM_NOOPENFILEERRORBOX turns it into
    the plain error the test expects. Not checked on Windows in the sandbox."""
    if sys.platform != 'win32':
        yield
        return
    import ctypes
    kernel = ctypes.windll.kernel32
    old = kernel.SetErrorMode(0x0001 | 0x8000)
    yield
    kernel.SetErrorMode(old)


@pytest.fixture
def unix(monkeypatch, tmpdir):
    """prepare(platform) in an environment at tmpdir."""
    monkeypatch.setattr(dllpath.sys, 'prefix', str(tmpdir))
    monkeypatch.setattr(librtlsdr, '_library', None)

    def prepare(platform):
        monkeypatch.setattr(dllpath.sys, 'platform', platform)
        return dllpath.prepare()
    return prepare


def _driver(tmpdir, name):
    folder = tmpdir.ensure('lib', 'rtlsdr-scanner', dir=True)
    folder.join(name).write_binary(b'not a library')
    return folder


@pytest.mark.parametrize('platform,name', UNIX)
def test_without_our_library_nothing_changes(unix, platform, name):
    assert unix(platform) is None
    assert dllpath.own_libraries() == []


@pytest.mark.parametrize('platform,name', UNIX)
def test_our_library_is_loaded_first(unix, monkeypatch, tmpdir, platform, name):
    folder = _driver(tmpdir, name)
    asked = []
    monkeypatch.setattr(librtlsdr.ctypes, 'CDLL', lambda path: asked.append(path) or 'loaded')
    monkeypatch.setattr(librtlsdr, '_declare', lambda lib: lib)
    assert unix(platform) == str(folder)
    assert asked == []                                    # loaded only when a dongle is asked for
    assert librtlsdr.load() == 'loaded'
    assert asked == [str(folder.join(name))]


def test_a_broken_library_leaves_the_system_search(unix, tmpdir, caplog):
    own = str(_driver(tmpdir, 'librtlsdr.so').join('librtlsdr.so'))        # real CDLL, not a library
    unix('linux')
    assert librtlsdr.candidates()[0] == own and len(librtlsdr.candidates()) > 1
    try:
        assert librtlsdr.loaded_path() != own             # a computer with a librtlsdr of the system
    except OSError:
        pass
    assert 'rtlsdr-scanner' in caplog.text


def test_the_name_must_fit_the_system(unix, tmpdir):
    _driver(tmpdir, 'librtlsdr.so')
    assert unix('darwin') is None and dllpath.own_libraries() == []


# ------------------------------------------------------------- the CMake build

def _read(*parts):
    path = os.path.join(ROOT, *parts)
    if not os.path.isfile(path):                  # qa-kit: no repository files
        pytest.skip('repository layout only (%s)' % path)
    with io.open(path, encoding='utf-8') as f:
        return f.read()


def test_cmake_builds_the_sources_of_the_windows_dll():
    v8 = ('drivers', 'rtlsdr-scanner-v8')
    cmake = _read(*v8, 'CMakeLists.txt')
    script = _read(*v8, 'source', 'build_all.sh')
    commit = re.search(r'^RTL_COMMIT=([0-9a-f]{40})$', script, re.M).group(1)
    assert commit in cmake
    assert 'source/patches/*.patch' in cmake
    assert 'lib/rtlsdr-scanner' in cmake          # where dllpath looks


# ------------------------------------------- a built library, loaded

@pytest.mark.skipif(not os.environ.get('WWB_DRIVER_LIB') or not shutil.which(sys.executable),
                    reason='set WWB_DRIVER_LIB to the library built with CMake')
def test_the_program_loads_the_built_library(tmpdir):
    built = os.environ['WWB_DRIVER_LIB']
    name = 'librtlsdr.dylib' if sys.platform == 'darwin' else 'librtlsdr.so'
    folder = tmpdir.ensure('lib', 'rtlsdr-scanner', dir=True)
    shutil.copy(built, str(folder.join(name)))    # copy follows a symlink
    script = r'''
import ctypes, json, sys
sys.prefix = sys.argv[1]
import wwb_scanner                    # dllpath.prepare()
from wwb_scanner.receivers.librtlsdr import load, loaded_path
librtlsdr = load()
info = librtlsdr.rtlsdr_get_build_info
info.restype = ctypes.c_char_p
print('RESULT ' + json.dumps({'lib': loaded_path(), 'info': info().decode('ascii'),
                              'devices': librtlsdr.rtlsdr_get_device_count()}))
'''
    env = {k: v for k, v in os.environ.items()
           if k not in ('LD_LIBRARY_PATH', 'DYLD_LIBRARY_PATH')}
    env['PYTHONPATH'] = os.pathsep.join(p for p in [ROOT, env.get('PYTHONPATH', '')] if p)
    r = subprocess.run([sys.executable, '-c', script, str(tmpdir)], stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, env=env, timeout=120, cwd=str(tmpdir))
    out = r.stdout.decode('utf-8', 'replace')
    assert r.returncode == 0, out
    res = json.loads(out.split('RESULT ', 1)[1].splitlines()[0])
    assert res['lib'] == str(folder.join(name))
    assert 'scanner-v8' in res['info'] and 'CMake' in res['info']
    assert res['devices'] >= 0
