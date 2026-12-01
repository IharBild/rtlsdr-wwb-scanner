"""V23: the pure functions of the V20 - V21.2 handling of strong signals,
moved from sample_processing without a change: which bins of two readings with
different gain to take, where a wide signal is, which narrow peak is a product
of the dongle. They were made and tuned for the RTL-SDR; sample_processing
calls them only for a receiver that can read a tile again with less gain
(DeviceProfile.supports_gain_remeasure), and keeps their old names. Constants
used here only, or here and there, are defined here: a test that replaces one
must do it in this module.
"""
import numpy as np

# a tile with a low-gain reading: a signal is this far above its own floor ...
SIGNAL_OVER_FLOOR_DB = 10.
# ... and the floor is this percentile
FLOOR_PERCENTILE = 20.
# a normal-gain bin counts as a real measurement only this far below the
# floor of the low-gain reading
KNOWN_BELOW_LOW_DB = 6.
# a normal reading at most this far above the usual floor is a real measurement
KNOWN_AT_FLOOR_DB = 3.
# V20.4: a wide signal (DVB-T, DAB) is where the measured points, median
# over WIDE_SIGNAL_MHZ, stand WIDE_SIGNAL_DB above the floor; its dips are not
# lost sensitivity.
WIDE_SIGNAL_MHZ = 1.0
WIDE_SIGNAL_DB = 10.

# V21.2: the second-gain check of narrow peaks (described in sample_processing)
VERIFY_NARROW_HZ = 150e3      # narrow: this far away on both sides ...
VERIFY_NARROW_DB = 6.         # ... at least this much lower
VERIFY_STABLE_DB = 3.         # the two normal readings (and the two low ones) agree
VERIFY_REAL_TOL_DB = 3.       # a real signal: low reading within this of the normal one
VERIFY_PRODUCT_MIN_DB = 6.
VERIFY_PRODUCT_FRACTION = 0.7
# V22.15: with the deeper steps (20 / 30 dB less) 0.7 x the drop would ask a
# product to fall 21 dB more than a real signal; a real one stays within
# VERIFY_REAL_TOL_DB (+ the error of the gain steps, a few dB), so 12 dB is
# enough. Unchanged for the usual 11 dB check (0.7 x 10.9 = 7.6 dB).
VERIFY_PRODUCT_MAX_DB = 12.
VERIFY_SEEN_DB = 3.           # a low reading counts above its own floor + this


def classify_peak(a_db, n_db, low_dbs, low_floor_db, drop_db):
    """V21.2: one narrow peak read with the scan gain (``a_db``: in the scan,
    ``n_db``: once more) and with ``drop_db`` (real) less gain (``low_dbs``:
    already scaled back, ``low_floor_db``: their floor, scaled back too).
    Returns (kind, delta_db): 'product' (falls with the gain much more than a
    real signal; delta = how much at least), 'real' (stays; delta = mean
    difference), 'varying' (the signal changed between the readings) or
    'unclear' (not enough above the floor to tell)."""
    vals = [a_db, n_db] + list(low_dbs)
    if any(v is None or not np.isfinite(v) for v in vals) or not low_dbs:
        return 'unclear', None
    # V22.14 (dsp-02): without a floor or a real gain drop nothing can be told
    if any(v is None or not np.isfinite(v) for v in (low_floor_db, drop_db)):
        return 'unclear', None
    if abs(a_db - n_db) > VERIFY_STABLE_DB:
        return 'varying', None
    seen = float(low_floor_db) + VERIFY_SEEN_DB
    exact = all(v > seen for v in low_dbs)
    if exact and max(low_dbs) - min(low_dbs) > VERIFY_STABLE_DB:
        return 'varying', None
    bounds = [n_db - (v if v > seen else seen) for v in low_dbs]
    thr = max(VERIFY_PRODUCT_MIN_DB, min(VERIFY_PRODUCT_FRACTION * float(drop_db), VERIFY_PRODUCT_MAX_DB))
    least = min(bounds)
    if least >= thr:
        return 'product', float(least)
    if exact and max(abs(b) for b in bounds) <= VERIFY_REAL_TOL_DB:
        return 'real', float(np.mean(bounds))
    return 'unclear', float(least)


def narrow_peaks(f_mhz, y_db, min_db, exclude=None):
    """V21.2: narrow peaks of a spectrum at or above ``min_db``: local maxima
    (+-75 kHz) that are VERIFY_NARROW_DB higher than the points
    VERIFY_NARROW_HZ away on both sides. ``exclude``: mask of points that
    are not candidates (inside a wide signal). Returns [(index, dB), ...]."""
    f = np.asarray(f_mhz, dtype=np.float64)
    y = np.asarray(y_db, dtype=np.float64)
    if f.size < 16:
        return []
    df = float(np.median(np.diff(f)))
    if not df > 0:
        return []
    h = max(1, int(round(0.075 / df)))
    w = max(h + 1, int(round(VERIFY_NARROW_HZ / 1e6 / df)))
    out = []
    for i in np.flatnonzero(y >= min_db):
        if exclude is not None and exclude[i]:
            continue
        a, b = max(i - h, 0), min(i + h, y.size - 1)
        if y[i] < y[a:b + 1].max() or (i > a and y[i] == y[a:i].max()):
            continue
        lo, hi = i - w, i + w
        if lo < 0 or hi >= y.size:
            continue
        if y[lo] > y[i] - VERIFY_NARROW_DB or y[hi] > y[i] - VERIFY_NARROW_DB:
            continue
        out.append((int(i), float(y[i])))
    return out


def to_db(p):
    return 10. * np.log10(np.maximum(np.asarray(p, dtype=np.float64), 1e-30))


def wide_signal_mask(f_mhz, y_db, w, ref_db, width_mhz=None, over_db=None):
    """V20.4: True where a point lies inside a wide signal (DVB-T, DAB).
    Only measured points (weight >= 0.5) decide: a measured point is
    occupied when most measured points within +-width/2 stand ``over_db``
    above the floor ``ref_db``. A run of occupied points, which may jump
    over points that were not measured (dips known only as "not above the
    low-gain floor") but not over a measured quiet point, is a wide signal
    when it spans ``width_mhz`` and its occupied points cover half of it.
    Narrow carriers with a plateau between them never are."""
    width_mhz = WIDE_SIGNAL_MHZ if width_mhz is None else width_mhz
    over_db = WIDE_SIGNAL_DB if over_db is None else over_db
    f = np.asarray(f_mhz, dtype=np.float64)
    out = np.zeros(f.shape, bool)
    if f.size < 3 or ref_db is None:
        return out
    step = float(np.median(np.diff(f)))
    if not step > 0:
        return out
    meas = np.asarray(w, dtype=np.float64) >= 0.5
    sig = meas & (np.asarray(y_db, dtype=np.float64) > ref_db + over_db)
    h = max(1, int(round(width_mhz / step / 2.)))
    cm = np.concatenate([[0], np.cumsum(meas)])
    cs = np.concatenate([[0], np.cumsum(sig)])
    idx = np.arange(f.size)
    a, b = np.clip(idx - h, 0, f.size), np.clip(idx + h + 1, 0, f.size)
    nm, ns = cm[b] - cm[a], cs[b] - cs[a]
    occ = sig & (ns * 2 >= nm)
    i = 0
    n = f.size
    while i < n:
        if not occ[i]:
            i += 1
            continue
        j, last, count = i, i, 0
        while j < n and (occ[j] or not meas[j]):
            if occ[j]:
                last = j
                count += 1
            j += 1
        span = f[last] - f[i] + step
        if span >= width_mhz and count * step >= 0.5 * span:
            out[i:last + 1] = True
        i = j
    return out


def merge_low_gain(p_normal, p_low, over_db=None, floor=None, low_floor_db=None):
    """V20: one tile read with the normal gain (``p_normal``, sensitive, but
    with false peaks when the ADC clips) and with a low gain (``p_low``,
    levels right, floor raised by the gain difference), both linear power
    on the same bins. Returns (merged, signal_mask, low_floor_db):
    where the low-gain reading is more than ``over_db`` above its own floor
    it is used, elsewhere min(normal, low).

    ``floor`` (linear, per bin or one value): the usual floor of the scan
    at these bins. A clipped reading also pushes the noise down (the
    carrier takes the whole ADC range), so min(normal, low) could fall
    below the real floor; it is not taken lower than min(low, floor)."""
    if over_db is None:
        over_db = SIGNAL_OVER_FLOOR_DB
    pl = np.asarray(p_low, dtype=np.float64)
    pn = np.asarray(p_normal, dtype=np.float64)
    if pl.size == 0:
        return pl.copy(), np.zeros(0, bool), None
    dl = to_db(pl)
    low_floor = float(np.percentile(dl, FLOOR_PERCENTILE))
    if low_floor_db is not None:
        # V20.1: floor of the low-gain readings of the whole zone (a tile
        # full of a wide signal has no floor of its own)
        low_floor = min(low_floor, float(low_floor_db))
    sig = dl > low_floor + over_db
    if pn.shape != pl.shape:
        return pl.copy(), sig, low_floor
    quiet = np.minimum(pn, pl)
    if floor is not None:
        fl = np.broadcast_to(np.asarray(floor, dtype=np.float64), pl.shape)
        quiet = np.maximum(quiet, np.minimum(pl, fl))
    return np.where(sig, pl, quiet), sig, low_floor


def low_limited_bins(p_normal, p_low, signal_mask, floor=None):
    """V20: bins where the merged tile only says "not above the low-gain
    floor": no signal in the low-gain reading and the normal reading was
    higher (false peaks / clipping noise). Such a bin counts in the
    spectrum only where no other tile has a real measurement."""
    pn = np.asarray(p_normal, dtype=np.float64)
    pl = np.asarray(p_low, dtype=np.float64)
    if pn.shape != pl.shape:
        return ~np.asarray(signal_mask, bool)
    # a normal reading only a little below the low-gain floor is no
    # better: a tile clipped all the time has its clipping noise there
    lim = (~np.asarray(signal_mask, bool)) & (pn > pl * 10. ** (-KNOWN_BELOW_LOW_DB / 10.))
    if floor is not None:
        # V20.2: ... unless it is at the usual floor of the scan: with a small
        # gain drop the low-gain plateau is only a few dB higher, and a clean
        # normal reading there is a real measurement
        fl = np.broadcast_to(np.asarray(floor, dtype=np.float64), pn.shape)
        lim &= pn > fl * 10. ** (KNOWN_AT_FLOOR_DB / 10.)
    return lim
