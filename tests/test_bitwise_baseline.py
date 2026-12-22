"""V23 stage 1: the RTL-SDR results stay bit for bit those of v22.14
(tests/bitwise_scenarios.py: how the reference is made)."""
import platform

import numpy as np
import pytest

import bitwise_scenarios as B
from wwb_scanner.utils import dbmath


def test_digest_sees_one_changed_bit():
    a = np.linspace(-100., -50., 1001)
    b = a.copy()
    b[500] = np.nextafter(b[500], 0.)
    assert B.digest(a) != B.digest(b)
    assert B.digest(a) != B.digest(a[:-1])
    assert B.digest(a) == B.digest(a.copy())


@pytest.mark.parametrize('name', ['uhf_raw', 'uhf_clean_autogain', 'vhf_clean',
                                  'overload_images', 'peak_check', 'band_gain',
                                  'hf_low', 'uhf_rate_2560', 'two_ranges'])
def test_bitwise_scenario(name, monkeypatch, tmpdir):
    key = B.platform_key()
    ref = B.load_reference().get(key)
    if ref is None:
        pytest.skip('no bitwise reference for %s: see tests/bitwise_scenarios.py' % key)
    if name not in ref['scenarios'] and name in B.CHANGED:
        pytest.skip('%s was changed on purpose and is not measured on %s yet: '
                    'python tests/bitwise_scenarios.py --write-changed' % (name, key))
    assert name in ref['scenarios'], 'the reference of %s has no scenario %s' % (key, name)
    arrays = {}
    result = B.run(name, monkeypatch, tmpdir, arrays)
    expected = ref['scenarios'][name]
    if platform.system() == 'Windows' and B.only_pow_differs(result, expected, arrays):
        return
    assert result == expected


def test_only_the_pow_of_the_system_may_differ():
    """Windows computes 10 ** x differently from one version to another (CI and
    the PC of the owner): magnitude then differs although every level is bit
    for bit the same. Nothing else is let through."""
    dbfs = np.linspace(-110., -20., 501)
    arrays = {'dbFS': dbfs, 'magnitude': dbmath.from_dB(dbfs)}
    result = {'points': 501, 'dbFS': 'a', 'magnitude': 'here'}
    elsewhere = dict(result, magnitude='there')
    assert B.only_pow_differs(result, elsewhere, arrays)
    assert not B.only_pow_differs(result, dict(elsewhere, dbFS='b'), arrays)
    assert not B.only_pow_differs(result, dict(elsewhere, points=500), arrays)
    one_bit = arrays['magnitude'].copy()
    one_bit[7] = np.nextafter(one_bit[7], 1.)
    assert not B.only_pow_differs(result, elsewhere, dict(arrays, magnitude=one_bit))


def test_every_scenario_is_tested():
    marks = test_bitwise_scenario.pytestmark
    names = next(m.args[1] for m in marks if m.name == 'parametrize')
    assert sorted(names) == sorted(B.scenarios())


def test_key_names_platform_numpy_and_instructions():
    key = B.platform_key()
    assert np.__version__ in key and key.endswith(B.cpu_features())
