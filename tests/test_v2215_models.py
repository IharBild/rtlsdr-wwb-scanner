"""V22.15: RTL-SDR Blog V3 / V4 / V4L - the model is recognised, calibrations
of two models never mix, and what a model can not measure is said."""
import importlib.metadata
import io
import json
import os
import shutil
import subprocess
import sys

import pytest

from wwb_scanner import dongles, models, scan_dll
from wwb_scanner.scanner import gain_profile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

V4 = (models.TUNER_R828D, 'RTLSDRBlog', 'Blog V4')
V4L = (models.TUNER_R820T, 'RTLSDRBlog', 'Blog V4L')
V3 = (models.TUNER_R820T, 'Realtek', 'RTL2838UHIDIR')


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv('WWB_SCANNER_DATA', str(tmp_path))
    dongles.reset()
    yield tmp_path
    dongles.reset()


@pytest.mark.parametrize('args,key', [
    (V4, models.V4), (V4L, models.V4L), (V3, models.R820T),
    ((models.TUNER_R828D, 'Realtek', 'RTL2838UHIDIR'), models.R828D),
    # the driver compares the strings exactly
    ((models.TUNER_R828D, 'RTLSDRBlog', 'Blog V4L'), models.R828D),
    ((models.TUNER_R820T, 'RTLSDRBlog', 'Blog V4'), models.R820T),
    ((models.TUNER_R820T, 'rtlsdrblog', 'Blog V4L'), models.R820T),
    ((1, 'Realtek', 'x'), models.OTHER),
])
def test_classify(args, key):
    assert models.classify(*args).key == key


@pytest.mark.parametrize('args', [(0, 'a', 'b'), (None, 'a', 'b'), (5, None, 'b'), (5, 'a', None)])
def test_classify_unknown(args):
    assert models.classify(*args) is None


def test_open_warnings():
    assert models.open_warnings(None) == []
    for good in (V4, V4L, V3):
        assert models.open_warnings(models.classify(*good)) == []
    erased = models.classify(models.TUNER_R828D, 'Realtek', 'RTL2838UHIDIR')
    assert 'ALL FREQUENCIES ARE WRONG' in models.open_warnings(erased)[0]
    odd = models.classify(models.TUNER_R820T, 'RTLSDRBlog', 'Blog V4')
    assert 'upconverter' in models.open_warnings(odd)[0]


def test_scan_warnings():
    v3 = models.classify(*V3)
    assert 'direct sampling' in models.scan_warnings(v3, [(470, 480), (20, 30)])[0]
    assert models.scan_warnings(v3, [(24, 30)]) == []
    assert models.scan_warnings(v3, [(470, 694)]) == []
    for good in (V4, V4L):
        assert models.scan_warnings(models.classify(*good), [(0.5, 1766)]) == []
    assert models.scan_warnings(None, [(0.5, 30)]) == []


# ------------------------------------------------------- calibration folders

def _cal(name='gain_steps_fs2400k.json'):
    d = dongles.calibration_dir(create=True)
    path = os.path.join(d, name)
    with io.open(path, 'w', encoding='utf-8') as fh:
        fh.write(u'{}')
    return d


def test_two_models_with_one_serial_do_not_share(data):
    dongles.use('00000001', model='v4')
    first = _cal()
    dongles.use('00000001', model='r820t')
    second = dongles.calibration_dir()
    assert os.path.basename(first) == 'sn-00000001'
    assert os.path.basename(second) == 'sn-00000001+r820t'
    assert not os.path.exists(os.path.join(second, 'gain_steps_fs2400k.json'))
    assert dongles.active_model() == 'r820t'
    dongles.use('00000001', model='v4l')
    assert os.path.basename(dongles.calibration_dir()) == 'sn-00000001+v4l'
    dongles.use('00000001', model='v4')
    assert dongles.calibration_dir() == first


def test_last_model_is_remembered_after_a_restart(data):
    dongles.use('00000001', model='v4')
    dongles.use('00000001', model='v4l')
    dongles.reset()
    assert dongles.active_key() == 'sn-00000001+v4l'
    assert dongles.active_model() == 'v4l'
    # the library can not name the model: the last one of this serial
    dongles.use('00000001')
    assert dongles.active_key() == 'sn-00000001+v4l'


def test_registry_written_by_v2214_after_us(data):
    dongles.use('00000001', model='v4')
    dongles.use('00000001', model='v4l')
    reg = dongles.load_registry()
    reg['last'] = '7'                    # V22.14 changes 'last' only
    dongles._save_registry(reg)
    dongles.reset()
    assert dongles.active_key() == 'sn-7'


@pytest.mark.parametrize('note,model,folder', [
    ('R828D', 'v4', 'sn-00000001'),
    ('R828D', 'r820t', 'sn-00000001+r820t'),
    ('R828D', 'v4l', 'sn-00000001+v4l'),
    ('R820T', 'r820t', 'sn-00000001'),
    ('R820T', 'v4', 'sn-00000001+v4'),
    (None, 'r820t', 'sn-00000001'),
])
def test_calibrations_of_v2214(data, note, model, folder):
    dongles.use('00000001', note)        # as V22.14 registered it
    old = _cal()
    dongles.reset()
    dongles.use('00000001', model=model)
    assert os.path.basename(dongles.calibration_dir()) == folder
    assert os.path.exists(os.path.join(old, 'gain_steps_fs2400k.json'))


def test_files_before_v224_go_to_the_model_folder(data):
    root = dongles.calibration_root(create=True)
    with io.open(os.path.join(root, 'gain_profile.json'), 'w', encoding='utf-8') as fh:
        fh.write(u'{}')
    dongles.use('5', model='v4l')
    assert os.path.exists(os.path.join(dongles.calibration_dir(), 'gain_profile.json'))


def test_built_in_profile_says_when_it_is_another_model(data):
    dongles.use('00000001', model='v4')
    assert 'NOT on this model' not in gain_profile.suggest([(470, 694)], False)[1]
    dongles.use('00000001', model='v4l')
    assert 'NOT on this model' in gain_profile.suggest([(470, 694)], False)[1]


def test_identify_without_the_scanner_library():
    class Dev(object):
        dev_p = 1
    assert scan_dll.identify(Dev()) is None


# ------------------------------------------- the real driver on USB models

MOCKS = {
    'v4': [],
    'v3': [('0x74', '0x34'),
           # PLL status byte: an R820T driver wants VCO fine tune 2 (vco_power_ref), else it halves the divider
           ('0x5a, 0x00, 0x18', '0x5a, 0x00, 0x28'),
           ('"RTLSDRBlog" : idx == 2 ? "Blog V4"', '"Realtek" : idx == 2 ? "RTL2838UHIDIR"')],
    'v4l': [('0x74', '0x34'), ('"Blog V4"', '"Blog V4L"')],
    'r828d': [('"Blog V4"', '"Other"')],
}
EXPECT = {'v4': 'v4', 'v3': 'r820t', 'v4l': 'v4l', 'r828d': 'r828d'}


def _driver_sources():
    d, l = os.environ.get('DRV_V7_SRC'), os.environ.get('LIBUSB_SRC')
    if not d or not l or not shutil.which('gcc') or not sys.platform.startswith('linux'):
        return None
    return d, l


@pytest.mark.skipif(_driver_sources() is None, reason='set DRV_V7_SRC and LIBUSB_SRC, needs gcc')
@pytest.mark.parametrize('name', sorted(MOCKS))
def test_driver_on_the_model_of_each_dongle(tmp_path, name):
    try:                 # conftest puts a stub in sys.modules without a library
        importlib.metadata.version('pyrtlsdr')
    except importlib.metadata.PackageNotFoundError:
        pytest.skip('pyrtlsdr is not installed')
    d, l = _driver_sources()
    src = os.path.join(ROOT, 'drivers', 'rtlsdr-scanner-v7', 'source', 'model', 'mock_libusb.c')
    with io.open(src, encoding='utf-8') as fh:
        code = fh.read()
    for old, new in MOCKS[name]:
        assert old in code, old
        code = code.replace(old, new)
    mock = tmp_path / 'mock.c'
    mock.write_text(code, encoding='utf-8')
    tuners = [os.path.join(d, 'src', n) for n in os.listdir(os.path.join(d, 'src'))
              if n.startswith('tuner_') and n.endswith('.c')]
    subprocess.run(['gcc', '-O1', '-shared', '-fPIC', '-o', str(tmp_path / 'librtlsdr.so'),
                    '-I', os.path.join(d, 'include'), '-I', os.path.join(d, 'src'),
                    '-I', os.path.join(l, 'libusb'), os.path.join(d, 'src', 'librtlsdr.c')]
                   + tuners + [str(mock), '-lm'], check=True, timeout=300)
    env = dict(os.environ, LD_LIBRARY_PATH=str(tmp_path), WWB_SCANNER_DATA=str(tmp_path / 'data'),
               PYTHONPATH=os.pathsep.join([ROOT, os.environ.get('PYTHONPATH', '')]))
    r = subprocess.run([sys.executable, os.path.join(HERE, 'data', 'v2215_model_run.py')], env=env,
                       cwd=str(tmp_path), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=600)
    text = r.stdout.decode('utf-8', 'replace')
    assert r.returncode == 0, text[-3000:]
    out = json.loads(text.split('RESULT ', 1)[1].splitlines()[0])
    key = EXPECT[name]
    assert out['active_model'] == key
    assert out['tune_error_hz'] < 1000., out['tune_error_hz']      # the model tunes where it is told
    for part, (lo, hi) in (('hf', (20, 30)), ('pmse', (470, 480))):
        s = out[part]
        assert s['model'] == key and s['tiles'] > 0 and s['missing'] == 0, (part, s)
        assert s['lo'] <= lo + 0.1 and s['hi'] >= hi - 0.1, (part, s)
    hf = ' '.join(out['hf']['warnings'])
    pmse = ' '.join(out['pmse']['warnings'])
    assert ('direct sampling' in hf) == (name == 'v3'), hf
    assert 'direct sampling' not in pmse
    # the last line of the scan says it too (the status line shows only that)
    last = (out['hf']['warnings'] or [''])[-1]
    assert ('NOT RELIABLE' in last) == (name in ('v3', 'r828d')), hf
    assert ('ALL FREQUENCIES ARE WRONG' in pmse) == (name == 'r828d'), pmse
