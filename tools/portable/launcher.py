"""Entry point of the portable build (tools/portable/wwb_scanner.spec).

Same as wwb_scanner-ui; wwb_scanner.ui.launch.run sees the frozen build and
keeps the data next to the exe (wwb_scanner/portable.py)."""
import os
import sys


def qt_folders(base):
    """Where Qt looks for its plugins and QML modules inside the build. 30.12.2026: the run-time hooks of
    PyInstaller, which did this, are Apache-2.0 and are left out (contents.py)."""
    for qt in (os.path.join(base, 'PySide6', 'Qt'), os.path.join(base, 'PySide6')):
        plugins, qml = os.path.join(qt, 'plugins'), os.path.join(qt, 'qml')
        if os.path.isdir(plugins):
            return {'QT_PLUGIN_PATH': plugins, 'QML_IMPORT_PATH': qml, 'QML2_IMPORT_PATH': qml}
    return {}


# Windows: the library of Visual C++ is not in the build (GPL v2, see msvc.py), the PC has to have it
VISUAL_CPP = 'https://aka.ms/vc14/vc_redist.x64.exe'
VISUAL_CPP_TEXT = (
    'WWB Scanner needs the Microsoft Visual C++ Redistributable (x64), version %(needed)s or newer.\n\n'
    '%(state)s\n\n'
    'It is free, comes from Microsoft and is installed once per PC:\n%(url)s\n\n'
    'Download it now? Install it, then start WWB Scanner again.')


def installed_version(name):
    """(14, 44) of a DLL of the system; (0, 0) when the file does not say; None when Windows does not find or
    load it."""
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.LoadLibraryExW.restype = wintypes.HMODULE
    kernel.LoadLibraryExW.argtypes = [wintypes.LPCWSTR, wintypes.HANDLE, wintypes.DWORD]
    kernel.GetModuleFileNameW.argtypes = [wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]
    handle = kernel.LoadLibraryExW(name, None, 0x800)           # LOAD_LIBRARY_SEARCH_SYSTEM32
    if not handle:
        return None
    path = ctypes.create_unicode_buffer(32768)
    kernel.GetModuleFileNameW(handle, path, len(path))
    info = ctypes.WinDLL('version')
    size = info.GetFileVersionInfoSizeW(path, None)
    data = ctypes.create_string_buffer(size or 1)
    if not size or not info.GetFileVersionInfoW(path, 0, size, data):
        return (0, 0)
    fixed, length = ctypes.c_void_p(), wintypes.UINT()
    if not info.VerQueryValueW(data, ctypes.c_wchar_p('\\'), ctypes.byref(fixed), ctypes.byref(length)):
        return (0, 0)
    high = ctypes.cast(fixed, ctypes.POINTER(wintypes.DWORD))[2]        # VS_FIXEDFILEINFO.dwFileVersionMS
    return high >> 16, high & 0xffff


def visual_cpp_problem(base, version_of=installed_version):
    """(text, may the program start all the same) or None. ``base``/visual_cpp.txt: the version, then the files."""
    try:
        with open(os.path.join(base, 'visual_cpp.txt'), encoding='ascii') as f:
            lines = f.read().split()
        needed = tuple(int(n) for n in lines[0].split('.'))
    except (OSError, ValueError, IndexError):
        return None                                     # not Windows, or a build made in another way
    found = {name: version_of(name) for name in lines[1:]}
    missing = sorted(name for name, version in found.items() if version is None)
    old = sorted(name for name, version in found.items() if version not in (None, (0, 0)) and version < needed)
    if not missing and not old:
        return None
    if missing:
        state = 'Not found on this PC: %s.' % ', '.join(missing)
    else:
        state = 'This PC has an older one: %s.' % ', '.join('%s %d.%d' % ((n,) + found[n]) for n in old)
    return VISUAL_CPP_TEXT % {'needed': lines[0], 'state': state, 'url': VISUAL_CPP}, not missing


def check_visual_cpp(base, args):
    """True: go on. Asks in a window of Windows itself; only a window start asks, --selftest and --version write."""
    found = visual_cpp_problem(base)
    if found is None:
        return True
    text, may_start = found
    if any(a.startswith('-') and a not in ('-platform', '-style') for a in args):
        if sys.stderr is not None:
            sys.stderr.write(text + '\n')
        return may_start
    import ctypes
    # MB_YESNO, warning sign, in front of the other windows; 6: Yes
    if ctypes.WinDLL('user32').MessageBoxW(None, text, 'WWB Scanner', 0x4 | 0x30 | 0x10000) == 6:
        os.startfile(VISUAL_CPP)
        return False
    return may_start


if getattr(sys, 'frozen', False):
    # set, not added to: folders of another Qt on this computer must not get in
    os.environ.update(qt_folders(getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))))

if __name__ == '__main__':
    if sys.platform == 'win32' and not check_visual_cpp(getattr(sys, '_MEIPASS', ''), sys.argv[1:]):
        sys.exit(1)
    from wwb_scanner.ui.launch import run
    sys.exit(run())
