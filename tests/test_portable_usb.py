"""The portable build for Windows carries the Airspy library and the helper that installs the
dongle driver, each where the program looks for it, with its licence."""
import hashlib
import importlib.util
import os
import sys

import pytest

from wwb_scanner import usb_driver
from wwb_scanner.receivers import airspy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def build_module():
    spec = importlib.util.spec_from_file_location(
        'portable_build_usb', os.path.join(ROOT, 'tools', 'portable', 'build.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope='module')
def placed():
    """{place in the program folder: file of the repository}"""
    return {dest.replace('\\', '/'): src for src, dest in build_module().WINDOWS_EXTRAS}


def test_the_airspy_library_is_where_the_program_looks_first(placed, monkeypatch, tmp_path):
    monkeypatch.setattr(sys, 'prefix', str(tmp_path / '_internal'))
    first = airspy.library_candidates('win32', {})[0]
    assert os.path.relpath(first, str(tmp_path)).replace('\\', '/') in placed


def test_the_helper_is_where_the_program_looks(placed, tmp_path):
    for dest in placed:
        p = tmp_path / dest
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b'x')
    found = usb_driver.helper_path('win32', True, str(tmp_path / 'wwb_scanner.exe'))
    assert found is not None


def test_the_licences_go_with_the_binaries(placed):
    names = {os.path.basename(d) for d in placed}
    assert {'LICENSE.libairspy', 'COPYING.libwdi.LGPL-3.0', 'COPYING.GPL-3.0'} <= names


def test_every_file_is_in_the_repository(placed):
    for src in placed.values():
        assert os.path.getsize(src) > 0, src


@pytest.mark.parametrize('folder', ['libairspy', 'winusb-helper'])
def test_the_binaries_are_those_of_the_checksums(folder):
    base = os.path.join(ROOT, 'drivers', folder)
    with open(os.path.join(base, 'SHA256SUMS.txt'), encoding='ascii') as fh:
        sums = [line.split() for line in fh if line.strip()]
    assert sums
    for digest, name in sums:
        with open(os.path.join(base, name.lstrip('*')), 'rb') as fh:
            assert hashlib.sha256(fh.read()).hexdigest() == digest, name


def test_the_selftest_reports_what_the_windows_build_needs(monkeypatch):
    from wwb_scanner.ui import selftest
    lines = []

    def line(status, what, detail=''):
        lines.append((status, what, detail))
    monkeypatch.setattr(usb_driver, 'helper_path', lambda: None)

    def missing():
        raise airspy.AirspyNotAvailable('libairspy was not found')
    monkeypatch.setattr(airspy, 'load_library', missing)
    assert selftest.windows_extras(line) is False
    assert [s for s, _, _ in lines] == ['FAIL', 'FAIL']
    lines.clear()
    monkeypatch.setattr(usb_driver, 'helper_path', lambda: r'C:\x\usb-driver\wwb_usb_driver.exe')
    monkeypatch.setattr(airspy, 'load_library', lambda: object())
    assert selftest.windows_extras(line) is True
    assert [s for s, _, _ in lines] == ['OK', 'OK']
