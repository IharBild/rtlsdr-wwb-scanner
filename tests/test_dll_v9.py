"""DLL scanner-v9 (owner 22.12.2026): scanner-v8 plus patch 0010 - LNA, mixer
and VGA gain set separately. A trial build for Windows; v8 stays the default.
The delivered folder is complete and consistent, has every function of v8 and
the two new ones, and the installer goes from v8 to v9 and back."""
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
V9 = os.path.join(DRIVERS, 'rtlsdr-scanner-v9')
DLL = os.path.join(V9, 'x64', 'rtlsdr.dll')

pytestmark = pytest.mark.skipif(not os.path.isdir(V9), reason='no drivers/rtlsdr-scanner-v9 in this copy')


def _sha(p):
    with open(p, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def _names(path):
    data = open(path, 'rb').read()
    return set(re.findall(rb'(?<=\x00)(rtlsdr_[a-z0-9_]+)(?=\x00)', data))


def test_sha256sums_match():
    listed = set()
    with io.open(os.path.join(V9, 'SHA256SUMS.txt'), encoding='utf-8') as f:
        for line in f:
            h, name = line.split(None, 1)
            assert _sha(os.path.join(V9, name.strip())) == h, name
            listed.add(os.path.normpath(name.strip()))
    on_disk = {os.path.relpath(os.path.join(d, n), V9)
               for d, _, names in os.walk(V9) if '__pycache__' not in d
               for n in names if n != 'SHA256SUMS.txt'}
    assert listed == on_disk


def test_dll_is_v9_and_the_v8_installer_does_not_take_it_for_v8():
    data = open(DLL, 'rb').read()
    assert b'(scanner-v9)' in data and b'libusb 1.0.30' in data
    assert b'068a7cf' in data                      # the driver revision
    assert b'scanner-v8' not in data


def test_every_function_of_v8_and_the_two_new_ones():
    v8, v9 = _names(os.path.join(V8, 'x64', 'rtlsdr.dll')), _names(DLL)
    assert v9 - v8 == {b'rtlsdr_set_tuner_gain_ext', b'rtlsdr_get_tuner_gain_ext'}
    assert v8 <= v9


def test_the_v8_patches_are_unchanged():
    a = sorted(os.listdir(os.path.join(V8, 'source', 'patches')))
    b = sorted(os.listdir(os.path.join(V9, 'source', 'patches')))
    assert b[:len(a)] == a and len(b) == len(a) + 1 and b[-1].startswith('0010-')
    for n in a:
        assert _sha(os.path.join(V8, 'source', 'patches', n)) == _sha(os.path.join(V9, 'source', 'patches', n)), n


def test_model_results_say_the_29_steps_are_unchanged():
    text = io.open(os.path.join(V9, 'source', 'model', 'model_results.txt'), encoding='utf-8').read()
    assert 'T16 29 steps        : 29 steps, 0 differ' in text


def test_build_info_and_qa_pc_know_this_dll():
    h = _sha(DLL)
    info = io.open(os.path.join(V9, 'source', 'BUILD_INFO.txt'), encoding='utf-8').read()
    assert '%s  rtlsdr.dll' % h in info
    qa = io.open(os.path.join(os.path.dirname(HERE), 'tools', 'qa_pc.py'), encoding='utf-8').read()
    assert "'%s': 'scanner-v9" % h in qa


FAKE_RTLSDR = '''
import os
class _F(object):
    def __call__(self):
        data = open(self.path, 'rb').read()
        for tag in (b'scanner-v9', b'scanner-v8'):
            if tag in data:
                return b'... (' + tag + b') ...'
        return b'... scanner-v4 ...'
class _Lib(object):
    pass
librtlsdr = _Lib()
librtlsdr._name = os.environ['FAKE_DLL']
f = _F(); f.path = os.environ['FAKE_DLL']
librtlsdr.rtlsdr_get_build_info = f
'''


@pytest.mark.skipif(sys.platform == 'win32', reason='uses a fake pyrtlsdr (Linux path lookup)')
def test_install_over_v8_and_rollback(tmpdir):
    venv = tmpdir.join('venv')
    subprocess.run([sys.executable, '-m', 'venv', '--without-pip', str(venv)], check=True, timeout=120)
    py = str(venv.join('bin', 'python'))
    pkg = tmpdir.mkdir('fake').mkdir('rtlsdr')
    pkg.join('__init__.py').write('from .librtlsdr import librtlsdr\n')
    pkg.join('librtlsdr.py').write(FAKE_RTLSDR)
    dll = venv.mkdir('Scripts2').join('rtlsdr.dll')
    v8 = open(os.path.join(V8, 'x64', 'rtlsdr.dll'), 'rb').read()
    dll.write_binary(v8)
    env = dict(os.environ, PYTHONPATH=str(tmpdir.join('fake')), FAKE_DLL=str(dll))

    def run(*a):
        r = subprocess.run([py, os.path.join(V9, 'install_dll.py')] + list(a), stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, env=env, timeout=60)
        return r.returncode, r.stdout.decode('utf-8', 'replace')
    rc, out = run()
    assert rc == 0 and 'OK - scanner-v9 installed' in out, out
    assert dll.read_binary() == open(DLL, 'rb').read()
    assert dll.dirpath().join('rtlsdr.dll.before-v9').read_binary() == v8
    rc, out = run('rollback')
    assert rc == 0 and dll.read_binary() == v8, out


def test_installer_tags():
    spec = importlib.util.spec_from_file_location('install_dll_v9', os.path.join(V9, 'install_dll.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.TAG == 'scanner-v9' and m.SUFFIX == '.before-v9'
    assert m.NEW == DLL
