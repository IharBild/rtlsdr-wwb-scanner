"""The WinUSB driver of the RTL-SDR dongle from inside the program (portable build for Windows):
which dongles need it, when the button is offered and what the helper program is told."""
import os
import sys

import pytest

from wwb_scanner import usb_driver as ud

COMPOSITE = ('USB\\VID_0BDA&PID_2838&REV_0100', 'usbccgp')
RECEIVER = 'USB\\VID_0BDA&PID_2838&REV_0100&MI_00'
SECOND = 'USB\\VID_0BDA&PID_2838&REV_0100&MI_01'


@pytest.mark.parametrize('service', ['', 'RTL2832UUSB', 'usbser'])
def test_a_receiver_without_a_libusb_driver_needs_one(service):
    assert ud.needs_driver([COMPOSITE, (RECEIVER, service)])


@pytest.mark.parametrize('service', ['WinUSB', 'winusb', 'libusbK', 'libusb0'])
def test_a_receiver_with_a_libusb_driver_needs_nothing(service):
    # the second interface stays without a driver and must not ask for one
    assert not ud.needs_driver([COMPOSITE, (RECEIVER, service), (SECOND, '')])


def test_nothing_plugged_in_or_other_devices_need_nothing():
    assert not ud.needs_driver([])
    assert not ud.needs_driver([('USB\\VID_1D50&PID_60A1&REV_0100', ''),          # Airspy
                                ('USB\\VID_046D&PID_C52B&MI_00', 'HidUsb'),
                                (SECOND, ''), COMPOSITE])


def test_the_dongle_that_is_not_composite_and_the_2832():
    assert ud.needs_driver([('USB\\VID_0BDA&PID_2832&REV_0100', '')])


def test_one_ready_and_one_new_dongle_need_the_driver():
    assert ud.needs_driver([(RECEIVER, 'WinUSB'), (RECEIVER, '')])


def test_the_helper_is_only_in_the_frozen_windows_program(tmp_path):
    exe = tmp_path / 'wwb_scanner.exe'
    helper = tmp_path / 'usb-driver' / 'wwb_usb_driver.exe'
    helper.parent.mkdir()
    helper.write_bytes(b'MZ')
    assert ud.helper_path('win32', True, str(exe)) == str(helper)
    assert ud.helper_path('win32', False, str(exe)) is None          # pip install: no helper
    assert ud.helper_path('darwin', True, str(exe)) is None
    assert ud.helper_path('linux', True, str(exe)) is None
    helper.unlink()
    assert ud.helper_path('win32', True, str(exe)) is None


def test_the_helper_is_told_to_ask_nothing_and_to_log(tmp_path):
    log = str(tmp_path / 'my logs' / 'usb_driver.log')
    assert ud.helper_arguments(log) == '--quiet --log "%s"' % log


def test_the_exit_codes_are_those_of_the_helper():
    """One list in the C program and one here."""
    src = os.path.join(os.path.dirname(__file__), os.pardir, 'drivers', 'winusb-helper',
                       'wwb_usb_driver.c')
    with open(src, encoding='utf-8') as fh:
        text = fh.read()
    import re
    found = {name: int(n) for name, n in re.findall(r'^\s*RC_(\w+) = (\d+)', text, re.M)}
    assert found == {name: getattr(ud, name) for name in found}
    assert set(found) == {'OK', 'ALREADY', 'NO_DONGLE', 'NOT_ADMIN', 'FAILED', 'CANCELLED', 'USAGE'}


def test_the_helper_takes_only_the_receiver_interface_of_the_dongle():
    """It runs with administrator rights: no VID, PID or folder from the command line."""
    src = os.path.join(os.path.dirname(__file__), os.pardir, 'drivers', 'winusb-helper',
                       'wwb_usb_driver.c')
    with open(src, encoding='utf-8') as fh:
        text = fh.read()
    assert '0x0BDA' in text and '0x2838' in text and '0x2832' in text
    assert '--vid' not in text and '--pid' not in text and '--dest' not in text


@pytest.mark.skipif(sys.platform == 'win32', reason='Linux and macOS')
def test_without_windows_nothing_is_listed():
    assert ud.present_usb_devices() == []


def test_the_helper_guards_itself_as_an_administrator_program():
    """It starts from a folder the user can write to: libraries loaded by name come from System32
    only; the log is opened only as a *.log file, also in a folder with non-ANSI letters."""
    src = os.path.join(os.path.dirname(__file__), os.pardir, 'drivers', 'winusb-helper',
                       'wwb_usb_driver.c')
    with open(src, encoding='utf-8') as fh:
        text = fh.read()
    assert 'SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32)' in text
    assert '_wfopen' in text and 'L".log"' in text
