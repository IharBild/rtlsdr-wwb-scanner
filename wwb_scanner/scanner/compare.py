"""What changed between two scans (View > Changes since a scan): the parts that appeared and the parts that are gone.

Only the points both scans measured are compared; the rest is counted as not compared (never as gone or unchanged).
The median difference of all compared points (another gain, antenna position or cable) is removed first and named.
Both scans are read only."""
import numpy as np

LIMIT = 100


def _ordered(scan):
    f = np.asarray(scan[0], dtype=np.float64)
    y = np.asarray(scan[1], dtype=np.float64)
    i = np.argsort(f, kind='stable')
    return f[i], y[i]


def _step(f):
    d = np.diff(f)
    d = d[d > 1e-6]
    return float(np.median(d)) if d.size else 0.025


def _on_grid(f, y, grid, half):
    """The highest level of ``f``/``y`` within ``half`` of every point of ``grid``; NaN where there is none."""
    lo = np.searchsorted(f, grid - half - 1e-6, side='left')
    hi = np.searchsorted(f, grid + half + 1e-6, side='right')
    # 27.12.2026: without a loop over the points (it held the window for 0.7 s at 133 000 points)
    level = np.append(np.where(np.isfinite(y), y, -np.inf), -np.inf)
    top = np.maximum.reduceat(level, np.column_stack([lo, hi]).ravel())[::2]
    return np.where((hi > lo) & np.isfinite(top), top, np.nan)


def _parts(grid, delta, mask, step, limit):
    idx = np.flatnonzero(mask)
    if not idx.size:
        return [], 0
    cuts = np.flatnonzero(np.diff(grid[idx]) > 2.5 * step) + 1
    rows = []
    for part in np.split(idx, cuts):
        k = part[int(np.argmax(np.abs(delta[part])))]
        rows.append(dict(lo=round(float(grid[part[0]]), 4), hi=round(float(grid[part[-1]]), 4),
                         mhz=round(float(grid[k]), 4), delta_db=round(float(delta[k]), 1)))
    rows.sort(key=lambda r: (-abs(r['delta_db']), r['mhz']))
    return rows[:limit], max(0, len(rows) - limit)


def changes(reference, now, threshold_db=6.0, limit=LIMIT):
    """``reference`` and ``now`` are (frequencies MHz, levels dB). Returns dict(appeared, gone, more_appeared,
    more_gone, offset_db, compared_mhz, not_compared_mhz); a part is dict(lo, hi, mhz, delta_db)."""
    rf, ry = _ordered(reference)
    nf, ny = _ordered(now)
    out = dict(appeared=[], gone=[], more_appeared=0, more_gone=0, offset_db=None,
               compared_mhz=0.0, not_compared_mhz=0.0)
    if not rf.size or not nf.size:
        return out
    # the coarser step: a finer scan is brought to it by the highest point, the other one is taken as it is
    rs, ns = _step(rf), _step(nf)
    step = max(rs, ns)
    base = nf if ns >= rs else rf
    other = rf if ns >= rs else nf
    # the grid: the points of the coarser scan and, where it has none (outside its range, in a hole of it),
    # those of the other one - what one scan did not measure is counted as not compared (F-4)
    at = np.searchsorted(base, other)
    near = np.minimum(np.abs(other - base[np.clip(at, 0, base.size - 1)]),
                      np.abs(other - base[np.clip(at - 1, 0, base.size - 1)]))
    outside = other[near > 0.75 * step]
    if outside.size:
        thin = [outside[0]]
        for v in outside[1:]:
            if v - thin[-1] >= step - 1e-6:
                thin.append(v)
        base = np.sort(np.concatenate([base, thin]))
    old = _on_grid(rf, ry, base, step / 2)
    new = _on_grid(nf, ny, base, step / 2)
    both = np.isfinite(old) & np.isfinite(new)
    measured = np.isfinite(old) | np.isfinite(new)
    out['compared_mhz'] = round(float(both.sum()) * step, 3)
    out['not_compared_mhz'] = round(float((measured & ~both).sum() + (~measured).sum()) * step, 3)
    if not both.any():
        return out
    offset = float(np.median(new[both] - old[both]))
    delta = np.where(both, new - old - offset, 0.0)
    out['offset_db'] = round(offset, 1)
    out['appeared'], out['more_appeared'] = _parts(base, delta, both & (delta >= threshold_db), step, limit)
    out['gone'], out['more_gone'] = _parts(base, delta, both & (delta <= -threshold_db), step, limit)
    return out
