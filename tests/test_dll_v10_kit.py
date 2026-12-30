"""The delivered folder of scanner-v10 (v8 plus patches 0011 and 0012) is complete and
consistent, has the functions of v8 and is known to qa_pc."""
import hashlib
import importlib.util
import io
import os
import re
import subprocess
import sys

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


# ------------------------------------------------ the installer at work (30.12.2026, before: tests of v7)

FAKE_LOADER = '''
import os


class _Info(object):
    restype = None

    def __call__(self):
        data = open(os.environ['FAKE_DLL'], 'rb').read()
        return b'... (scanner-v10) ...' if b'scanner-v10' in data else b'... (scanner-v8) ...'


class _Lib(object):
    rtlsdr_get_build_info = _Info()


def load():
    return _Lib()


def loaded_path(lib=None):
    return os.environ['FAKE_DLL']
'''


def _installer(tmp_path, dll):
    """run(*arguments) of install_dll.py in a venv of its own (it decides by sys.prefix whose DLL it is)."""
    venv = tmp_path / 'venv'
    subprocess.run([sys.executable, '-m', 'venv', '--without-pip', str(venv)], check=True, timeout=120)
    receivers = tmp_path / 'fake' / 'wwb_scanner' / 'receivers'
    receivers.mkdir(parents=True)
    (receivers.parent / '__init__.py').write_text('')
    (receivers / '__init__.py').write_text('')
    (receivers / 'librtlsdr.py').write_text(FAKE_LOADER)
    env = dict(os.environ, PYTHONPATH=str(tmp_path / 'fake'), FAKE_DLL=str(dll))

    def run(*args):
        r = subprocess.run([str(venv / 'bin' / 'python'), os.path.join(V10, 'install_dll.py')] + list(args),
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, timeout=60, cwd=str(tmp_path))
        return r.returncode, r.stdout.decode('utf-8', 'replace')
    return run


@pytest.mark.skipif(sys.platform == 'win32', reason='a venv with bin/python')
def test_install_over_v8_and_rollback(tmp_path):
    dll = tmp_path / 'venv' / 'Scripts2' / 'rtlsdr.dll'
    run = _installer(tmp_path, dll)
    dll.parent.mkdir()
    dll.write_bytes(b'old dll scanner-v8')
    code, out = run()
    assert code == 0 and 'OK - scanner-v10 installed' in out, out
    with open(DLL, 'rb') as f:
        assert dll.read_bytes() == f.read()
    assert (dll.parent / 'rtlsdr.dll.before-v10').read_bytes() == b'old dll scanner-v8'
    code, out = run()
    assert code == 0 and 'already installed' in out, out
    code, out = run('rollback')
    assert code == 0 and dll.read_bytes() == b'old dll scanner-v8', out


@pytest.mark.skipif(sys.platform == 'win32', reason='a venv with bin/python')
def test_never_changes_the_dll_of_another_python(tmp_path):
    """15.11.2026 on the PC: a venv of Python 3.13 found the DLL of Python 3.7 through PATH."""
    other = tmp_path / 'Python37' / 'Scripts' / 'librtlsdr.dll'
    run = _installer(tmp_path, other)
    other.parent.mkdir(parents=True)
    other.write_bytes(b'old dll scanner-v8')
    code, out = run()
    assert 'not in this Python' in out, out
    assert other.read_bytes() == b'old dll scanner-v8' and len(list(other.parent.iterdir())) == 1
    assert code == 1 and 'no place to install' in out, out             # Linux: no default place


def test_inside_prefix_rule():
    spec = importlib.util.spec_from_file_location('install_dll_v10', os.path.join(V10, 'install_dll.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    root = os.path.abspath(os.sep + 'env')
    assert m.inside(os.path.join(root, 'Scripts', 'rtlsdr.dll'), root)
    assert not m.inside(os.path.join(root + '-other', 'rtlsdr.dll'), root)
    assert not m.inside(os.path.join(os.path.dirname(root), 'Python37', 'Scripts', 'librtlsdr.dll'), root)
