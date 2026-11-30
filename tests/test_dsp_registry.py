"""V23 stage 8b, item 1: the processing engine is chosen from a registry."""
import ast
import inspect

import numpy as np
import pytest

import sim
from wwb_scanner.scanner import config, dsp, psd, windows
from wwb_scanner.scanner import sample_processing as sp


def _noise(n, seed=3):
    r = np.random.default_rng(seed)
    return (r.standard_normal(n) + 1j * r.standard_normal(n)) * 0.2


def test_reference_is_the_default_and_bit_for_bit():
    be = dsp.get_backend()
    assert be is dsp.get_backend('reference') and be.name == 'reference'
    x = _noise(20000)
    w = windows.get_window('hann', 96)
    for a, b in zip(be.welch(x, 2.4e6, w, 96), psd.welch(x, 2.4e6, w, 96)):
        assert np.array_equal(a, b)
    y = be.iq_to_complex(x.astype(np.complex64))
    assert y.dtype == np.complex128 and np.array_equal(y, x.astype(np.complex64))
    assert be.iq_to_complex(x) is x
    z = np.array([1. + 0j, 0.2j, 0.1, 0.])
    assert be.clip_ratio(z) == sp.clip_ratio(z) == 0.25
    assert be.clip_ratio(z, 0.15) == sp.clip_ratio(z, 0.15) == 0.5


def test_unknown_engine_is_named():
    with pytest.raises(dsp.UnknownBackend) as e:
        dsp.get_backend('turbo')
    assert "'turbo'" in str(e.value) and 'reference' in str(e.value)


def test_engine_is_not_stored_unless_it_is_set():
    c = config.ScanConfig()
    assert c.processing.backend is None and 'backend' not in c.processing._serialize()
    assert 'dsp_threads' not in c.processing._serialize()
    assert set(config.raw_processing()) == set(config.ProcessingConfig.DEFAULTS)
    c.processing.backend = 'reference'
    assert config.ScanConfig(c._serialize()).processing.backend == 'reference'


@pytest.mark.parametrize('key, value, word', [('backend', 'turbo', 'turbo'),
                                              ('dsp_threads', 0, 'dsp_threads'),
                                              ('dsp_threads', 1.5, 'dsp_threads')])
def test_check_refuses_a_wrong_setting(key, value, word):
    c = config.ScanConfig()
    c.processing[key] = value
    assert word in c.check()


def test_sample_processing_calls_the_engine_only_through_the_registry():
    tree = ast.parse(inspect.getsource(sp))
    calls = [ast.unparse(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)]
    assert '_psd.welch' not in calls
    assert 'clip_ratio' not in calls


class Spy(dsp.ReferenceBackend):
    name = 'spy'
    seen = None

    def __init__(self, threads=1):
        self.seen = Spy.seen = {'welch': 0, 'clip': 0, 'iq': 0, 'threads': threads}

    def welch(self, *a, **k):
        self.seen['welch'] += 1
        return super().welch(*a, **k)

    def clip_ratio(self, *a):
        self.seen['clip'] += 1
        return super().clip_ratio(*a)

    def iq_to_complex(self, iq):
        self.seen['iq'] += 1
        return super().iq_to_complex(iq)


def test_a_scan_uses_the_engine_of_the_settings(monkeypatch, tmpdir):
    monkeypatch.setitem(dsp.BACKENDS, 'spy', Spy)
    monkeypatch.setattr(dsp, '_made', {})
    real = sim.make_config

    def pick(*a, **k):
        conf = real(*a, **k)
        conf['processing'].update(backend='spy', dsp_threads=2)
        return conf
    monkeypatch.setattr(sim, 'make_config', pick)
    scanner, _, _ = sim.run_scan(monkeypatch, tmpdir, 470, 476)
    n = len(scanner.sample_collection.sample_sets)
    assert Spy.seen['welch'] >= n and Spy.seen['clip'] >= n and Spy.seen['iq'] >= n
    assert Spy.seen['threads'] == 2
