"""V23.1: after a scan with strong carriers on the air (user's antenna scan,
03.12.2026, 0.5-1766 MHz) the window stood at "0:01 left" for 60-80 s and the
watchdog warned: finish_low_gain() worked out the same reference floor again
for every tile next to a carrier. The answer must not change, the work must."""
import types

import numpy as np

import sim                                  # noqa: F401  (the tests dir on the path)
from tests.test_v201 import _coll, _tile
from wwb_scanner.scanner import sample_processing as sp


def _collection(n=400, zones=6, seed=1):
    rng = np.random.default_rng(seed)
    sets = {}
    for i in range(n):
        k = 0.5e6 + i * 0.775e6
        sets[k] = _tile(powers=10 ** ((-100 + rng.normal(0, 1, 32)) / 10), merge_again=lambda *a, **kw: None)
    for z in range(zones):
        c0 = int(rng.integers(20, n - 20))
        for j in range(c0, c0 + 8):
            k = 0.5e6 + j * 0.775e6
            sets[k].low_gain, sets[k].powers_low = 0., 10 ** ((-60 + rng.normal(0, 1, 32)) / 10)
            sets[k].carrier_hz, sets[k].carrier_db = k + 1e5, -5.
    c = _coll(sets)
    c.zone_rereads = {}
    c.processed_keys = set(sets)
    c.scanner.config = types.SimpleNamespace(scan_range=[0.5, 300.])
    c.scanner.rebuild_spectrum = lambda: None
    return c


def test_the_reference_floor_is_the_same_with_and_without_the_cache():
    c = _collection()
    far = c.far_tiles()
    keys = sorted(c.sample_sets)[::7]
    plain = [c.floor_template(k, far) for k in keys]
    c._floor_db_cache, c._template_cache = {}, {}
    cached = [c.floor_template(k, far) for k in keys]
    for a, b in zip(plain, cached):
        assert np.array_equal(a, b)


def test_the_same_work_is_not_done_again_for_every_tile(monkeypatch):
    real = np.percentile
    n = {'p': 0}

    def percentile(*a, **kw):
        n['p'] += 1
        return real(*a, **kw)
    monkeypatch.setattr(sp.np, 'percentile', percentile)
    before = _collection()
    before._finish_low_gain()                       # without the cache: as before V23.1
    plain = n['p']
    n['p'] = 0
    after = _collection()
    after.finish_low_gain()
    assert after._floor_db_cache is None and after._template_cache is None     # nothing kept afterwards
    assert n['p'] * 3 < plain, (n['p'], plain)
