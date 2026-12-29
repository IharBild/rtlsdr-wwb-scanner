"""The airspy.dll of the portable Windows build (drivers/libairspy): airspyone_host master with
the timeout on control requests, iqconverter_*.[ch] of v1.0.10 (the master ones may not be
redistributed), libusb 1.0.30. The Windows DLL is not loaded here."""
import os

from wwb_scanner.receivers import airspy

BASE = os.path.join(os.path.dirname(__file__), '..', 'drivers', 'libairspy')


def _read(name, mode='r'):
    kw = {} if 'b' in mode else {'encoding': 'utf-8'}
    with open(os.path.join(BASE, name), mode, **kw) as fh:
        return fh.read()


def test_the_dll_has_every_function_the_program_calls():
    dll = _read('x64/airspy.dll', 'rb')
    missing = [name for name in airspy.PROTOTYPES if name.encode() + b'\0' not in dll]
    assert not missing


def test_the_dll_is_the_master_build_with_libusb_1030():
    info = _read('x64/BUILD_INFO.txt')
    assert 'airspyone_host fc61ab6be57ed61f0e2bdd9c6dfae74cacef57d0' in info
    assert 'libusb v1.0.30' in info
    assert b'airspy_wwb_raw_io\0' in _read('x64/airspy.dll', 'rb')


def test_the_build_takes_only_files_that_may_be_redistributed():
    script = _read('build_all.sh')
    assert 'checkout -q "$MIT_TAG" -- libairspy/src/iqconverter_float.c' in script
    assert "grep -l 'exclusively as part'" in script
    assert 'MIT' in _read('LICENSE.libairspy')
