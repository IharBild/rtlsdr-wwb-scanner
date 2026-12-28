"""The delivered folder of scanner-v10 (v8 plus patches 0011 and 0012) is complete and
consistent, has the functions of v8 and is known to qa_pc."""
import hashlib
import importlib.util
import io
import os
import re

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
DRIVERS = os.path.join(os.path.dirname(HERE), 'drivers')
V8 = os.path.join(DRIVERS, 'rtlsdr-scanner-v8')
V10 = os.path.join(DRIVERS, 'rtlsdr-scanner-v10')
DLL = os.path.join(V10, 'x64', 'rtlsdr.dll')

pytestmark = pytest.mark.skipif(not os.path.isdir(V10), reason='no drivers/rtlsdr-scanner-v10 in this copy')


def _sha(p):
    with open(p, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def _names(path):
    with open(path, 'rb') as f:
        return set(re.findall(rb'(?<=\x00)(rtlsdr_[a-z0-9_]+)(?=\x00)', f.read()))


def test_sha256sums_match():
    listed = set()
    with io.open(os.path.join(V10, 'SHA256SUMS.txt'), encoding='utf-8') as f:
        for line in f:
            h, name = line.split(None, 1)
            assert _sha(os.path.join(V10, name.strip())) == h, name
            listed.add(os.path.normpath(name.strip()))
    on_disk = {os.path.relpath(os.path.join(d, n), V10)
               for d, _, names in os.walk(V10) if '__pycache__' not in d
               for n in names if n != 'SHA256SUMS.txt'}
    assert listed == on_disk


def test_dll_is_v10_with_the_functions_of_v8():
    with open(DLL, 'rb') as f:
        data = f.read()
    assert b'(scanner-v10)' in data and b'libusb 1.0.30' in data and b'ac3bcf3' in data
    assert b'scanner-v8' not in data          # the v8 installer must not take it for v8
    # 'rtlsdr_gpio_read' is the name in the message of a static function, not an export
    v8 = _names(os.path.join(V8, 'x64', 'rtlsdr.dll'))
    assert _names(DLL) - {b'rtlsdr_gpio_read'} - v8 == {b'rtlsdr_get_write_failures'} and v8 <= _names(DLL)


def test_the_v8_patches_are_unchanged():
    a = sorted(os.listdir(os.path.join(V8, 'source', 'patches')))
    b = sorted(os.listdir(os.path.join(V10, 'source', 'patches')))
    assert b[:len(a)] == a and [n[:5] for n in b[len(a):]] == ['0011-', '0012-']
    for n in a:
        assert _sha(os.path.join(V8, 'source', 'patches', n)) == _sha(os.path.join(V10, 'source', 'patches', n)), n


def test_build_info_and_qa_pc_know_this_dll():
    h = _sha(DLL)
    with io.open(os.path.join(V10, 'source', 'BUILD_INFO.txt'), encoding='utf-8') as f:
        assert '%s  rtlsdr.dll' % h in f.read()
    with io.open(os.path.join(os.path.dirname(HERE), 'tools', 'qa_pc.py'), encoding='utf-8') as f:
        assert "'%s': 'scanner-v10" % h in f.read()


def test_installer_installs_v10():
    spec = importlib.util.spec_from_file_location('install_dll_v10', os.path.join(V10, 'install_dll.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.TAG == 'scanner-v10' and m.SUFFIX == '.before-v10' and m.NEW == DLL
