"""V23, stage 5: the pure functions of the V20 - V21.2 handling of strong
signals live in scanner/rtl_heuristics.py; sample_processing keeps their old
names; they run only for a receiver that can read a tile again with less gain.
"""
import ast

import pytest

import sim
from profile_scan import STRONG_HZ, home_fixture, make, scan
from wwb_scanner.scanner import sample_processing as sp

__all__ = ['home_fixture']          # the fixture 'home' of profile_scan

FUNCTIONS = ('classify_peak', 'narrow_peaks', 'wide_signal_mask', 'merge_low_gain',
             'low_limited_bins', 'to_db')
CONSTANTS = ('SIGNAL_OVER_FLOOR_DB', 'FLOOR_PERCENTILE', 'KNOWN_BELOW_LOW_DB', 'KNOWN_AT_FLOOR_DB',
             'WIDE_SIGNAL_MHZ', 'WIDE_SIGNAL_DB', 'VERIFY_NARROW_HZ', 'VERIFY_NARROW_DB',
             'VERIFY_STABLE_DB', 'VERIFY_REAL_TOL_DB', 'VERIFY_PRODUCT_MIN_DB',
             'VERIFY_PRODUCT_FRACTION', 'VERIFY_SEEN_DB')


def _tree(module):
    with open(module.__file__, encoding='utf-8') as f:
        return ast.parse(f.read())


def _defined(module):
    """Names a module defines itself (not imports)."""
    out = set()
    for n in _tree(module).body:
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            out.add(n.name)
        elif isinstance(n, ast.Assign):
            out |= {t.id for t in n.targets if isinstance(t, ast.Name)}
    return out


def test_the_functions_and_their_constants_moved():
    from wwb_scanner.scanner import rtl_heuristics as rh
    assert set(FUNCTIONS) | set(CONSTANTS) <= _defined(rh)
    assert not (set(FUNCTIONS) | set(CONSTANTS)) & _defined(sp)
    for name in FUNCTIONS + CONSTANTS:
        assert getattr(sp, name) is getattr(rh, name), name


def test_the_new_module_needs_numpy_only():
    from wwb_scanner.scanner import rtl_heuristics as rh
    imports = set()
    for n in ast.walk(_tree(rh)):
        if isinstance(n, ast.Import):
            imports |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            imports.add(n.module)
    assert imports == {'numpy'}


def _watch(monkeypatch):
    calls = []
    for name in FUNCTIONS[:-1]:          # to_db is plain arithmetic, used everywhere
        def wrapper(*a, _fn=getattr(sp, name), _name=name, **kw):
            calls.append(_name)
            return _fn(*a, **kw)
        monkeypatch.setattr(sp, name, wrapper)
    return calls


ALL_ON = dict(auto_gain=True, verify_peaks=True, band_gain=False)


def _clipping_air():
    return sim.Air(noise=0.01).tone(STRONG_HZ, 1.5).tone(STRONG_HZ + 2.2e6, 0.8) \
        .tone(STRONG_HZ - 1.3e6, 0.05)


def _two_carriers_air():            # strong enough for the peak check, no clipping
    return sim.Air(noise=0.01).tone(473.0e6, 0.15).tone(473.4e6, 0.15).tone(473.8e6, 0.0085)


@pytest.mark.usefixtures('home')
@pytest.mark.parametrize('profile,runs', [('rtlsdr', True), ('airspy_mini', False)])
def test_the_block_runs_only_with_a_second_gain(monkeypatch, profile, runs):
    calls = _watch(monkeypatch)
    # Airspy: its one-tile second reading (test_airspy_reread_clipped.py) off
    sampling = ALL_ON if runs else dict(ALL_ON, auto_gain=False, verify_peaks=False)
    for air in (_clipping_air(), _two_carriers_air()):
        sc, _ = scan(monkeypatch, make(profile, sampling=sampling, processing={'clean_images': True}),
                     air)
        assert sc.sample_collection.sample_sets
    if runs:
        assert {'merge_low_gain', 'low_limited_bins', 'wide_signal_mask', 'narrow_peaks'} <= set(calls)
    else:
        assert calls == []
