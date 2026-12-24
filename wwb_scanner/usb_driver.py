"""The WinUSB driver of the RTL-SDR dongle, from inside the portable program for Windows.

Windows gives a new dongle no driver librtlsdr can use (or a TV driver); until now it was set by
hand with Zadig. The portable build carries ``usb-driver\\wwb_usb_driver.exe``
(drivers/winusb-helper): it changes the driver of the receiver interface of the dongle and of
nothing else, with administrator rights that Windows asks the user for. This module finds out
whether a dongle needs it, starts it and reads its exit code. Nothing here opens the dongle.

The Airspy needs no driver: Windows installs WinUSB for it by itself.
"""
import os
import sys

# exit codes of the helper (the same list in wwb_usb_driver.c)
OK, ALREADY, NO_DONGLE, NOT_ADMIN, FAILED, CANCELLED, USAGE = range(7)

_RECEIVERS = ('VID_0BDA&PID_2838', 'VID_0BDA&PID_2832')
_USABLE = ('winusb', 'libusbk', 'libusb0')       # librtlsdr (libusb) can open these
_COMPOSITE = 'usbccgp'                           # the parent of the two interfaces


def _is_receiver(hardware_id):
    """The interface that receives: interface 0 of the dongle, or the whole of a simple one."""
    hw = hardware_id.upper()
    if not any(hw.startswith('USB\\' + ids) for ids in _RECEIVERS):
        return False
    return '&MI_' not in hw or '&MI_00' in hw


def needs_driver(devices):
    """True when a plugged in dongle has no driver the program can use.
    ``devices``: (hardware id, driver service name) of the USB devices present."""
    return any(_is_receiver(hw) and (service or '').lower() not in _USABLE + (_COMPOSITE,)
               for hw, service in devices)


def helper_path(platform=None, frozen=None, executable=None):
    """The helper of the portable build for Windows, or None."""
    platform = sys.platform if platform is None else platform
    frozen = getattr(sys, 'frozen', False) if frozen is None else frozen
    if platform != 'win32' or not frozen:
        return None
    path = os.path.join(os.path.dirname(executable or sys.executable),
                        'usb-driver', 'wwb_usb_driver.exe')
    return path if os.path.isfile(path) else None


def helper_arguments(log):
    # quiet: the program has asked the question itself, in the language of the window
    return '--quiet --log "%s"' % log


def present_usb_devices():
    """(hardware id, driver service name) of every USB device that is plugged in.
    Windows only (SetupAPI); [] elsewhere or when Windows does not answer."""
    if sys.platform != 'win32':
        return []
    import ctypes
    from ctypes import wintypes

    class DevInfo(ctypes.Structure):             # SP_DEVINFO_DATA
        _fields_ = [('cbSize', wintypes.DWORD), ('ClassGuid', ctypes.c_byte * 16),
                    ('DevInst', wintypes.DWORD), ('Reserved', ctypes.c_void_p)]

    api = ctypes.WinDLL('setupapi', use_last_error=True)
    get_devs = api.SetupDiGetClassDevsW
    get_devs.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD]
    get_devs.restype = ctypes.c_void_p
    enum = api.SetupDiEnumDeviceInfo
    enum.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(DevInfo)]
    enum.restype = wintypes.BOOL
    prop = api.SetupDiGetDeviceRegistryPropertyW
    prop.argtypes = [ctypes.c_void_p, ctypes.POINTER(DevInfo), wintypes.DWORD,
                     ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p, wintypes.DWORD,
                     ctypes.POINTER(wintypes.DWORD)]
    prop.restype = wintypes.BOOL
    destroy = api.SetupDiDestroyDeviceInfoList
    destroy.argtypes = [ctypes.c_void_p]
    destroy.restype = wintypes.BOOL

    DIGCF_PRESENT, DIGCF_ALLCLASSES = 0x2, 0x4
    SPDRP_HARDWAREID, SPDRP_SERVICE = 0x1, 0x4
    handle = get_devs(None, 'USB', None, DIGCF_PRESENT | DIGCF_ALLCLASSES)
    if handle is None or handle == ctypes.c_void_p(-1).value:
        return []

    def text(info, which):
        buf = ctypes.create_unicode_buffer(2048)
        if not prop(handle, ctypes.byref(info), which, None, buf,
                    ctypes.sizeof(buf) - 4, None):
            return ''                            # no driver: no service name
        return buf.value                         # of a list of ids the first, most exact one

    found = []
    try:
        index = 0
        while True:
            info = DevInfo()
            info.cbSize = ctypes.sizeof(info)
            if not enum(handle, index, ctypes.byref(info)):
                break
            index += 1
            found.append((text(info, SPDRP_HARDWAREID), text(info, SPDRP_SERVICE)))
    finally:
        destroy(handle)
    return found


class Run:
    """The helper started with administrator rights (Windows asks the user first).

    ``poll()`` gives None while it works, then its exit code; nothing blocks
    the window while it does."""

    def __init__(self, helper, log):
        import ctypes
        from ctypes import wintypes

        class ShellExecuteInfo(ctypes.Structure):
            _fields_ = [('cbSize', wintypes.DWORD), ('fMask', wintypes.ULONG),
                        ('hwnd', wintypes.HWND), ('lpVerb', wintypes.LPCWSTR),
                        ('lpFile', wintypes.LPCWSTR), ('lpParameters', wintypes.LPCWSTR),
                        ('lpDirectory', wintypes.LPCWSTR), ('nShow', ctypes.c_int),
                        ('hInstApp', wintypes.HINSTANCE), ('lpIDList', ctypes.c_void_p),
                        ('lpClass', wintypes.LPCWSTR), ('hkeyClass', wintypes.HKEY),
                        ('dwHotKey', wintypes.DWORD), ('hIcon', wintypes.HANDLE),
                        ('hProcess', wintypes.HANDLE)]

        shell = ctypes.WinDLL('shell32', use_last_error=True)
        self._kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        execute = shell.ShellExecuteExW
        execute.argtypes = [ctypes.POINTER(ShellExecuteInfo)]
        execute.restype = wintypes.BOOL
        wait = self._kernel.WaitForSingleObject
        wait.argtypes, wait.restype = [wintypes.HANDLE, wintypes.DWORD], wintypes.DWORD
        code = self._kernel.GetExitCodeProcess
        code.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        code.restype = wintypes.BOOL
        close = self._kernel.CloseHandle
        close.argtypes, close.restype = [wintypes.HANDLE], wintypes.BOOL

        info = ShellExecuteInfo()
        info.cbSize = ctypes.sizeof(info)
        info.fMask = 0x40 | 0x100        # SEE_MASK_NOCLOSEPROCESS | SEE_MASK_NOASYNC
        info.lpVerb = 'runas'            # the Windows question for administrator rights
        info.lpFile = helper
        info.lpParameters = helper_arguments(log)
        info.nShow = 0                   # SW_HIDE: no console window
        self._result = None
        self._process = None
        if execute(ctypes.byref(info)):
            self._process = info.hProcess
        else:
            error = ctypes.get_last_error()
            self._result = CANCELLED if error == 1223 else FAILED    # ERROR_CANCELLED

    def poll(self):
        if self._result is not None or self._process is None:
            return self._result
        import ctypes
        from ctypes import wintypes
        if self._kernel.WaitForSingleObject(self._process, 0) == 0x102:      # WAIT_TIMEOUT
            return None
        code = wintypes.DWORD()
        ok = self._kernel.GetExitCodeProcess(self._process, ctypes.byref(code))
        self._kernel.CloseHandle(self._process)
        self._process = None
        self._result = code.value if ok else FAILED
        return self._result
