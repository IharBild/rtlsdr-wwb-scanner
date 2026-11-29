"""V23 stage 8: tools/rtl_settle_probe.py counts the samples after a retune
that still come from the previous frequency (or are not steady yet)."""
import os
import subprocess
import sys

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(HERE), 'tools')
sys.path.insert(0, TOOLS)
import rtl_settle_probe as probe     # noqa: E402


def noise(n, rms, seed):
    rng = np.random.RandomState(seed)
    return (rng.randn(n) + 1j * rng.randn(n)) * (rms / np.sqrt(2))


@pytest.mark.parametrize('old,new', [(0.3, 0.03), (0.03, 0.3)], ids=['to-quiet', 'to-loud'])
@pytest.mark.parametrize('stale', [0, 700, 5000, 20000])
def test_counts_the_old_samples(old, new, stale):
    n = probe.READ
    x = noise(n, new, 1)
    x[:stale] = noise(stale, old, 2)
    got, step_db = probe.unsettled_samples(x)
    assert abs(got - stale) <= probe.BLOCK        # the resolution of the probe
    if stale >= probe.BLOCK:
        assert step_db == pytest.approx(20 * np.log10(old / new), abs=1.0)


def test_never_steady_is_said():
    x = noise(probe.READ, 0.1, 3) * np.linspace(1., 4., probe.READ)
    got, _ = probe.unsettled_samples(x)
    assert got is None


def test_simulated_run_reports_the_injected_remnant(tmp_path):
    p = subprocess.run([sys.executable, os.path.join(TOOLS, 'rtl_settle_probe.py'),
                        '--simulate', '--sim-stale', '3000', '--trials', '4',
                        '--a', '600', '--b', '500', '--out', str(tmp_path)],
                       capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stderr
    assert 'longest: 3072 samples' in p.stdout
    assert 'NUM_SAMPLES_DISCARDED = 16384 is not changed' in p.stdout
    assert 'SIMULATOR' in p.stdout
    assert len(list(tmp_path.glob('rtl_settle_*.txt'))) == 1


def test_equal_levels_are_not_conclusive(tmp_path):
    p = subprocess.run([sys.executable, os.path.join(TOOLS, 'rtl_settle_probe.py'),
                        '--simulate', '--sim-stale', '3000', '--trials', '2',
                        '--a', '500', '--b', '501', '--out', str(tmp_path)],
                       capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stderr
    assert 'NOT CONCLUSIVE' in p.stdout
