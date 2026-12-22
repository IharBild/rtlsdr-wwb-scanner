"""21.12.2026 (ARCH-7): reading the list of receivers runs in the window thread (when the Receiver window opens,
on "refresh" and at Start). A dongle or driver that does not answer there froze the whole window for good;
now every driver call of the listing has a time limit, and the Qt properties of a list entry are set in the
window thread only (the dongle is read in a helper thread). No device is used."""
from test_v181 import _isolated

_PRE = """
    import threading, time
    from wwb_scanner.ui.pyside import device_config as DC
    from wwb_scanner.ui.pyside.qt import QtCore

    main_thread = threading.get_ident()
    release = threading.Event()
    DC.LIST_TIMEOUT_S = 0.4
    DC.airspy_serials = lambda: []

    class R(object):
        serials = ['A']
        hang_list = False
        hang_open = False
        read_thread = []
        def __init__(self, index=None, device_serial=None):
            if R.hang_open:
                release.wait(30)
            self.gain_values = [0, 297]
        @classmethod
        def get_device_serial_addresses(cls):
            if cls.hang_list:
                release.wait(30)
            return list(cls.serials)
        def get_tuner_type(self):
            R.read_thread.append(threading.get_ident())
            return 6
        def close(self):
            pass
    DC.RtlSdr = R
    app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])

    def finish():
        # let the abandoned helper threads end: one that wakes while Python shuts down can crash the process
        release.set()
        for t in threading.enumerate():
            if t.name == 'wwb-usb-call':
                t.join(10)

    def timed(fn):
        t0 = time.monotonic(); fn(); return time.monotonic() - t0
"""


def test_a_listing_that_hangs_gives_up_and_keeps_the_list():
    _isolated(_PRE + """
    lst = DC.DeviceInfoList()
    lst._on_update_devices()
    assert sorted(lst._devices) == [0], lst._devices
    R.hang_list = True
    took = timed(lst._on_update_devices)
    assert took < 3, took
    assert sorted(lst._devices) == [0], 'the list must stay as it was'
    finish()
    print('ALL_OK')
    """)


def test_a_dongle_that_hangs_while_it_is_read_does_not_hold_the_window():
    _isolated(_PRE + """
    R.hang_open = True
    lst = DC.DeviceInfoList()
    took = timed(lst._on_update_devices)
    assert took < 3, took
    assert lst._devices == {}, lst._devices
    finish()
    print('ALL_OK')
    """)


def test_an_airspy_listing_that_hangs_gives_up():
    _isolated(_PRE + """
    def hang():
        release.wait(30)
        return ['X']
    DC.airspy_serials = hang
    lst = DC.DeviceInfoList()
    took = timed(lst._on_update_devices)
    assert took < 3, took
    finish()
    print('ALL_OK')
    """)


def test_the_dongle_is_read_in_a_helper_thread_and_the_entry_is_set_in_the_window_thread():
    _isolated(_PRE + """
    lst = DC.DeviceInfoList()
    lst._on_update_devices()
    info = lst._devices[0]
    assert info.tuner_type and info.gains == [0.0, 29.7], (info.tuner_type, info.gains)
    assert R.read_thread and all(t != main_thread for t in R.read_thread), 'the dongle was read in the window thread'
    # the properties are set in the window thread: a signal is delivered directly to a slot of this thread
    got = []
    info2 = DC.DeviceInfo()
    info2._n_tuner_type.connect(lambda: got.append(threading.get_ident()))
    info2.get_info_from_device_index(0)
    assert got and all(t == main_thread for t in got), got
    print('ALL_OK')
    """)
