# -*- coding: utf-8 -*-
"""Clean scan (V17): remove what the dongle adds by itself.

Three corrections, all done after the scan in a fraction of a second
(no extra measuring time):

1. Tile ripple. Every tile is 2.4 MHz wide and the dongle's filter is not
   flat inside it, so the floor has a small wave (about +-0.2 dB) that
   repeats with the tile step (0.775 MHz = 31 points). It is measured from
   the scan itself (median over all tiles) and removed.

2. Own spurs. The dongle makes its own carriers at multiples of 14.4 MHz
   (half of its 28.8 MHz crystal; V20.9: the odd multiples too) and at
   480 MHz. Such a carrier is hidden only while it is narrow and not more
   than SPUR_HIDE_MAX_DB above the floor; a stronger narrow carrier on
   that grid is kept and reported - it may be a transmitter.

3. Floor shape. Without antenna the floor is not flat (a hump below
   300 MHz, falling 2 dB above 1 GHz). The calibration records that shape
   and the scan is divided by it, so the floor is level and a carrier
   3 dB above the floor shows 3 dB above it in every band.

The calibration is valid only for the same gain and sample rate.
All functions are plain numpy; dB here is 10*log10(power).

V23.2 (hardware check of 06.12.2026): the width of a point of the scan is the
width of the FFT bin (25 kHz at Window Size 96, 5 kHz at 480, 1.25 kHz at 1920).
Spurs, comb, leak check and ripple read that width from the scan, they no longer
assume 25 kHz: a narrow tone stays 3 points wide at every Window Size (Hann), the
distances around it are kept in kHz, and the limits "this many dB over the floor"
are kept as the power of the tone (scaled_db). At 25 kHz everything is as before.
"""
from __future__ import division

import json
import logging
import os
from wwb_scanner.utils import atomic
import shutil
import time

import numpy as np

from wwb_scanner.limits import MIN_FREQ_MHZ, MAX_FREQ_MHZ

logger = logging.getLogger('wwb_scanner.cleanup')

PROFILE_VERSION = 2        # V20.9: floor without the signals that leak in without antenna
BIN_MHZ = 0.025            # the point width the thresholds below were measured at (Window Size 96)
# V23.2: coarser points than this (Window Size below about 69 at 2.4 MS/s): a narrow tone
# and its surroundings are within 2-3 points, the shape test can not tell them apart.
STEP_MAX_MHZ = 1.4 * BIN_MHZ
RIPPLE_CELLS_MAX = 250     # V23.2: cells of the ripple wave over one tile step (3 kHz each at most; at 62 the narrow
                           # features of the wave were missed at 5 kHz points and finer: 0.3 dB were left)
FLOOR_BINS = 81            # running median for the floor shape: 2 MHz
SPUR_DB = 0.5              # a calibration point this much over the floor is a spur
SPUR_WIDEN = 2             # spur area +-2 points (window leakage)
# V20.9: half of the 28.8 MHz crystal. The odd multiples (475.2, 504.0,
# 532.8 ... MHz) were seen in every scan of 11-12.11.2026: +6.8 dB without
# antenna at 49.6 dB gain, up to +16.5 dB with the antenna.
SPUR_STEP_MHZ = 14.4
# V20.9: a narrow carrier on the spur grid is hidden only up to this level
# above the floor around it. Strongest own spur measured with the antenna:
# +16.5 dB (504.0 MHz, 49.6 dB), +12.8 dB at 33.8 dB; a microphone next to
# the antenna is +35 dB and more. Where the calibration (no antenna) shows
# a stronger own spur (86.4 MHz: +21.5 dB at 49.6 dB) the limit is that
# level + SPUR_CAL_MARGIN_DB.
SPUR_HIDE_MAX_DB = 20.0
SPUR_CAL_MARGIN_DB = 6.0
SPUR_NEAR_MHZ = 0.05
EXTRA_SPURS_MHZ = [480.0]  # USB 2.0 clock of the dongle
EXTERNAL_DB = 3.0          # other peaks in the calibration = transmitters nearby
SPUR_MIN_DB = 0.5          # spur centre at least this much over its surroundings
SPUR_SHOULDER_DB = 1.0     # points 75-100 kHz away at most this much over them
# V22.14 (decision of 27.11.2026): the calibration starts at 0.5 MHz. Below
# HF_BELOW_MHZ the dongle has own lines that are on no grid (user's V4,
# without antenna, 27.11: 4.05, 8.35, 15.15, 22.225 MHz and weaker ones, the
# same in five scans). The calibration keeps them ('hf_lines'), a scan hides
# them like the other own spurs, up to their level without antenna +
# SPUR_CAL_MARGIN_DB. The floor shape and levelling stay as before: from
# HF_BELOW_MHZ up only.
HF_BELOW_MHZ = 31.0
# V23.1 (owner, 03.12.2026): the floor below HF_BELOW_MHZ is levelled too, so
# that "x dB over the floor" means the same over the whole range. The HF floor
# of the dongle (user's V4: -83 ... -77 dBFS, the same with a terminator and with
# an open connector) has steps (at about 4, 12 and 28.8 MHz), so it is a median
# over 0.5 MHz (it keeps edges and ignores the narrow own lines), no mean, and
# no leak check (the whole HF range is 18 dB above the rest).
HF_FLOOR_BINS = 21
HF_COVER_MHZ = 1.0         # a calibration starting above this does not know the HF lines
HF_LINE_MIN_DB = 2.0       # a line in the calibration: this much over its surroundings
                           # (below it the five scans differ: noise)
RIPPLE_MIN_PERIODS = 40    # shorter scans use the ripple of the calibration
RIPPLE_CLIP_DB = 3.0       # points further than this from the floor are signals
GAIN_TOLERANCE_DB = 0.6
# V20.9: strong transmitters reach the dongle even without antenna (user's
# calibration of 12.11.2026 at 49.6 dB: TV 518-526 MHz +5.6 dB, 423-424 MHz
# +11 dB, GSM 930-942 MHz +4 dB in the floor shape, so every scan was
# lowered by that much there). Such a signal is a bump: the floor goes up
# and comes down again within LEAK_MAX_MHZ. The dongle's own floor has
# steps (75, 250, 278 MHz: up to +3.7 dB) that go up and stay - not touched.
LEAK_GRID_BINS = 20        # the floor shape is looked at every 0.5 MHz
LEAK_EDGE_STEPS = 5        # an edge: LEAK_DB within 2.5 MHz
LEAK_DB = 1.0
LEAK_RETURN_DB = 0.5       # "down again": this close to the level before the bump
LEAK_FALL_DB = 0.5         # ... with a falling edge of at least this much within 2.5 MHz
LEAK_MAX_MHZ = 24.0
# M-4: in the TV and mobile bands a bump may be far wider (four multiplexes, LTE 800: 30 MHz). The steps of the
# dongle's own floor are not here (75, 250, 278 MHz). Leaving a bump out only keeps the levels of a scan higher
LEAK_WIDE_BAND_MHZ = (470.0, 960.0)
LEAK_WIDE_MAX_MHZ = 200.0
LEAK_MARGIN_MHZ = 1.0

# Ripple measured on the user's RTL-SDR Blog V4 (4 scans, 31-1766 MHz,
# 2.4 MS/s, 25 kHz points, step 0.775 MHz); used when a scan is too short
# to measure its own and there is no calibration.
DEFAULT_RIPPLE_DB = [
    0.20, 0.20, 0.20, 0.20, 0.13, 0.10, 0.00, 0.10, 0.10, 0.00, 0.00, -0.10, -0.10,
    -0.20, -0.20, -0.20, -0.20, -0.20, -0.20, -0.13, -0.10, -0.10, 0.00, 0.05, 0.10,
    -0.20, -0.10, 0.00, 0.10, 0.20, 0.18]
DEFAULT_RIPPLE_FS = 2.4e6
DEFAULT_RIPPLE_STEP_HZ = 775000


def to_db(p):
    return 10.0 * np.log10(np.maximum(p, np.finfo(np.float64).tiny))


def from_db(d):
    return 10.0 ** (np.asarray(d, dtype=np.float64) / 10.0)


def running_median(y, n, ends='edge'):
    """Median over n points. ends='odd' continues the slope at both ends
    (point-mirrored around the median of the end points) instead of
    repeating the last value, so a sloped floor is not bent at the ends."""
    y = np.asarray(y, dtype=np.float64)
    n = max(3, int(n) | 1)
    if y.size == 0:
        return y.copy()
    h = n // 2
    if ends == 'odd' and y.size > n + 2:
        a = np.median(y[:min(y.size, h // 2 + 1)])
        b = np.median(y[-min(y.size, h // 2 + 1):])
        pad = np.concatenate([2 * a - y[h:0:-1], y, 2 * b - y[-2:-h - 2:-1]])
    else:
        pad = np.pad(y, h, mode='edge')
    try:
        from numpy.lib.stride_tricks import sliding_window_view
        return np.median(sliding_window_view(pad, n), axis=1)
    except ImportError:          # numpy < 1.20
        from numpy.lib.stride_tricks import as_strided
        s = pad.strides[0]
        v = as_strided(pad, shape=(y.size, n), strides=(s, s))
        return np.median(v, axis=1)


def step_supported(step_mhz):
    """V23.2: the shape tests of the own spurs, the comb and the leak check are made for
    points of up to STEP_MAX_MHZ (25 kHz and finer; the finer, the more points a
    distance of 100 kHz has - see _tone)."""
    return bool(step_mhz and 0 < step_mhz <= STEP_MAX_MHZ + 1e-9)


def _step_of(f_mhz):
    f = np.asarray(f_mhz, dtype=np.float64)
    return float(np.median(np.diff(f))) if f.size > 1 else BIN_MHZ


def scaled_db(db, step_mhz):
    """V23.2: ``db`` over the floor at a point of BIN_MHZ is a tone of a certain power; the
    same tone is higher over the floor in a narrower point (the floor is per Hz, the
    tone's power does not change): (10^(x/10) - 1) x point width = constant. This is the
    height of that tone at the point width ``step_mhz`` (db itself at 25 kHz)."""
    if not step_mhz or step_mhz <= 0 or abs(step_mhz / BIN_MHZ - 1.0) < 1e-6:
        return float(db)
    return float(10.0 * np.log10(1.0 + (10.0 ** (db / 10.0) - 1.0) * BIN_MHZ / step_mhz))


def _baseline(y, n_at_bin, step_mhz):
    """Running median over ``n_at_bin`` points of a 25 kHz scan; for finer points the same
    width in MHz, made on medians of blocks (a median over 400 points of 180000 would
    need gigabytes)."""
    y = np.asarray(y, dtype=np.float64)
    if step_mhz >= 0.6 * BIN_MHZ - 1e-9 or y.size < 8 * int(round(BIN_MHZ / step_mhz)):
        return running_median(y, n_at_bin)
    k = int(round(BIN_MHZ / step_mhz))
    m = y.size // k
    blocks = np.median(y[:m * k].reshape(m, k), axis=1)
    med = running_median(blocks, n_at_bin)
    return np.interp(np.arange(y.size), (np.arange(m) + 0.5) * k - 0.5, med)


def _phase(f_mhz, start_mhz, period_bins, bin_mhz=BIN_MHZ, cells=None):
    """Cell (0 ... cells-1) of one tile step that each point belongs to. ``period_bins``
    is the tile step in points of ``bin_mhz``; before V23.2 the point was always taken
    as 25 kHz, so the period was wrong at every other Window Size (not removed at 18.75,
    15, 10 kHz, ... and only by chance at 12.5, 6.25 and 5 kHz)."""
    idx = np.rint((np.asarray(f_mhz) - start_mhz) / bin_mhz).astype(np.int64) % period_bins
    if cells is None or int(cells) >= int(period_bins):
        return idx
    return idx * int(cells) // int(period_bins)


def measure_ripple(f_mhz, y_db, start_mhz, period_bins, smooth_bins=61, bin_mhz=None):
    """Average wave of the floor over one tile step, from the scan itself.
    ``period_bins``: the tile step in points of the scan (``bin_mhz``: their width, by
    default read from the scan; V23.2). The wave has min(period_bins, RIPPLE_CELLS_MAX)
    cells. Returns (ripple_db[cells], number_of_periods)."""
    f = np.asarray(f_mhz, dtype=np.float64)
    y = np.asarray(y_db, dtype=np.float64)
    if f.size < 3 * period_bins:
        return None, 0
    bin_mhz = _step_of(f) if bin_mhz is None else float(bin_mhz)
    cells = int(min(period_bins, RIPPLE_CELLS_MAX))
    r = y - _baseline(y, smooth_bins, bin_mhz)
    ph = _phase(f, start_mhz, period_bins, bin_mhz, cells)
    ok = np.abs(r) < RIPPLE_CLIP_DB
    out = np.zeros(cells)
    for p in range(cells):
        v = r[ok & (ph == p)]
        if v.size < 5:
            return None, 0
        # trimmed mean: finer than the median of 0.1 dB steps from a CSV
        lo, hi = np.percentile(v, [20, 80])
        v = v[(v >= lo) & (v <= hi)]
        out[p] = v.mean() if v.size else 0.0
    out -= out.mean()
    return out, int(f.size // period_bins)


def remove_ripple(f_mhz, y_db, start_mhz, ripple_db, bin_mhz=None, period_bins=None):
    """Take the wave of measure_ripple() out. ``period_bins``: the tile step in points
    (default: as many as the wave has cells, as before V23.2)."""
    ripple_db = np.asarray(ripple_db, dtype=np.float64)
    bin_mhz = _step_of(f_mhz) if bin_mhz is None else float(bin_mhz)
    period_bins = ripple_db.size if period_bins is None else int(period_bins)
    ph = _phase(f_mhz, start_mhz, period_bins, bin_mhz, ripple_db.size)
    return np.asarray(y_db, dtype=np.float64) - ripple_db[ph]


def ignore_leaks(f_mhz, floor_db):
    """V20.9: floor shape without the bumps of outside signals.
    Returns (floor_db, [[lo MHz, hi MHz, dB], ...] of the bumps taken out).
    Between the edges of a bump the floor is a straight line."""
    f = np.asarray(f_mhz, dtype=np.float64)
    floor = np.asarray(floor_db, dtype=np.float64)
    n = f.size
    e = LEAK_EDGE_STEPS
    if n < 2:
        return floor.copy(), []
    step = float(np.median(np.diff(f)))
    if not step_supported(step):
        return floor.copy(), []
    # V23.2: the floor is looked at every 0.5 MHz whatever the width of the points
    grid = LEAK_GRID_BINS if step >= 0.6 * BIN_MHZ - 1e-9 else int(round(LEAK_GRID_BINS * BIN_MHZ / step))
    if n < grid * (4 * e + 2):
        return floor.copy(), []
    at = np.arange(0, n, grid)
    g = floor[at]
    d = g[e:] - g[:-e]                       # d[k]: change from point k to k + e
    max_steps = int(round(LEAK_MAX_MHZ / (step * grid)))
    wide_steps = int(round(LEAK_WIDE_MAX_MHZ / (step * grid)))
    margin = int(round(LEAK_MARGIN_MHZ / step))
    mask = np.zeros(n, dtype=bool)
    leaks = []
    k = 0
    while k < d.size:
        if d[k] < LEAK_DB:
            k += 1
            continue
        a = k                                # the floor starts to rise here
        base = float(g[a])
        in_wide = LEAK_WIDE_BAND_MHZ[0] - LEAK_EDGE_STEPS * grid * step <= f[at[a]] < LEAK_WIDE_BAND_MHZ[1]
        stop = min(g.size - 1, a + (wide_steps if in_wide else max_steps))
        b = None
        top = base
        for m in range(a + 1, stop + 1):
            top = max(top, float(g[m]))
            if m > a + e and top - base >= LEAK_DB and \
                    g[m] <= base + max(LEAK_RETURN_DB, 0.25 * (top - base)):
                b = m                        # ... and is down again here
                break
        if b is not None and b - a > max_steps and f[at[b]] > LEAK_WIDE_BAND_MHZ[1]:
            b = None                         # a wide bump must end inside the band too
        if b is None or d[a:min(b, d.size)].min() > -LEAK_FALL_DB:
            k += 1                           # up and stays up, or comes down slowly: a step
            continue
        height = top - base
        lo = max(int(at[a]) - margin, 0)
        hi = min(int(at[b]) + margin, n - 1)
        mask[lo:hi + 1] = True
        leaks.append([round(float(f[lo]), 1), round(float(f[hi]), 1), round(height, 1)])
        k = b
    if not leaks:
        return floor.copy(), []
    good = ~mask
    if good.sum() < 2:
        return floor.copy(), []
    out = floor.copy()
    out[mask] = np.interp(f[mask], f[good], floor[good])
    merged = []
    for lo, hi, db in leaks:
        if merged and lo <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], hi)
            merged[-1][2] = max(merged[-1][2], db)
        else:
            merged.append([lo, hi, db])
    return out, merged


# ---------------------------------------------------------------- profile

def build_profile(f_mhz, y_db, start_mhz, period_bins, meta=None, artifacts=True):
    """Dongle profile from a scan WITHOUT antenna (wide range, e.g.
    0.5-1766). V22.14: ripple, floor shape and spurs from HF_BELOW_MHZ up;
    below it only the own lines ('hf_lines').
    V23: ``artifacts`` False (a receiver without the ripple, spurs and lines
    of the RTL-SDR): the floor shape of the whole range, nothing else."""
    f = np.asarray(f_mhz, dtype=np.float64)
    y = np.asarray(y_db, dtype=np.float64)
    hf = None
    hf_freq = hf_floor = None
    main = f >= HF_BELOW_MHZ - 0.5 * BIN_MHZ if artifacts else np.ones(f.size, dtype=bool)
    if main.any() and not main.all():
        f_all, y_all = f, y
        f, y = f[main], y[main]
        ripple = measure_ripple(f, y, start_mhz, period_bins)[0]
        if ripple is not None and f_all[0] <= HF_COVER_MHZ:
            yc_all = remove_ripple(f_all, y_all, start_mhz, ripple, period_bins=period_bins)
            hf = find_hf_lines(f_all, yc_all)
            low = ~main
            if low.sum() >= HF_FLOOR_BINS:
                hf_freq = f_all[low]
                hf_floor = running_median(yc_all[low], HF_FLOOR_BINS, ends='edge')
    if artifacts:
        ripple, n = measure_ripple(f, y, start_mhz, period_bins)
        if ripple is None:
            raise ValueError('calibration scan is too short')
        yc = remove_ripple(f, y, start_mhz, ripple, period_bins=period_bins)
    else:
        ripple, yc = np.zeros(int(min(period_bins, RIPPLE_CELLS_MAX))), y
    floor = running_median(yc, FLOOR_BINS, ends='odd')
    # the floor shape itself must be smooth: median again over 6 MHz of the
    # 2 MHz median would flatten the 300 MHz hump edge too much, so only a
    # light 9-point mean
    k = np.ones(9) / 9.0
    floor = np.convolve(np.pad(floor, 4, mode='edge'), k, mode='valid')
    floor, leaks = ignore_leaks(f, floor)    # V20.9
    excess = yc - floor
    k_near = np.abs(f - np.rint(f / SPUR_STEP_MHZ) * SPUR_STEP_MHZ) <= SPUR_NEAR_MHZ
    for x in EXTRA_SPURS_MHZ:
        k_near |= np.abs(f - x) <= SPUR_NEAR_MHZ
    if not artifacts:
        k_near = np.zeros(f.size, dtype=bool)
    centre = []                      # one centre point per spur
    spur = np.zeros(f.size, dtype=bool)
    cands = list(np.arange(np.ceil(f[0] / SPUR_STEP_MHZ), np.floor(f[-1] / SPUR_STEP_MHZ) + 1) * SPUR_STEP_MHZ)
    cands += [x for x in EXTRA_SPURS_MHZ if f[0] <= x <= f[-1]]
    if not artifacts:
        cands = []
    for kf in sorted(cands):
        m = np.flatnonzero(np.abs(f - kf) <= SPUR_NEAR_MHZ)
        if not m.size:
            continue
        i = m[np.argmax(excess[m])]
        if excess[i] < SPUR_DB:
            continue
        centre.append(i)
        spur[max(0, i - SPUR_WIDEN):i + SPUR_WIDEN + 1] = True
    spur_pw = np.where(spur, np.maximum(from_db(yc) - from_db(floor), 0.0), 0.0)
    spurs = [[round(float(f[i]), 4), round(float(excess[i]), 1)] for i in centre]
    # everything else that sticks out is not the dongle: a transmitter nearby
    # leaks into the dongle even without antenna. Not removed, only reported.
    external = []
    ext = (excess >= EXTERNAL_DB) & ~spur & ~k_near
    if ext.any():
        idx = np.flatnonzero(ext)
        for grp in np.split(idx, np.flatnonzero(np.diff(idx) > 4) + 1):
            top = grp[excess[grp] >= excess[grp].max() - 0.5]
            i = top[top.size // 2]           # centre of a flat top
            external.append([round(float(f[i]), 3), round(float(excess[i]), 1)])
    prof = dict(
        version=PROFILE_VERSION,
        freq=f, floor_db=floor, spur_pw=spur_pw, ripple_db=ripple,
        start_mhz=float(start_mhz), period_bins=int(period_bins),
        ripple_bin_mhz=round(_step_of(f), 7),       # V23.2: the width of a cell of the wave
        floor_ref_db=float(np.median(floor)),
        spurs=spurs,
        external=external,
        leaks=leaks,
        meta=dict(meta or {}),
    )
    if hf is not None:
        prof['hf_lines'] = hf
    if hf_freq is not None:
        prof['hf_freq'] = hf_freq
        prof['hf_floor_db'] = hf_floor
    prof['meta'].setdefault('created', time.strftime('%Y-%m-%d %H:%M:%S'))
    return prof


def find_hf_lines(f_mhz, y_db):
    """V22.14: [[MHz, dB over the surroundings]] of the narrow lines below
    HF_BELOW_MHZ in a scan without antenna."""
    f = np.asarray(f_mhz, dtype=np.float64)
    y = np.asarray(y_db, dtype=np.float64)
    if f.size < 25:
        return []
    step = float(np.median(np.diff(f)))
    if not step_supported(step):
        return []
    p = from_db(y)
    out = []
    for i in range(10, f.size - 10):
        if f[i] >= HF_BELOW_MHZ - 0.5 * BIN_MHZ:
            break
        if y[i] < y[i - 1] or y[i] <= y[i + 1]:
            continue
        t = _tone(p, f, i, step)
        if t is not None and t[0] >= HF_LINE_MIN_DB:
            out.append([round(float(f[i]), 4), round(t[0], 1)])
    return out


def on_spur_grid(f_mhz):
    return abs(f_mhz - round(f_mhz / SPUR_STEP_MHZ) * SPUR_STEP_MHZ) <= SPUR_NEAR_MHZ or \
        any(abs(f_mhz - x) <= SPUR_NEAR_MHZ for x in EXTRA_SPURS_MHZ)


def hide_hf_lines(f_mhz, y_db, lines):
    """V22.14: hide the dongle's own lines below HF_BELOW_MHZ that the
    calibration knows (``lines``: [[MHz, dB without antenna]]). A line is
    hidden while it looks like one narrow tone and stands at most
    SPUR_CAL_MARGIN_DB above its level without antenna; a stronger one is
    kept (may be a transmitter). Lines on the 14.4 MHz grid are left to
    hide_spurs. Returns (y_db, hidden MHz, kept [[MHz, dB]])."""
    f = np.asarray(f_mhz, dtype=np.float64)
    y = np.asarray(y_db, dtype=np.float64).copy()
    hidden, kept = [], []
    if f.size < 25:
        return y, hidden, kept
    step = float(np.median(np.diff(f)))
    if not step_supported(step):
        return y, hidden, kept
    p = from_db(y)
    done = set()
    for item in lines or []:
        try:
            fr, db = float(item[0]), float(item[1])
        except (TypeError, ValueError, IndexError):
            continue
        if not np.isfinite(fr + db) or fr >= HF_BELOW_MHZ or on_spur_grid(fr):
            continue
        i = int(np.argmin(np.abs(f - fr)))
        if abs(f[i] - fr) > step:
            continue
        # the line may sit one point to the side (the grid of another start)
        j = max(range(max(i - 1, 0), min(i + 2, f.size)), key=lambda k: p[k])
        t = _tone(p, f, j, step)
        if j in done or t is None or t[0] < SPUR_MIN_DB:
            continue
        done.add(j)
        centre_db, line = t
        if centre_db > db + SPUR_CAL_MARGIN_DB:
            kept.append([round(float(f[j]), 4), round(centre_db, 1)])
            continue
        p[j - 2:j + 3] = line[2:7]
        hidden.append(round(float(f[j]), 4))
    return to_db(p), hidden, kept


PROFILE_ARRAYS = ('freq', 'floor_db', 'spur_pw', 'ripple_db', 'hf_freq', 'hf_floor_db')


def save_profile(prof, path):
    d = os.path.dirname(path)
    if d and not os.path.isdir(d):
        os.makedirs(d)
    info = {k: v for k, v in prof.items() if k not in PROFILE_ARRAYS}
    extra = {k: prof[k] for k in ('hf_freq', 'hf_floor_db') if k in prof}
    tmp = path + '.tmp.npz'
    np.savez_compressed(tmp, freq=prof['freq'], floor_db=prof['floor_db'],
                        spur_pw=prof['spur_pw'], ripple_db=prof['ripple_db'],
                        info=np.array(json.dumps(info)), **extra)
    atomic.commit(tmp, path)
    return path


def load_profile(path):
    with np.load(path) as d:
        prof = json.loads(str(d['info']))
        for k in PROFILE_ARRAYS:
            if k in d.files:
                prof[k] = np.array(d[k])
    return prof


def receiver_profile(key=None):
    """V23: the profile ``key``, or that of the chosen receiver."""
    from wwb_scanner import dongles
    from wwb_scanner.receivers.profile import get_profile
    if key is None:
        other = dongles.active_other()
        key = None if other is None else other[0]
    return get_profile(key)


def profile_matches(prof, gain=None, sample_rate=None, period_bins=None):
    """'' when the profile fits these settings, else the reason."""
    m = prof.get('meta', {})
    mode = receiver_profile(m.get('device_key', 'rtlsdr')).gain_mode
    if m.get('gain_mode', '') != mode:
        return ('calibration was made with another gain table of the receiver: '
                'calibrate again without antenna')
    pg = m.get('gain')
    if gain is not None and pg is not None and abs(float(pg) - float(gain)) > GAIN_TOLERANCE_DB:
        receiver = receiver_profile(m.get('device_key', 'rtlsdr'))
        return 'calibration was made at gain %s, the scan uses %s' % (
            receiver.gain_text(pg), receiver.gain_text(gain))
    ps = m.get('sample_rate')
    if sample_rate is not None and ps is not None and abs(float(ps) - float(sample_rate)) > 1:
        return 'calibration was made at %.3f MS/s, the scan uses %.3f MS/s' % (ps / 1e6, sample_rate / 1e6)
    if period_bins is not None and int(prof.get('period_bins', period_bins)) != int(period_bins):
        return 'calibration was made with another tile step'
    return ''


# ---------------------------------------------------------------- cleaning

def spur_freqs(f_lo, f_hi):
    """Frequencies (MHz) where the dongle makes its own carriers."""
    k0 = int(np.ceil(f_lo / SPUR_STEP_MHZ))
    k1 = int(np.floor(f_hi / SPUR_STEP_MHZ))
    out = [round(k * SPUR_STEP_MHZ, 4) for k in range(max(k0, 1), k1 + 1)]
    out += [x for x in EXTRA_SPURS_MHZ if f_lo <= x <= f_hi]
    return sorted(out)


# A narrow line on the receiver's grid is named when it stands this high over the floor and
# has fallen by as much 75 kHz away. Looser than the shape test of the hidden RTL spurs
# (_tone): the Airspy's strong lines have side lines about 100 kHz away, and nothing is removed.
OWN_LINE_MIN_DB = 6.0
OWN_LINE_FALL_MHZ = 0.075
OWN_LINE_FLOOR_MHZ = (0.125, 0.3)       # the floor around is looked at from here to there


# V23: what a receiver with own lines shows without antenna is remembered line by line,
# at any frequency, and hidden in a scan up to that level (decision of the owner,
# 08.12.2026: the grid of its clocks alone left 30 MHz lines, side lines and the ends of
# the range). Between two terminated scans 99 % of the line peaks moved by 2.2 dB at
# most, between the passes of one Max Hold by 3.3 dB; a signal read 5...26 dB higher.
OWN_CAL_MIN_DB = 3.0                # TODO-HW: one receiver; over the local floor
OWN_CAL_FLOOR_MHZ = 1.5             # width of the running median that is the local floor
OWN_CAL_MAX_MHZ = 0.4               # wider is a signal or the floor shape, not a line
OWN_LINE_MARGIN_DB = 4.0            # TODO-HW: one receiver
OWN_LINE_GRID_MARGIN_DB = 9.0       # TODO-HW: one receiver; a line on profile.own_line_fixed_grid_mhz
OWN_LINE_SHOW_DB = 2.0              # less over the floor in a scan: nothing to hide
OWN_LINE_BESIDE_MHZ = 0.1           # a stronger signal this close keeps the line
OWN_LINE_RING_MHZ = 0.3             # the floor that replaces a line is read this far out


# Own lines on the grid of the receiver's clocks (profile.own_line_fixed_grid_mhz): one line
# read 5 dB apart in two calibrations of one evening (600 MHz, 17.12.2026), so their level
# is the higher of the last two calibrations.
OWN_GRID_TOL_MHZ = 0.06
# A line of the clocks fits in three points. It is remembered, compared and hidden by them
# alone when its top is this far above the points two steps away: joined to what stands
# beside it (GSM on 959.8 MHz beside 960.0) it stayed or was hidden with its neighbour.
OWN_NARROW_FALL_DB = 6.0            # TODO-HW: one receiver
# Only a line that goes on further than this from its top is cut: nearer are its own
# side lines (480 MHz has them at +-100 kHz), which stay hidden with it as before.
OWN_NARROW_OWN_POINTS = 4
# Downlinks of the mobile networks (Europe: LTE 800, GSM 900). Base stations are received
# without antenna too; learned as own lines they would be hidden (938.0 and 820.6 MHz,
# 17.12.2026). Off the grid nothing in them is an own line.
CELL_DOWNLINKS_MHZ = ((791., 821.), (925., 960.))


def _own_line_learned(first, levels, step, grid_mhz):
    mid = float(first) + 0.5 * step * (len(levels) - 1)
    return _on_grid(first, levels, step, grid_mhz) or \
        not any(lo <= mid <= hi for lo, hi in CELL_DOWNLINKS_MHZ)


def _on_grid(first, levels, step, grid_mhz):
    """Is the top of a remembered line at a multiple of ``grid_mhz``?"""
    if not grid_mhz:
        return False
    top = np.asarray(levels, dtype=np.float64)
    mhz = float(first) + step * float(np.mean(np.flatnonzero(top == top.max())))
    return abs(mhz - grid_mhz * round(mhz / grid_mhz)) <= OWN_GRID_TOL_MHZ


def split_grid_lines(lines, step, grid_mhz):
    """``lines`` with every narrow grid line cut out of what it was remembered
    together with (calibrations made before find_own_lines knew the grid)."""
    out = []
    for first, levels in lines:
        lv = list(levels)
        cuts = []
        for k in range(int(np.ceil(first / grid_mhz)), int(np.floor((first + step * (len(lv) - 1)) / grid_mhz)) + 1):
            j = int(round((k * grid_mhz - first) / step))
            for c in (j, j - 1, j + 1):
                if c < 1 or c + 1 >= len(lv) or not lv[c - 1] == lv[c] == lv[c + 1]:
                    continue
                if max(c, len(lv) - 1 - c) <= OWN_NARROW_OWN_POINTS + 1:
                    continue            # nothing is joined to it
                if (c < 3 or lv[c] - lv[c - 3] >= OWN_NARROW_FALL_DB) and \
                        (c + 3 >= len(lv) or lv[c] - lv[c + 3] >= OWN_NARROW_FALL_DB):
                    cuts.append(c)
                    break
        start = 0
        for c in cuts:
            if c - 2 > start:
                out.append([round(first + step * start, 4), lv[start:c - 2]])
            out.append([round(first + step * (c - 1), 4), lv[c - 1:c + 2]])
            start = c + 3
        if not cuts:
            out.append([first, lv])
        elif start < len(lv):
            out.append([round(first + step * start, 4), lv[start:]])
    return out


def combine_own_lines(current, previous, step, grid_mhz):
    """``current`` (own_lines_cal of a calibration) with the grid lines of the
    calibration before it: the higher level point by point, and its own where
    ``current`` has none. Lines off the grid are those of ``current`` alone."""
    out = [[first, list(levels)] for first, levels in current]
    for first, levels in previous:
        if not _on_grid(first, levels, step, grid_mhz):
            continue
        a = int(round(first / step))
        for line in out:
            b = int(round(line[0] / step))
            # overlap first: the grid test for every pair of lines stopped the window
            if (a < b + len(line[1]) and b < a + len(levels)
                    and _on_grid(line[0], line[1], step, grid_mhz)):
                lo = min(a, b)
                both = np.full(max(a + len(levels), b + len(line[1])) - lo, -np.inf)
                both[b - lo:b - lo + len(line[1])] = line[1]
                np.maximum(both[a - lo:a - lo + len(levels)], levels, out=both[a - lo:a - lo + len(levels)])
                line[0] = min(line[0], first)
                line[1] = [float(v) for v in both]
                break
        else:
            out.append([first, list(levels)])
    return sorted(out, key=lambda e: e[0])


def _own_lines_to_hide(prof, path):
    """The own lines a scan hides by, from the profile read from ``path`` and its
    .prev.npz. In memory only: each file keeps what its calibration measured."""
    meta = prof.get('meta', {})
    lines = meta.get('own_lines_cal')
    grid = receiver_profile(meta.get('device_key', 'rtlsdr')).own_line_fixed_grid_mhz
    freq = prof.get('freq')
    if not lines or not grid or freq is None or len(freq) < 2:
        return
    step = float(np.median(np.diff(freq)))
    lines = split_grid_lines(lines, step, grid)
    prev_path = path[:-4] + '.prev.npz'
    if os.path.exists(prev_path):
        try:
            prev = load_profile(prev_path)
            pm = prev.get('meta', {})
            same = all(pm.get(k) == meta.get(k) for k in ('serial', 'device_key', 'window_size')) and \
                abs(float(np.median(np.diff(prev['freq']))) - step) < 1e-6 and \
                not profile_matches(prev, meta.get('gain'), meta.get('sample_rate'),
                                    prof.get('period_bins')) and \
                prev.get('floor_ref_db', -200.) <= CAL_FLOOR_MAX_DB
            if same:
                lines = combine_own_lines(lines, split_grid_lines(pm.get('own_lines_cal') or [], step, grid),
                                          step, grid)
        except Exception as exc:
            logger.warning('previous calibration %s is not used for the own lines: %s', prev_path, exc)
    meta['own_lines_cal'] = [e for e in lines if _own_line_learned(e[0], e[1], step, grid)]


def _local_floor(y, step):
    half = min(int(round(0.5 * OWN_CAL_FLOOR_MHZ / step)), y.size - 1)
    pad = np.pad(y, half, mode='reflect')   # 'edge' would hide a line at an end of the range
    return np.median(np.lib.stride_tricks.sliding_window_view(pad, 2 * half + 1), axis=1)


def _narrow_grid_points(f, y, floor, step, grid_mhz):
    """Indices of the tops of narrow lines at multiples of ``grid_mhz``."""
    out = []
    if not grid_mhz:
        return out
    for k in range(int(np.ceil(f[0] / grid_mhz)), int(np.floor(f[-1] / grid_mhz)) + 1):
        j = int(np.argmin(np.abs(f - k * grid_mhz)))
        if abs(f[j] - k * grid_mhz) > 0.6 * step or j < 3 or j + 3 >= f.size:
            continue
        i = max((j, j - 1, j + 1), key=lambda n: y[n])
        if abs((f[i + 2] - f[i - 2]) - 4 * step) > 0.5 * step:
            continue                    # gap in the scan here
        if y[i] - floor[i] < OWN_CAL_MIN_DB or y[i] - max(y[i - 2], y[i + 2]) < OWN_NARROW_FALL_DB:
            continue
        lo = hi = i                     # the run above the floor, gaps of one point included
        while lo >= 2 and (y[lo - 1] - floor[lo - 1] >= OWN_CAL_MIN_DB or y[lo - 2] - floor[lo - 2] >= OWN_CAL_MIN_DB):
            lo -= 1
        while hi + 2 < f.size and (y[hi + 1] - floor[hi + 1] >= OWN_CAL_MIN_DB or y[hi + 2] - floor[hi + 2] >= OWN_CAL_MIN_DB):
            hi += 1
        if max(i - lo, hi - i) > OWN_NARROW_OWN_POINTS:
            out.append(i)
    return out


def find_own_lines(f_mhz, y_db, grid_mhz=0.):
    """[[MHz of the first point, [dB, ...]], ...] of the narrow lines of a scan
    without antenna. Each level is the highest of the point and its neighbours,
    and one point is added on each side. A narrow line at a multiple of
    ``grid_mhz`` is its top and one point on each side, whatever stands beside it."""
    f = np.asarray(f_mhz, dtype=np.float64)
    y = np.asarray(y_db, dtype=np.float64)
    if f.size < 25:
        return []
    step = float(np.median(np.diff(f)))
    if not step_supported(step):
        return []
    floor = _local_floor(y, step)
    narrow = _narrow_grid_points(f, y, floor, step, grid_mhz)
    above = y - floor >= OWN_CAL_MIN_DB
    for i in narrow:
        above[i - 2:i + 3] = False
    rest = y.copy()                     # the levels beside a narrow line are read without it
    for i in narrow:
        rest[i - 1:i + 2] = floor[i]
    top = np.maximum(rest, np.maximum(np.r_[rest[1:], rest[-1]], np.r_[rest[0], rest[:-1]]))
    out = [[round(float(f[i - 1]), 4), [round(float(y[i]), 1)] * 3] for i in narrow]
    idx = np.flatnonzero(above)
    if not idx.size:
        return out
    for run in np.split(idx, np.flatnonzero(np.diff(idx) > 2) + 1):
        if (run[-1] - run[0]) * step > OWN_CAL_MAX_MHZ:
            continue
        a, b = max(run[0] - 1, 0), min(run[-1] + 2, f.size)
        out.append([round(float(f[a]), 4), [round(float(v), 1) for v in top[a:b]]])
    return sorted(out, key=lambda e: e[0])


def hide_own_lines(f_mhz, y_db, found, known, grid_mhz=0., excess=None):
    """(new values, hidden MHz, lines left). Each line of ``known``
    (find_own_lines of the calibration) that is nowhere more than
    OWN_LINE_MARGIN_DB above its level (OWN_LINE_GRID_MARGIN_DB for a line at a
    multiple of ``grid_mhz``) is replaced by the floor around it. A
    stronger one stays: it can be a transmitter. A weaker transmitter exactly
    there is hidden with the line. ``excess``, a dict when given, gets {MHz of a line
    that stays: dB over its calibrated level}. ``found`` (own_grid_lines of this scan):
    those the calibration does not know are left too."""
    f = np.asarray(f_mhz, dtype=np.float64)
    y = np.asarray(y_db, dtype=np.float64)
    out = y.copy()
    if not known or f.size < 25:
        return out, [], list(found)
    step = float(np.median(np.diff(f)))
    floor = _local_floor(y, step)
    lines, in_a_line = [], np.zeros(f.size, dtype=bool)
    for first, levels in known:
        want = float(first) + step * np.arange(len(levels))
        at = np.clip(np.searchsorted(f, want - 0.5 * step), 0, f.size - 1)
        there = np.abs(f[at] - want) <= 0.6 * step          # not in a gap or outside the scan
        if there.any():
            on = _on_grid(first, levels, step, grid_mhz)
            margin = OWN_LINE_GRID_MARGIN_DB if on else OWN_LINE_MARGIN_DB
            narrow = on and len(levels) == 3 and bool(there.all())
            lines.append((at[there], np.asarray(levels, dtype=np.float64)[there], margin, narrow))
            in_a_line[at[there]] = True
    hidden, left = [], []
    for at, levels, margin, narrow in lines:
        i = int(at[np.argmax(y[at])])
        over = float(y[i] - floor[i])
        # beside the line too (other remembered lines apart): the skirt of a signal
        beside = ~in_a_line & (f >= f[at[0]] - OWN_LINE_BESIDE_MHZ) & (f <= f[at[-1]] + OWN_LINE_BESIDE_MHZ)
        signal = np.any(y[at] > levels + margin)
        if narrow:
            # judged by its own points; high on both sides and no top: a wide signal
            sides = min(y[max(at[1] - 2, 0)], y[min(at[1] + 2, f.size - 1)])
            signal = signal or (sides - floor[i] >= OWN_NARROW_FALL_DB and y[i] - sides < OWN_NARROW_FALL_DB)
        else:
            signal = signal or np.any(y[beside] > levels.max() + margin)
        if signal:
            if over >= OWN_LINE_MIN_DB:
                # the third number: how far the line is over what the calibration saw there.
                # With the antenna 480 MHz read 21 dB over it (17.12.2026): pickup, not the dongle.
                louder = float(np.max(y[at] - levels))
                left.append([round(float(f[i]), 4), round(over, 1)])
                if louder > 0 and excess is not None:
                    excess[left[-1][0]] = round(louder, 1)
            continue
        if over < OWN_LINE_SHOW_DB:
            continue
        ring = ~in_a_line & (f >= f[at[0]] - OWN_LINE_RING_MHZ) & (f <= f[at[-1]] + OWN_LINE_RING_MHZ)
        level = float(np.median(y[ring])) if ring.any() else float(floor[i])
        out[at] = np.minimum(y[at], level)
        hidden.append(round(float(f[i]), 4))
    for mhz, over in found:
        i = int(np.argmin(np.abs(f - mhz)))
        if not in_a_line[max(i - 1, 0):i + 2].any():
            left.append([mhz, over])
    return out, hidden, sorted(left)


def own_grid_lines(f_mhz, y_db, grid_mhz):
    """[[MHz, dB over the floor], ...]: narrow lines at multiples of ``grid_mhz``
    (profile.own_line_grid_mhz). Nothing is changed: a transmitter there looks
    the same. Empty when the points are too wide for the shape test."""
    f = np.asarray(f_mhz, dtype=np.float64)
    if not grid_mhz or f.size < 25:
        return []
    step = float(np.median(np.diff(f)))
    if not step_supported(step):
        return []
    y = np.asarray(y_db, dtype=np.float64)
    fall = int(round(OWN_LINE_FALL_MHZ / step))
    near, far = [int(round(d / step)) for d in OWN_LINE_FLOOR_MHZ]
    out = []
    for k in range(int(np.ceil(f[0] / grid_mhz)), int(np.floor(f[-1] / grid_mhz)) + 1):
        i = int(np.argmin(np.abs(f - k * grid_mhz)))
        if abs(f[i] - k * grid_mhz) > 0.6 * step or i < far or i + far >= f.size:
            continue
        if abs((f[i + far] - f[i - far]) - 2 * far * step) > 0.5 * step:
            continue                    # gap in the scan here
        peak = y[i - 1:i + 2].max()
        floor = float(np.median(np.r_[y[i - far:i - near + 1], y[i + near:i + far + 1]]))
        if peak - floor >= OWN_LINE_MIN_DB and \
                peak - max(y[i - fall], y[i + fall]) >= OWN_LINE_MIN_DB:
            out.append([round(float(f[i]), 4), round(float(peak - floor), 1)])
    return out


def known_spur_levels(profile):
    """{MHz: dB above the floor without antenna} of the spur grid, from a
    calibration (its 'spurs'; calibrations made before V20.9 list the odd
    multiples of 14.4 MHz under 'external')."""
    out = {}
    if not profile:
        return out
    for key in ('spurs', 'external', 'hf_lines'):
        for item in profile.get(key) or []:
            try:
                fr, db = float(item[0]), float(item[1])
            except (TypeError, ValueError, IndexError):
                continue
            if on_spur_grid(fr):
                k = round(fr, 1)
                out[k] = max(out.get(k, 0.), db)
    return out


def remove_spurs(f_mhz, y_db):
    """As hide_spurs() with the default limit; returns (y_db, hidden)."""
    y, hidden, _ = hide_spurs(f_mhz, y_db)
    return y, hidden


def hide_spurs(f_mhz, y_db, limit_db=None, known=None):
    """Hide the dongle's own carriers (k x 14.4 MHz, 480 MHz).

    Such a carrier is one pure tone: exactly 3 points wide (centre and one
    point on each side, the window of the FFT), at a known frequency. With
    the antenna on, the dongle also receives its own carrier through the
    antenna, so its level can not be known in advance; the shape and the
    frequency can. Where the points 50-100 kHz away are at the level of
    the surroundings (nothing wide there), the 5 centre points get the
    level of the surroundings. A real transmitter on that frequency is
    wider than 100 kHz and stays untouched.

    V20.9: a narrow carrier there that stands more than ``limit_db``
    (SPUR_HIDE_MAX_DB) above the floor is NOT hidden: no own spur was ever
    that strong, so it may be a transmitter. ``known`` ({MHz: dB without
    antenna}, known_spur_levels()) raises the limit where the dongle's own
    spur is known to be stronger. limit_db=float('inf'): as before V20.9.
    Returns (y_db, hidden frequencies, kept [[MHz, dB above the floor], ...])."""
    f = np.asarray(f_mhz, dtype=np.float64)
    y = np.asarray(y_db, dtype=np.float64).copy()
    removed, kept = [], []
    known = known or {}
    if f.size < 25:
        return y, removed, kept
    step = float(np.median(np.diff(f)))
    if not step_supported(step):
        return y, removed, kept     # points wider than 35 kHz: shape test not valid
    if limit_db is None:
        # V23.2: the same power of a tone in the width of this point (20 dB at 25 kHz)
        limit_db = scaled_db(SPUR_HIDE_MAX_DB, step)
    p = from_db(y)
    for s in spur_freqs(f[0], f[-1]):
        i = int(np.argmin(np.abs(f - s)))
        if abs(f[i] - s) > 0.6 * step:
            continue
        tone = _tone(p, f, i, step)            # V22.14 (cq-01): one shape test
        if tone is None or tone[0] < SPUR_MIN_DB:
            continue
        centre_db, line = tone
        limit = max(float(limit_db), known.get(round(s, 1), -1e9) + SPUR_CAL_MARGIN_DB)
        if centre_db > limit:
            kept.append([round(float(f[i]), 4), round(float(centre_db), 1)])
            continue                # V20.9: too strong for an own spur
        p[i - 2:i + 3] = line[2:7]
        removed.append(round(float(f[i]), 4))
    return to_db(p), removed, kept


# V22.10 (decision of 23.11.2026): the comb of the user's own kit - narrow
# lines at n x 4.16 MHz (fit 22.11: n x 4.15996 MHz + 0.4 kHz, 1 point wide,
# +1.5 ... +6.5 dB over the floor), only with the antenna on, in scans from
# several cities and days (the laptop, its power or USB). It is treated like
# the dongle's own spurs: lines that fit the comb and look like one tone are
# hidden under the same switch ("Hide dongle's own spurs"); stronger ones are
# kept (may be a transmitter); the raw data stay untouched.
COMB_F0_MHZ = 4.15996
COMB_F0_SPAN_MHZ = 0.005      # the comb frequency is fitted within +-this
COMB_F0_STEP_MHZ = 0.00005
COMB_TOL_MHZ = 0.015          # a line within this of n x f0 (0.6 of a 25 kHz point)
COMB_MIN_DB = 1.0             # a candidate line: this much over the floor ...
COMB_HIDE_MAX_DB = 7.0        # ... hidden up to this much (stronger: kept, may be a transmitter)
COMB_MIN_LINES = 5            # the comb is there when this many lines fit ...
COMB_SIGMA = 5.0              # ... and that is this many sigma over chance
COMB_MIN_LINES_KNOWN = 2      # short scans: lines exactly at n x COMB_F0_MHZ (no fit)


def _tone(p, f, i, step):
    """Shape test of hide_spurs at point ``i`` (powers ``p``): returns
    (centre dB over the straight line under it, the line) or None when the
    points around are not those of one narrow tone.
    V23.2: with points narrower than 15 kHz the same test in kHz: the tone itself stays
    3 points wide (centre +-1, then +-2 as the foot of the Hann window), what the test
    asks for 75-100 kHz away and the floor 125-250 kHz away is looked at there (more
    points, averaged), so a signal of 200 kHz is no narrow tone at any Window Size."""
    if step < 0.6 * BIN_MHZ - 1e-9:
        return _tone_fine(p, f, i, step)
    if i < 10 or i > f.size - 11:
        return None
    if abs((f[i + 10] - f[i - 10]) - 20 * step) > 0.5 * step:
        return None                 # gap in the scan here
    left = float(np.median(p[i - 10:i - 4]))
    right = float(np.median(p[i + 5:i + 11]))
    x = np.arange(-4, 5)
    line = left + (right - left) * (x + 7.5) / 15.0
    seg = p[i - 4:i + 5]
    centre_db = to_db(seg[3:6].max()) - to_db(line[3:6].mean())
    shoulder_db = to_db(np.r_[seg[:2], seg[-2:]] / np.r_[line[:2], line[-2:]]).max()
    mid_db = to_db(np.r_[seg[2], seg[6]] / np.r_[line[2], line[6]]).max()
    if shoulder_db > SPUR_SHOULDER_DB or mid_db > max(SPUR_SHOULDER_DB, centre_db - 3.0):
        return None
    return float(centre_db), line


def _tone_fine(p, f, i, step):
    """_tone for points narrower than 15 kHz. Returns the 9 values of the line from
    -4 to +4 points like _tone (the 5 in the middle replace the tone)."""
    s = BIN_MHZ / step                       # points in 25 kHz
    a, b = int(round(5 * s)), int(round(10 * s))
    if i < b or i > f.size - 1 - b:
        return None
    if abs((f[i + b] - f[i - b]) - 2 * b * step) > 0.5 * step:
        return None                 # gap in the scan here
    left = float(np.median(p[i - b:i - a + 1]))
    right = float(np.median(p[i + a:i + b + 1]))
    x = np.arange(-b, b + 1)
    line = left + (right - left) * (x + 7.5 * s) / (15.0 * s)
    seg = p[i - b:i + b + 1]
    c = b
    centre_db = to_db(seg[c - 1:c + 2].max()) - to_db(line[c - 1:c + 2].mean())
    n3, n4 = int(round(3 * s)), int(round(4 * s))
    shoulder_db = max(
        to_db(seg[c - n4:c - n3 + 1].mean() / line[c - n4:c - n3 + 1].mean()),
        to_db(seg[c + n3:c + n4 + 1].mean() / line[c + n3:c + n4 + 1].mean()))
    mid_db = to_db(np.r_[seg[c - 2], seg[c + 2]] / np.r_[line[c - 2], line[c + 2]]).max()
    if shoulder_db > SPUR_SHOULDER_DB or mid_db > max(SPUR_SHOULDER_DB, centre_db - 3.0):
        return None
    return float(centre_db), line[c - 4:c + 5]


def _comb_candidates(f, y):
    """Local maxima COMB_MIN_DB or more over the running median: indices.
    V23.2: the running median covers 0.5 MHz at every point width; in finer points the
    noise of a point is larger, so a candidate must also stand 4 sigma of that noise up."""
    step = _step_of(f)
    med = _baseline(y, 21, step)
    up = y - med
    thr = COMB_MIN_DB
    if step < 0.6 * BIN_MHZ - 1e-9:
        sigma = 1.4826 * float(np.median(np.abs(up - np.median(up))))
        thr = max(COMB_MIN_DB, 4.0 * sigma)
    i = np.arange(1, y.size - 1)
    peak = (y[i] >= y[i - 1]) & (y[i] >= y[i + 1]) & (up[i] >= thr)
    return i[peak]


def find_comb(f_mhz, y_db, f0=None):
    """The comb of the kit in a scan: (f0 MHz, [indices of its lines]) or
    (None, []) when it is not there (V22.10).

    Candidates are narrow local peaks; the comb frequency is fitted near
    COMB_F0_MHZ. It is accepted only when at least COMB_MIN_LINES lines fit
    and that is COMB_SIGMA standard deviations above what the same number
    of peaks would give by chance (Poisson)."""
    f = np.asarray(f_mhz, dtype=np.float64)
    y = np.asarray(y_db, dtype=np.float64)
    if f.size < 200:
        return None, []
    step = float(np.median(np.diff(f)))
    if not step_supported(step):
        return None, []
    cand = _comb_candidates(f, y)
    if cand.size < COMB_MIN_LINES_KNOWN:
        return None, []
    fc = f[cand]
    f0s = ([float(f0)] if f0 else
           np.arange(COMB_F0_MHZ - COMB_F0_SPAN_MHZ, COMB_F0_MHZ + COMB_F0_SPAN_MHZ + 1e-12, COMB_F0_STEP_MHZ))
    best = (0, None, None)
    for g in f0s:
        d = np.abs(fc - np.round(fc / g) * g)
        hit = d <= COMB_TOL_MHZ
        n = int(hit.sum())
        if n > best[0]:
            best = (n, float(g), cand[hit])
    n, g, idx = best
    if g is None:
        return None, []
    # chance: every candidate falls within +-tol of some line with p = 2 tol / f0;
    # the f0 search is a few hundred tries, hence COMB_SIGMA
    lam = cand.size * 2 * COMB_TOL_MHZ / g
    if n >= COMB_MIN_LINES and n >= lam + COMB_SIGMA * np.sqrt(max(lam, 1.)) + 1:
        return g, [int(i) for i in idx]
    if f0:
        return None, []
    # a short scan has too few lines for the fit: the known comb frequency,
    # every candidate there (chance of two at once in a 10 MHz scan ~1e-4)
    d = np.abs(fc - np.round(fc / COMB_F0_MHZ) * COMB_F0_MHZ)
    hit = d <= COMB_TOL_MHZ
    lam = cand.size * 2 * COMB_TOL_MHZ / COMB_F0_MHZ
    n = int(hit.sum())
    if n >= COMB_MIN_LINES_KNOWN and n >= lam + 3. * np.sqrt(lam) + 1.5 and f[-1] - f[0] < 60.:
        return COMB_F0_MHZ, [int(i) for i in cand[hit]]
    return None, []


def hide_comb(f_mhz, y_db, limit_db=None):
    """Hide the lines of the kit's comb (find_comb) that look like one narrow
    tone and stand at most ``limit_db`` (COMB_HIDE_MAX_DB) over the floor.
    Returns (y_db, info) with info = {'f0_mhz', 'hidden': [MHz], 'kept':
    [[MHz, dB]]} or None when there is no comb."""
    f = np.asarray(f_mhz, dtype=np.float64)
    y = np.asarray(y_db, dtype=np.float64).copy()
    g, idx = find_comb(f, y)
    if g is None:
        return y, None
    step = float(np.median(np.diff(f)))
    limit = scaled_db(COMB_HIDE_MAX_DB, step) if limit_db is None else float(limit_db)
    p = from_db(y)
    hidden, kept = [], []
    for i in idx:
        t = _tone(p, f, i, step)
        if t is None:
            continue
        centre_db, line = t
        if centre_db < SPUR_MIN_DB:
            continue
        if centre_db > limit:
            kept.append([round(float(f[i]), 4), round(centre_db, 1)])
            continue
        p[i - 2:i + 3] = line[2:7]
        hidden.append(round(float(f[i]), 4))
    return to_db(p), {'f0_mhz': round(g, 5), 'hidden': hidden, 'kept': kept}


def _ripple_width_fits(profile, step_mhz):
    """V23.2: the wave of a calibration can be used when its cells mean the same piece of
    the tile step as in this scan: it was measured at the same width of the points. A
    calibration made before V23.2 counted its cells in 25 kHz whatever the Window Size."""
    rb = profile.get('ripple_bin_mhz', BIN_MHZ)
    try:
        return abs(float(rb) - step_mhz) <= 0.02 * step_mhz
    except (TypeError, ValueError):
        return False


def clean(f_mhz, y_db, start_mhz, period_bins, profile=None, ripple=True,
          spurs=True, flatten=True, default_ripple=None, spur_limit_db=None,
          spur_profile=None):
    """Return (clean_db, info). Ripple and spurs need no calibration; the
    floor shape (flatten) needs the profile of a calibration scan.
    V20.9: ``spur_profile`` (default: ``profile``) only tells how strong the
    dongle's own spurs are without antenna (see hide_spurs)."""
    f = np.asarray(f_mhz, dtype=np.float64)
    y = np.asarray(y_db, dtype=np.float64).copy()
    info = {'ripple': None, 'spurs': False, 'flatten': False}
    if f.size == 0:
        return y, info
    step = _step_of(f)
    if ripple:
        r, n = measure_ripple(f, y, start_mhz, period_bins, bin_mhz=step)
        src = 'scan'
        if r is None or n < RIPPLE_MIN_PERIODS:
            r, src = None, None
            if profile is not None and int(profile.get('period_bins', 0)) == int(period_bins) \
                    and _ripple_width_fits(profile, step):
                r, src = np.asarray(profile['ripple_db']), 'calibration'
            elif default_ripple is not None and len(default_ripple) == period_bins:
                r, src = np.asarray(default_ripple, dtype=float), 'default'
        if r is not None:
            y = remove_ripple(f, y, start_mhz, r, bin_mhz=step, period_bins=period_bins)
            info['ripple'] = src
            info['ripple_pp_db'] = round(float(np.ptp(r)), 2)
    if spurs:
        if not step_supported(step):
            # V23.2: nothing is hidden at points this wide, and the status line says so
            info['spurs_skipped'] = round(float(step), 6)
        y, gone, kept = hide_spurs(f, y, spur_limit_db,
                                   known_spur_levels(spur_profile if spur_profile is not None else profile))
        info['spurs'] = True
        info['spurs_removed'] = gone
        info['spurs_kept'] = kept
        if spur_limit_db is None:
            spur_limit_db = scaled_db(SPUR_HIDE_MAX_DB, step)    # V23.2: as hide_spurs sets it
        info['spur_limit_db'] = None if np.isinf(spur_limit_db) else float(spur_limit_db)
        if f[0] < HF_BELOW_MHZ - 0.5 * BIN_MHZ:
            # V22.14: own lines below 31 MHz, known from the calibration only
            known_from = spur_profile if spur_profile is not None else profile
            lines = None if known_from is None else known_from.get('hf_lines')
            y, gone_hf, kept_hf = hide_hf_lines(f, y, lines)
            info['hf'] = {'hidden': gone_hf, 'kept': kept_hf}
            if lines is None:
                info['hf']['unknown'] = True
        # V22.10: the comb of the kit, under the same switch
        y, comb = hide_comb(f, y)
        if comb is not None:
            info['comb'] = comb
    if profile is not None and flatten:
        pf = np.asarray(profile['freq'], dtype=np.float64)
        inside = (f >= pf[0] - 0.5 * BIN_MHZ) & (f <= pf[-1] + 0.5 * BIN_MHZ)
        floor = np.interp(f, pf, profile['floor_db'])
        ref = float(profile.get('floor_ref_db', np.median(profile['floor_db'])))
        y = np.where(inside, y - (floor - ref), y)
        info['flatten'] = True
        info['floor_ref_db'] = round(ref, 2)
        hf_f, hf_floor = profile.get('hf_freq'), profile.get('hf_floor_db')
        if hf_f is not None and hf_floor is not None and len(hf_f) > 1:
            # V23.1: the floor below 31 MHz, from the same calibration
            hf_f = np.asarray(hf_f, dtype=np.float64)
            low = (~inside) & (f >= hf_f[0] - 0.5 * BIN_MHZ) & (f <= hf_f[-1] + 0.5 * BIN_MHZ)
            if low.any():
                y = np.where(low, y - (np.interp(f, hf_f, hf_floor) - ref), y)
                info['hf_flatten'] = True
    return y, info


# ---------------------------------------------------------------- calibration files

# V23.1: samples of one tile in a floor calibration (2048 x 40, the tested tile), whatever
# Sweeps Per Scan the scans use. A tile takes about 43 ms + 0.85 ms per sweep: 80 sweeps
# 4.2 min, 40 sweeps 2.9 min (estimates from the logs of the user's PC). The noise of
# 40 sweeps (0.11 dB per tile) is far below the 0.5 dB at which a spur is told from the
# floor; on the three terminated scans of 02.12.2026 it changes 1-4 of 89 spurs, two real
# calibrations at 80 sweeps differ by 8-17.
CALIBRATION_TILE_SAMPLES = 2048 * 40
CALIBRATION_RANGE_MHZ = (MIN_FREQ_MHZ, MAX_FREQ_MHZ)   # V22.14: from 0.5 MHz (before: 31)


def calibration_dir():
    # V22.0: the data folder is set in one place (wwb_scanner/paths.py);
    # V22.4: the folder of the active dongle (wwb_scanner/dongles.py)
    from wwb_scanner import paths
    return paths.calibration_dir()


def default_window(sample_rate):
    """The standard Window Size of a sample rate (96 at 2.4 MS/s): points of about 25 kHz."""
    from wwb_scanner.scanner.config import window_size_for
    return window_size_for(float(sample_rate))


def _window_key(window, sample_rate):
    """None for the standard window (its calibration file keeps the name it had before
    V23.2), else the window as a whole number."""
    if not window:
        return None
    window = int(window)
    return None if window == default_window(sample_rate) else window


def profile_path(gain, sample_rate, window=None):
    """V23.2: a floor calibration belongs to one Window Size (point width, tile step, ripple
    cells): the standard window keeps the old name, another one gets ``_w<window>``."""
    key = _window_key(window, sample_rate)
    return os.path.join(calibration_dir(), 'dongle_gain%04.1f_fs%.0fk%s.npz' % (
        float(gain), float(sample_rate) / 1e3, '' if key is None else '_w%d' % key))


def calibrated_windows(gain, sample_rate):
    """Window Sizes that have a floor calibration for this gain and sample rate (sorted)."""
    import glob
    import re
    base = profile_path(gain, sample_rate)[:-4]
    found = set()
    for path in glob.glob(glob.escape(base) + '*.npz'):
        name = path[len(base):]
        m = re.fullmatch(r'_w(\d+)\.npz', name)
        if m:
            found.add(int(m.group(1)))
        elif name == '.npz':
            try:
                w = int(load_profile(path).get('meta', {}).get('window_size') or 0)
            except Exception:
                w = 0
            found.add(w or default_window(sample_rate))
    return sorted(found)


def find_profile(gain, sample_rate, period_bins=None, window=None):
    """(profile, '') or (None, reason) for the scan settings. ``window``: the Window Size of
    the scan (V23.2: one calibration file per window); None: the standard window."""
    try:
        path = profile_path(gain, sample_rate, window)
    except (TypeError, ValueError):
        return None, 'gain unknown'
    key = _window_key(window, sample_rate)
    if key is not None and not os.path.exists(path):
        # before V23.2 a calibration of any window was written under the standard name (F-5)
        old = profile_path(gain, sample_rate)
        try:
            if os.path.exists(old) and int(load_profile(old).get('meta', {}).get('window_size') or 0) == key:
                path = old
        except Exception as exc:
            logger.warning('calibration file %s can not be read: %s', old, exc)
    if not os.path.exists(path):
        gain_text = receiver_profile().gain_text(gain)
        if key is None:
            text = 'no calibration for gain %s (Scan settings > Calibrate dongle)' % gain_text
        else:
            text = 'no calibration for gain %s at Window Size %d (Scan settings > Calibrate dongle)' % (
                gain_text, key)
        have = [w for w in calibrated_windows(gain, sample_rate) if w != (key or default_window(sample_rate))]
        if have:
            text += '; ' + 'calibrated at Window Size %s' % ', '.join(str(w) for w in have)
        return None, text
    try:
        prof = load_profile(path)
    except Exception as exc:
        logger.warning('calibration file %s can not be read: %s', path, exc)
        return None, 'calibration file damaged, calibrate again'
    why = profile_matches(prof, gain, sample_rate, period_bins)
    made = int(prof.get('meta', {}).get('window_size') or 0)
    want = int(window) if window else default_window(sample_rate)
    if not why and window and made and made != want:
        # before V23.2 a calibration of any window was written under the standard name
        why = 'calibration was made at Window Size %d, the scan uses %d' % (made, want)
    if not why and int(prof.get('version', 1)) < 2:
        # V20.9: made before the leak check - the same check now, in memory
        # (the file stays as it is; floor_ref_db too, levels do not move)
        try:
            prof['floor_db'], prof['leaks'] = ignore_leaks(prof['freq'], prof['floor_db'])
        except Exception:
            logger.exception('leak check of %s', path)
    if not why and prof.get('floor_ref_db', -200.) > CAL_FLOOR_MAX_DB:
        # V20.7.3: saved before the check existed (10.11 20:44: floor -65 dB)
        why = ('the calibration of %s is broken (floor %.1f dB, the dongle alone gives about -96 dB): '
               'calibrate again without antenna' % (prof.get('meta', {}).get('created', '?'), prof['floor_ref_db']))
    if not why:
        _own_lines_to_hide(prof, path)
    return (None, why) if why else (prof, '')


def status_text(gain, sample_rate, window=None):
    if gain is None:
        return ''
    prof, why = find_profile(gain, sample_rate, window=window)
    key = _window_key(window, sample_rate)
    if prof is None and key is not None:
        return 'Not calibrated for gain %s at Window Size %d: the floor is not levelled. Spurs and ripple ' \
               'are removed without calibration.' % (receiver_profile().gain_text(gain), key)
    if prof is None:
        return 'Not calibrated for gain %s: the floor is not levelled. Spurs and ripple ' \
               'are removed without calibration.' % receiver_profile().gain_text(gain)
    m = prof.get('meta', {})
    rx = receiver_profile(m.get('device_key', 'rtlsdr'))
    if rx.has_rtl_artifacts:
        template, count = 'Calibrated %s at gain %s: floor %.1f dB, %d own spurs.', len(prof.get('spurs', []))
    else:
        template = 'Calibrated %s at gain %s: floor %.1f dB, %d own lines remembered.'
        count = len(m.get('own_lines_cal') or [])
    text = template % (m.get('created', '?'), rx.gain_text(m.get('gain', gain)),
                       prof.get('floor_ref_db', 0.), count)
    if key is not None:
        text += ' Made at Window Size %d.' % key
    if 'hf_lines' in prof:
        text += ' %d own lines below %.0f MHz.' % (len(prof['hf_lines']), HF_BELOW_MHZ)
        if 'hf_freq' not in prof:
            # V23.1: made before the floor below 31 MHz was kept
            text += ' The floor below %.0f MHz is not levelled: calibrate again.' % HF_BELOW_MHZ
    elif m.get('device_key', 'rtlsdr') == 'rtlsdr':
        text += ' Made without the range below %.0f MHz: the own lines there are not hidden, ' \
                'calibrate again.' % HF_BELOW_MHZ
    ext = (prof.get('external') or []) if rx.has_rtl_artifacts else []
    if ext:
        text += ' %d outside signal(s) were received during the calibration.' % len(ext)
    leaks = prof.get('leaks') or []
    if leaks:
        text += ' Left out of the floor shape: %s MHz.' % ', '.join('%.0f-%.0f' % (lo, hi) for lo, hi, _ in leaks[:6])
    return text


CAL_FLOOR_MAX_DB = -80.     # V20.7.3: the dongle's own floor is about -96 dB at 49.6 dB gain
CAL_CLIP_MAX_SHARE = 0.1    # V20.7.3: share of tiles clipping in a calibration scan
CAL_STRONG_MAX = 15         # more lines of 6 dB: an antenna (measured on the RTL-SDR)
# The Airspy Mini has many lines of its own at high gain, most on this grid; they do not count.
# TODO-HW: from one receiver and one place (08.12.2026).
CAL_GRID_MHZ = {'airspy_mini': 12.0}
CAL_GRID_NEAR_MHZ = 0.15
CAL_GRID_STRONG_MAX = 50


def check_calibration_scan(f, y, prof, clipped_share=None, receiver=None):
    """'' if the scan looks like a scan without antenna, else the reason."""
    if clipped_share is not None and clipped_share > CAL_CLIP_MAX_SHARE:
        return ('%.0f %% of the tiles clipped - the dongle input is overloaded (antenna connected, or a '
                'dongle fault: unplug it and plug it in again)' % (100. * clipped_share))
    # TODO-HW (V23): CAL_FLOOR_MAX_DB was measured on the RTL-SDR only
    if receiver is not None and prof.get('floor_ref_db', -200.) > CAL_FLOOR_MAX_DB:
        return ('the floor is %.1f dB, above the limit of %.0f dB - something strong reaches the '
                'input (is the antenna connected?)' % (prof['floor_ref_db'], CAL_FLOOR_MAX_DB))
    if prof.get('floor_ref_db', -200.) > CAL_FLOOR_MAX_DB:
        return ('the floor is %.1f dB, the dongle alone gives about -96 dB - something strong reaches '
                'the input (antenna connected, or a dongle fault: unplug it and plug it in again)'
                % prof['floor_ref_db'])
    f = np.asarray(f)
    fm = (f >= 88.0) & (f <= 108.0)
    if fm.sum() > 100:
        floor = np.interp(f[fm], prof['freq'], prof['floor_db'])
        if np.percentile(np.asarray(y)[fm] - floor, 95) > 6.0:
            return 'FM radio stations are received: the antenna seems to be connected'
    # 6 dB at a point of 25 kHz; a narrower point shows the same line higher over the floor (28.12.2026: the
    # Airspy at Window Size 480 was refused with a terminator, 55 lines against the limit of 50)
    over = max(6.0, scaled_db(6.0, float(np.median(np.diff(f))) if f.size > 1 else BIN_MHZ))
    strong = [e for e in prof.get('external') or [] if e[1] >= over]
    limit = CAL_STRONG_MAX
    grid = CAL_GRID_MHZ.get(getattr(receiver, 'key', None))
    if grid:
        strong = [e for e in strong if abs(e[0] - round(e[0] / grid) * grid) > CAL_GRID_NEAR_MHZ]
        limit = CAL_GRID_STRONG_MAX
    if len(strong) > limit:
        return '%d strong signals are received: the antenna seems to be connected' % len(strong)
    if f.size < 1000 or f[-1] - f[0] < 300:
        return 'the calibration scan is too short'
    return ''


def calibrate(f_mhz, y_db, start_mhz, step_mhz, meta, clipped_share=None, receiver=None):
    """Build and save the profile from a scan without antenna.
    Returns (saved, text for the status line). The previous profile of that
    gain is kept as <name>.prev.npz (V20.7.3).
    V23: ``receiver``: its DeviceProfile when it is not the RTL-SDR."""
    f = np.asarray(f_mhz, dtype=np.float64)
    y = np.asarray(y_db, dtype=np.float64)
    bin_mhz = float(np.median(np.diff(f)))
    period = int(round(step_mhz / bin_mhz))
    if receiver is not None:
        meta = dict(meta, device_key=receiver.key)
        if receiver.gain_mode:
            meta['gain_mode'] = receiver.gain_mode
        if receiver.own_line_grid_mhz:
            meta['own_lines_cal'] = find_own_lines(f, y, receiver.own_line_fixed_grid_mhz)
    prof = build_profile(f, y, start_mhz, period, meta=meta,
                         artifacts=receiver is None or receiver.has_rtl_artifacts)
    why = check_calibration_scan(f, y, prof, clipped_share, receiver=receiver)
    if why:
        return False, 'Calibration NOT saved (the previous one is kept): %s. Unscrew the antenna and calibrate again.' % why
    path = profile_path(meta['gain'], meta['sample_rate'], meta.get('window_size'))
    if os.path.exists(path):
        try:
            shutil.copyfile(path, path[:-4] + '.prev.npz')
        except (IOError, OSError):
            logger.exception('backup of %s', path)
    path = save_profile(prof, path)
    rtl = receiver is None or receiver.has_rtl_artifacts
    text = 'Calibration saved (gain %s): floor %.1f dB, %s' % (
        receiver_profile(meta.get('device_key', 'rtlsdr')).gain_text(meta['gain']),
        prof['floor_ref_db'],
        '%d own spurs' % len(prof['spurs']) if rtl
        else '%d own lines remembered' % len(meta.get('own_lines_cal') or []))
    hf = prof.get('hf_lines')
    if hf:
        strongest = sorted(hf, key=lambda e: -e[1])[:6]
        text += '; %d own lines below %.0f MHz (%s MHz)' % (
            len(hf), HF_BELOW_MHZ, ', '.join('%.3f' % e[0] for e in sorted(strongest)))
    ext = sorted(prof.get('external') or [], key=lambda e: -e[1]) if rtl else []
    if ext:
        text += '; received without antenna: %s MHz (own transmitters on? they are NOT removed from scans)' % (
            ', '.join('%.3f' % e[0] for e in ext[:5]))
    leaks = prof.get('leaks') or []
    if leaks:
        # V20.9
        template = ('; outside signals left out of the floor shape: %s MHz' if rtl
                    else '; wide bumps left out of the floor shape: %s MHz')
        text += template % ', '.join('%.0f-%.0f' % (lo, hi) for lo, hi, _ in leaks[:6])
        if len(leaks) > 6:
            text = '%s and %d more' % (text, len(leaks) - 6)
    logger.info('calibration profile written to %s', path)
    return True, text
