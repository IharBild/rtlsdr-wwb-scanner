"""Audit P-3: the narrow-check candidates of a full scan are found without one median call per point, and they are
the same as the loop over the points gave."""
import numpy as np
import pytest

from wwb_scanner.scanner import recheck


def _by_loop(f, y):
    step = float(np.median(np.diff(f)))
    reach = max(2, int(round(recheck.FLOOR_REACH_MHZ / step)))
    found = []
    for i in range(2, f.size - 2):
        if not np.isfinite(y[i]) or not (y[i] >= y[i - 1] and y[i] > y[i + 1]):
            continue
        around = y[max(0, i - reach):i + reach + 1]
        over = float(y[i] - np.median(around[np.isfinite(around)]))
        if not recheck.WEAK_MIN_DB <= over <= recheck.WEAK_MAX_DB:
            continue
        if max(y[i - 2], y[i + 2]) > y[i] - over / 2.:
            continue
        found.append((over, float(f[i])))
    return [mhz for _, mhz in sorted(found, reverse=True)]


def _scan(n, step, seed):
    rnd = np.random.RandomState(seed)
    f = 470. + step * np.arange(n)
    y = -100. + .5 * rnd.randn(n)
    y[rnd.randint(0, n, n // 40)] += rnd.uniform(2., 30., n // 40)
    y[rnd.randint(0, n, n // 200)] = np.nan              # not measured
    y[n // 2:n // 2 + 50] = np.nan
    y[rnd.randint(0, n, 5)] = -np.inf
    return f, y


@pytest.mark.parametrize('n,step', [(5, .025), (40, .025), (9000, .025), (20000, .0125), (3000, 1.)])
def test_the_same_peaks_as_point_by_point(n, step):
    f, y = _scan(n, step, n)
    with np.errstate(invalid='ignore'):
        assert recheck._weak_peaks(f, y) == _by_loop(f, y)


def test_no_median_call_for_each_point(monkeypatch):
    f, y = _scan(9000, .025, 1)
    calls, real = [], np.median
    monkeypatch.setattr(np, 'median', lambda *a, **k: calls.append(1) or real(*a, **k))
    assert recheck._weak_peaks(f, y)
    assert len(calls) < 10
