# -*- coding: utf-8 -*-
"""Установка rtlsdr.dll scanner-v10 (v8 плюс защита bias tee и счёт неудачных записей регистров)
для программы WWB Scanner.

    python install_dll.py            установить (сканер должен быть закрыт)
    python install_dll.py where      только показать, какая DLL загружается
    python install_dll.py rollback   вернуть предыдущую DLL из резервной копии

Если программа уже загружает какую-то DLL из этого Python (его папки), она
заменяется, копия кладётся рядом: <имя>.before-v10 (не перезаписывается).
DLL из другого Python (например, librtlsdr.dll Python 3.7, найденная через
PATH) не трогается: v10 ставится в это окружение (V21.3.1).
Если не загружает ничего (новое окружение), DLL ставится как
<окружение>\\Scripts\\rtlsdr.dll; программа ищет её там сама.
30.12.2026: программа обходится без пакета pyrtlsdr, скрипт тоже.
Python 3.3+, только 64-битный Windows Python (DLL из папки x64).
"""
from __future__ import print_function

import hashlib
import os
import shutil
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NEW = os.path.join(HERE, 'x64', 'rtlsdr.dll')
TAG = 'scanner-v10'
SUFFIX = '.before-v10'

# asked of the program itself: the library it loads (wwb_scanner/receivers/librtlsdr.py)
PROBE = r'''
import ctypes
from wwb_scanner.receivers.librtlsdr import load, loaded_path
lib = load()
path = loaded_path(lib)
info = 'stock (no build info)'
if hasattr(lib, 'rtlsdr_get_build_info'):
    lib.rtlsdr_get_build_info.restype = ctypes.c_char_p
    info = lib.rtlsdr_get_build_info().decode('ascii', 'replace')
print('PATH=' + path)
print('INFO=' + info)
'''


def probe():
    """Ask a fresh Python which DLL the program loads (this process must not
    load it: Windows does not let a loaded DLL be replaced).
    Returns (path, build info, output)."""
    r = subprocess.run([sys.executable, '-c', PROBE], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = r.stdout.decode('utf-8', 'replace')
    path = info = None
    for line in out.splitlines():
        if line.startswith('PATH='):
            path = line[5:].strip()
        elif line.startswith('INFO='):
            info = line[5:].strip()
    return path, info, out


def sha(p):
    with open(p, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()[:16]


def default_target():
    """Where the DLL goes when the program loads none: Scripts of this Python."""
    if sys.platform != 'win32':
        return None
    return os.path.join(sys.prefix, 'Scripts', 'rtlsdr.dll')


def inside(path, prefix=None):
    """True when ``path`` is in the folder of this Python (or its venv)."""
    prefix = os.path.normcase(os.path.abspath(prefix or sys.prefix))
    p = os.path.normcase(os.path.abspath(path))
    return p == prefix or p.startswith(prefix.rstrip('\\/') + os.sep)


def why(out):
    if 'No module named' in out:
        return ('WWB Scanner of 30.12.2026 or newer is not installed in this Python (install the program '
                'first, see README.md)')
    return 'the program found no DLL it can use'


def copy(src, dst):
    try:
        shutil.copyfile(src, dst)
        return True
    except (IOError, OSError) as exc:
        print('could not write %s (%s) - close the scanner and every program that uses the dongle, '
              'then try again' % (dst, exc))
        return False


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'install'
    print('Python %s, %d-bit, %s' % (sys.version.split()[0], struct.calcsize('P') * 8, sys.prefix))
    path, info, out = probe()
    if path:
        print('the program loads: %s\nbuild: %s' % (path, info))
    else:
        print('%s:\n%s' % (why(out), out.strip().splitlines()[-1] if out.strip() else ''))
    own = bool(path) and inside(path)
    if path and not own:
        print('(this DLL is not in this Python: %s)' % sys.prefix)
    if cmd == 'where':
        return 0 if path else 1
    # V21.3.1: never change the DLL of another Python - a venv of 3.13 found
    # the librtlsdr.dll of Python 3.7 through PATH (find_library)
    target = path if own else default_target()
    if cmd == 'rollback':
        if not target or not os.path.exists(target + SUFFIX):
            print('no backup %s%s' % (target, SUFFIX))
            if target and os.path.exists(target) and TAG in (info or ''):
                print('this DLL was installed as a new file: delete %s to go back' % target)
            return 1
        if not copy(target + SUFFIX, target):
            return 1
        print('restored %s%s' % (target, SUFFIX))
        p2, i2, o2 = probe()
        print('now: build %s' % i2 if p2 else 'now: %s' % why(o2))
        return 0
    if struct.calcsize('P') != 8:
        print('32-bit Python: this kit has only the 64-bit DLL - not installed')
        return 1
    if own and TAG in (info or ''):
        print('%s is already installed (%s)' % (TAG, sha(path)))
        return 0
    if not target:
        print('no place to install to: the program loads no DLL and this is not Windows')
        return 1
    if not own:
        print('installing as %s' % target)
        d = os.path.dirname(target)
        if not os.path.isdir(d):
            os.makedirs(d)
    if os.path.exists(target) and not os.path.exists(target + SUFFIX):
        shutil.copyfile(target, target + SUFFIX)
        print('backup: %s%s' % (target, SUFFIX))
    if not copy(NEW, target):
        return 1
    path2, info2, out2 = probe()
    ok = TAG in (info2 or '')
    if path2:
        print('now: %s\nbuild: %s' % (path2, info2))
    else:
        print('%s:\n%s' % (why(out2), out2.strip()))
    if ok:
        print('OK - %s installed' % TAG)
    elif path2 and os.path.normcase(path2) != os.path.normcase(target):
        print('NOT OK - the program loads another DLL first (%s). Rename or remove it, or run '
              '"python install_dll.py" again after that.' % path2)
    else:
        print('NOT OK - run "python install_dll.py rollback"')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
