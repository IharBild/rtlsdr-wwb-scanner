"""V23 stage 1: simulator scans whose result must stay bit for bit the same.

tests/test_golden.py compares with tolerances against V20.2; this compares the
SHA-256 of the result arrays with a reference taken on the code of tag v22.14.
The last bits of a result depend on the platform, on numpy and on the vector
instructions numpy picks for the processor (measured 29.11.2026: with its AVX-512
code switched off, levels differ by up to 4e-14 dB). So a reference belongs to
one key: OS, machine, numpy version, instruction sets in use.

Add the reference of this computer (run it on the code of v22.14):

    git worktree add ../wwb-v22.14 v22.14
    python tests/bitwise_scenarios.py --write --src ../wwb-v22.14

A scenario listed in CHANGED was changed on purpose since then. Its reference is
taken on the code as it is now, after the full one:

    python tests/bitwise_scenarios.py --write-changed
"""
import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REFERENCE_PATH = os.path.join(HERE, 'reference', 'bitwise.json')
ARRAYS = ('frequency', 'dbFS', 'magnitude', 'raw_dbFS')

RX_NOISE = 0.01                  # noise of the simulated dongle (as tests/test_v227.py)
# scenarios whose result was changed on purpose after v22.14: why
CHANGED = {'uhf_rate_2560': '22.12.2026, audit A-1: one frequency grid for all tiles'}

CLEAN_ALL = {'clean_ripple': True, 'clean_spurs': True, 'clean_floor': True,
             'clean_images': True}


def cpu_features():
    """The instruction sets numpy dispatches to on this processor."""
    try:
        from numpy._core import _multiarray_umath as um    # numpy 2
    except ImportError:
        from numpy.core import _multiarray_umath as um
    used = [f for f in um.__cpu_dispatch__ if um.__cpu_features__.get(f)]
    return '+'.join(used) or 'baseline'


def platform_key():
    return '%s-%s-numpy%s-%s' % (platform.system(), platform.machine(), np.__version__,
                                 cpu_features())


def _air_hf():
    import sim
    a = sim.Air(noise=0.01, seed=3)
    for f in (4.05, 8.35, 15.15, 28.8):
        a.tone(f * 1e6, 0.02)
    return a


def _air_mic():
    import sim
    a = sim.Air(noise=0.005).tone(632.925e6, 20.)      # a mic next to the antenna
    for f in (631.3, 631.85, 634.2, 635.9):
        a.tone(f * 1e6, 0.004)
    return a


def _air_two_carriers():
    import sim
    a = sim.Air(noise=0.005)
    for f in (600.0, 600.6):
        a.tone(f * 1e6, 0.12)
    return a


def _air_two_bands():
    import sim
    return sim.Air(noise=0.004).tone(520.0e6, 0.35).tone(600.0e6, 0.02)


def scenarios():
    """name -> dict(start, end, air, cfg and, for the simulated dongle, sdr).
    Built on demand: the helpers import the package, which --src has to put on
    the path first. 'does' names the part of the computation the scenario is
    here for; run() fails when that part did not run."""
    import golden_scenarios as G
    import sim
    out = {name: dict(G.SCENARIOS[name]) for name in sorted(G.SCENARIOS)}
    # a clipped ADC: tiles read again with less gain, images, cleaning
    out['overload_images'] = dict(
        start=626, end=640, air=_air_mic, sdr=lambda: {'wide_adc': sim.WideAdc()},
        cfg=dict(gain=33.8, auto_gain=True, clean=CLEAN_ALL, retune_settle_samples=16384), does='remeasure')   # V23.6 item 7: pinned to the old 16384, the reference was made with it
    # intermodulation of the tuner: peaks next to strong carriers checked
    out['peak_check'] = dict(
        start=596, end=608, air=_air_two_carriers, sdr=lambda: {'lna': sim.Lna(k3=1.0)},
        cfg=dict(gain=33.8, verify_peaks=True), does='peak_check')
    # own gain per band
    out['band_gain'] = dict(
        start=470, end=700, air=_air_two_bands, sdr=lambda: {'rx_noise': RX_NOISE},
        cfg=dict(gain=29.7, auto_gain=True, band_gain=True), does='band_gain')
    # below 28.8 MHz: the upconverter range of the V4
    out['hf_low'] = dict(start=0.5, end=35, air=_air_hf, cfg=dict(gain=29.7, clean=CLEAN_ALL))
    # the window follows the sample rate (102 points at 2.56 MS/s)
    out['uhf_rate_2560'] = dict(start=470, end=500, air=G.air_uhf,
                                cfg=dict(fs=2.56e6, gain=29.7, clean=CLEAN_ALL))
    # two ranges in one scan
    out['two_ranges'] = dict(start=80, end=560, air=G.air_vhf,
                             cfg=dict(gain=29.7, clean=CLEAN_ALL,
                                      ranges=[(80, 110), (480, 510)]))
    return out


def ran(scanner, what):
    coll = scanner.sample_collection
    if what == 'remeasure':
        return any(s.powers_low is not None for s in coll.sample_sets.values())
    if what == 'peak_check':
        return bool(coll.peak_checks)
    if what == 'band_gain':
        plan = scanner.gain_plan
        return bool(plan is not None and plan.banded)
    raise ValueError(what)


def digest(values):
    """SHA-256 of an array as little-endian float64, its length included."""
    if values is None:
        return 'none'
    a = np.ascontiguousarray(values, dtype='<f8')
    h = hashlib.sha256(('%d:' % a.size).encode('ascii'))
    h.update(a.tobytes())
    return h.hexdigest()


def arrays_of(scanner):
    sd = scanner.spectrum.sample_data
    return {'frequency': sd['frequency'], 'dbFS': sd['dbFS'], 'magnitude': sd['magnitude'],
            'raw_dbFS': getattr(scanner.spectrum, 'raw_dbFS', None)}


def only_pow_differs(result, expected, arrays):
    """True when magnitude is the one difference and is bit for bit
    10 ** (dbFS / 10) as computed here: the levels are those of the reference,
    only the pow() of this system rounds the last bit another way."""
    from wwb_scanner.utils import dbmath
    differing = {k for k in set(result) | set(expected) if result.get(k) != expected.get(k)}
    return (differing == {'magnitude'}
            and np.array_equal(arrays['magnitude'],
                               dbmath.from_dB(np.ascontiguousarray(arrays['dbFS']))))


def run(name, monkeypatch, tmpdir, arrays=None):
    """{'points': n, array name: digest} of one scenario; ``arrays`` (a dict)
    receives the arrays themselves."""
    import sim
    from wwb_scanner.scanner import sample_processing as sp
    sc = scenarios()[name]
    # the peak check stops after a time budget: a slow computer must not
    # check fewer tiles than the reference run did
    monkeypatch.setattr(sp, 'VERIFY_MIN_BUDGET_S', 600.)
    monkeypatch.setattr(sp, 'VERIFY_MAX_BUDGET_S', 600.)
    kwargs = {'air': sc['air'](), 'gain_affects': True}
    if 'sdr' in sc:
        kwargs.update(sc['sdr']())
    scanner, _, _ = sim.run_scan(monkeypatch, tmpdir, sc['start'], sc['end'],
                                 sdr_kwargs=kwargs, **sc['cfg'])
    if 'does' in sc:
        assert ran(scanner, sc['does']), '%s: %s did not run' % (name, sc['does'])
    got = arrays_of(scanner)
    if arrays is not None:
        arrays.update(got)
    result = {'points': int(len(got['frequency']))}
    result.update({k: digest(got[k]) for k in ARRAYS})
    return result


def load_reference(path=REFERENCE_PATH):
    if not os.path.exists(path):
        return {}
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def _write(src, repeats, changed=False):
    src = os.path.abspath(src)
    sys.path[:0] = [src, HERE]
    import conftest  # noqa: F401  (rtlsdr stub)
    import pytest
    import py
    import tempfile
    import wwb_scanner
    if not os.path.abspath(wwb_scanner.__file__).startswith(src + os.sep):
        raise SystemExit('wwb_scanner is not imported from %s' % src)
    git = ['git', '-C', src]
    head = subprocess.check_output(git + ['rev-parse', 'HEAD'], text=True).strip()
    dirty = subprocess.check_output(git + ['status', '--porcelain', '--', 'wwb_scanner'], text=True)
    tag = subprocess.check_output(git + ['rev-parse', 'v22.14^{commit}'], text=True).strip()
    if not changed and (head != tag or dirty.strip()):
        raise SystemExit('the reference is taken on a clean checkout of v22.14')
    ref = load_reference()
    if changed and platform_key() not in ref:
        raise SystemExit('no reference of %s yet: write the full one first' % platform_key())
    results = {}
    for name in sorted(CHANGED if changed else set(scenarios()) - set(CHANGED)):
        runs = []
        for _ in range(repeats):
            mp = pytest.MonkeyPatch()
            with tempfile.TemporaryDirectory() as d:
                try:
                    runs.append(run(name, mp, py.path.local(d)))
                finally:
                    mp.undo()
        if any(r != runs[0] for r in runs):
            raise SystemExit('%s: %d runs do not give the same result, nothing written'
                             % (name, repeats))
        results[name] = runs[0]
        print('%-20s %6d points  dbFS %s' % (name, runs[0]['points'], runs[0]['dbFS'][:16]))
    if changed:
        ref[platform_key()]['scenarios'].update(results)
    else:
        ref[platform_key()] = {'commit': head, 'python': platform.python_version(),
                               'scenarios': results}
    with open(REFERENCE_PATH, 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(ref, fh, indent=1, sort_keys=True)
        fh.write('\n')
    print('written: %s (%s)' % (REFERENCE_PATH, platform_key()))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    what = p.add_mutually_exclusive_group(required=True)
    what.add_argument('--write', action='store_true')
    what.add_argument('--write-changed', action='store_true', help='the scenarios of CHANGED, on this tree')
    p.add_argument('--src', help='clean checkout of tag v22.14 (with --write)')
    p.add_argument('--repeats', type=int, default=2)
    a = p.parse_args()
    if a.write and not a.src:
        p.error('--write needs --src')
    _write(os.path.dirname(HERE) if a.write_changed else a.src, max(2, a.repeats), a.write_changed)
