"""V23 stage 1: the RTL-SDR results stay bit for bit those of v22.14
(tests/bitwise_scenarios.py: how the reference is made)."""
import numpy as np
import pytest

import bitwise_scenarios as B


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
    assert name in ref['scenarios'], 'the reference of %s has no scenario %s' % (key, name)
    assert B.run(name, monkeypatch, tmpdir) == ref['scenarios'][name]


def test_every_scenario_is_tested():
    marks = test_bitwise_scenario.pytestmark
    names = next(m.args[1] for m in marks if m.name == 'parametrize')
    assert sorted(names) == sorted(B.scenarios())


def test_key_names_platform_numpy_and_instructions():
    key = B.platform_key()
    assert np.__version__ in key and key.endswith(B.cpu_features())
