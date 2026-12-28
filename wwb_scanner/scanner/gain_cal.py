"""V20.5: calibration of the real gain steps of the dongle, by frequency.

Auto gain (V17-V20) reads a clipped tile again with less gain and scales it
back by the NOMINAL gain difference. On the user's RTL-SDR Blog V4 the real
step 49.6 -> 33.8 dB was about 8 dB at 150-300 MHz, 13.6 at 300-470, 15.4 at
470-700 and 18.2 at 700-1000 MHz (scans of 09.11.2026, several minutes
apart - only a hint), against 15.8 nominal. A tile re-measured with less
gain is then off against its neighbours by the difference (DAB 211 MHz was
11 dB off at 49.6 dB).

The calibration measures the steps with the antenna ON, on signals of the
air (FM, DAB, TV, mobile):

1. survey: one tile every SURVEY_STEP_MHZ over 30-1200 MHz (GAIN_CAL_RANGE_MHZ) at the current
   gain (a normal scan of many narrow ranges, about 15 s);
2. in each frequency group the ANCHORS_PER_GROUP tiles with the most strong
   bins are read at every gain of the tuner, one right after the other
   (about 2 s per tile);
3. for every pair of neighbouring gains the step is the median level change
   of the bins that are well above the noise and not clipped at both gains.
   A step no bin could measure stays nominal.

The table is kept per sample rate in the calibration folder. ``real_drop``
gives the real gain difference between two gains at a frequency (linear
between the groups, the nearest group outside them); without a table it is
the nominal difference, as before.
"""
from wwb_scanner import events
from wwb_scanner.receivers import as_receiver, receiver_of
import json
import logging
import os
from wwb_scanner.utils import atomic
import time

import numpy as np
from wwb_scanner.scanner.windows import get_window   # V22.6: without scipy
from wwb_scanner.scanner import psd as _psd   # V21.3.1: fast Welch

logger = logging.getLogger(__name__)

# V20.5.1: up to 1200 MHz. On the user's V4 the first tuner write after
# working near 1.76 GHz failed (i2c wr failed=-9, LIBUSB_ERROR_PIPE) - the
# survey ended there and the first sweep could not tune (09.11.2026 19:32).
GAIN_CAL_RANGE_MHZ = (30., 1200.)
SURVEY_STEP_MHZ = 4.
SURVEY_WIDTH_MHZ = 0.3
# V20.5.2: the survey runs at the TOP gain (the table's last one). A tile
# that does not clip there can be read at every gain, so the top steps get
# measured too; at 33.8 dB the "not clipped" tiles clipped at 43.9-49.6 and
# those steps stayed nominal on the user's V4 (8 of 8 groups).
SURVEY_GAIN_DB = 49.6
GROUPS_MHZ = ((30., 100.), (100., 170.), (170., 250.), (250., 400.), (400., 550.),
              (550., 700.), (700., 900.), (900., 1200.))     # above: the 900-1200 group
REOPEN_WAIT_S = 10.
MAX_REOPENS = 3          # per calibration (one more is the fresh start after the survey)
ANCHORS_PER_GROUP = 2
STRONG_DB = 20.          # survey: a bin this much over the floor counts for the choice
MIN_SNR_DB = 15.         # a bin must stand this much over the noise at both gains
MIN_BINS = 5             # bins needed for one step
CLIP_LIMIT = 1e-2        # a reading with more clipped samples is not used (1 %: level off < 0.2 dB)
COMPRESS_MARGIN_STEPS = 2   # V20.6.1: an anchor's readings from this many steps below the first
                             # gain where it clipped at all are not used either: a strong signal
                             # compresses before it clips (10.11: 534 MHz grew 1.4 dB per 2.6 dB
                             # step at 0.2 % clipping, the 400-550 MHz table came out 13.6 dB short)
# V20.5.3: LTE anchors (load-dependent power) gave a "5.1 dB" step for 0.8
# nominal. V20.6: the gain survey of 10.11 found real steps up to 3.9 dB off
# nominal (240-400 MHz 43.4 -> 43.9 dB: +3.6), so the limit is 4 dB
# nominal. Every tile is read with the gain going up and then down; a step
# counts only when both passes agree, and not further than STEP_MAX_DEV_DB
# from nominal.
STEP_MAX_DEV_DB = 4.
# V22.14 (MATH-04): a group with this share (or more) of the value between
# two groups must have the steps measured, else the step is unknown there
KNOWN_WEIGHT = 0.1
PASS_AGREE_DB = 1.
GROUP_MIN_SHARE = 0.3    # a group whose measured steps add up to under 30 % of nominal is dropped
READ_SAMPLES = 65536
DISCARD_SAMPLES = 16384
NPERSEG = 256
KEEP_HZ = (50e3, 0.9e6)  # bins used: away from DC, inside the flat part of the tile
VERSION = 1

_cache = {}


# ------------------------------------------------------------------ files

def table_path(sample_rate):
    from wwb_scanner.scanner import cleanup
    return os.path.join(cleanup.calibration_dir(), 'gain_steps_fs%.0fk.json' % (float(sample_rate) / 1e3))


def save_table(table, sample_rate):
    path = table_path(sample_rate)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with atomic.no_leftover(tmp), open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(table, fh, indent=1)
    atomic.commit(tmp, path)
    _cache.pop(path, None)
    return path


def load_table(sample_rate):
    """The table for this sample rate, or None. Cached by file time."""
    if not sample_rate:
        return None
    path = table_path(sample_rate)
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return None
    hit = _cache.get(path)
    if hit is not None and hit[0] == mtime:
        return hit[1]
    try:
        with open(path, encoding='utf-8') as fh:
            table = json.load(fh)
        if table.get('version') != VERSION or not table.get('groups'):
            raise ValueError('unknown format')
        _prepare(table)
    except Exception as exc:
        logger.warning('gain step table %s can not be used: %s', path, exc)
        table = None
    _cache[path] = (mtime, table)
    return table


def _prepare(table):
    """Cumulative real gain per group (nominal where a step is unknown;
    ``_known`` marks the measured ones)."""
    gains = np.asarray(table['gains'], dtype=np.float64)
    nominal = np.diff(gains)
    for grp in table['groups']:
        steps = np.array([np.nan if s is None else float(s) for s in grp['steps']], dtype=np.float64)
        grp['_known'] = np.isfinite(steps)
        steps = np.where(grp['_known'], steps, nominal)
        grp['_real'] = np.concatenate([[gains[0]], gains[0] + np.cumsum(steps)])
    table['_gains'] = gains
    table['_f'] = np.array([g['f_mhz'] for g in table['groups']], dtype=np.float64)
    order = np.argsort(table['_f'])
    table['groups'] = [table['groups'][i] for i in order]
    table['_f'] = table['_f'][order]


def _real_gain(table, g, f_mhz):
    gains = table['_gains']
    i = int(np.argmin(np.abs(gains - float(g))))
    if abs(gains[i] - float(g)) > 0.6:
        return None                     # a gain the table does not know
    fs = table['_f']
    vals = np.array([grp['_real'][i] for grp in table['groups']])
    return float(np.interp(f_mhz, fs, vals))


def real_drop(g_hi, g_lo, f_hz, sample_rate=None, table=None):
    """Real gain difference g_hi - g_lo (dB) at ``f_hz``. Nominal without
    a table, or for gains the table does not know."""
    nominal = float(g_hi) - float(g_lo)
    if table is None:
        table = load_table(sample_rate)
    if table is None:
        return nominal
    a = _real_gain(table, g_hi, f_hz / 1e6)
    b = _real_gain(table, g_lo, f_hz / 1e6)
    if a is None or b is None:
        return nominal
    return a - b


def _same_range(f_a, f_b):
    """Both frequencies (MHz) in one range of GROUPS_MHZ (the first and the
    last range reach to the ends of the tuner)."""
    def index(f):
        for i, (_, hi) in enumerate(GROUPS_MHZ):
            if f < hi:
                return i
        return len(GROUPS_MHZ) - 1
    return index(f_a) == index(f_b)


def step_known(g_hi, g_lo, f_hz, sample_rate=None, table=None):
    """V22.14 (MATH-04): were the gain steps between the two gains measured at
    ``f_hz``? real_drop() takes the nominal value for an unmeasured step, and
    that is too much where the tuner compresses. Needed: a group of the table
    in the same frequency range, and all those steps in every group that
    gives KNOWN_WEIGHT of the value or more. True without a table (nominal
    steps are used everywhere, as before)."""
    if table is None:
        table = load_table(sample_rate)
    if table is None or abs(float(g_hi) - float(g_lo)) < 0.05:
        return True
    gains = table['_gains']
    idx = []
    for g in (g_lo, g_hi):
        i = int(np.argmin(np.abs(gains - float(g))))
        if abs(gains[i] - float(g)) > 0.6:
            return False                # a gain the table does not know
        idx.append(i)
    a, b = sorted(idx)
    f = float(f_hz) / 1e6
    fs = table['_f']
    if not any(_same_range(f, x) for x in fs):
        return False                    # nothing measured near this frequency
    unit = np.eye(len(fs))
    for k, grp in enumerate(table['groups']):
        if np.interp(f, fs, unit[k]) >= KNOWN_WEIGHT and not grp['_known'][a:b].all():
            return False
    return True


def status_text(sample_rate):
    table = load_table(sample_rate)
    if table is None:
        return 'Gain steps not calibrated (auto gain uses the nominal steps).'
    worst = table.get('worst') or {}
    text = 'Gain steps calibrated %s: %d frequency group(s), %d of %d steps measured' % (
        table.get('date', '?'), len(table['groups']), table.get('measured', 0), table.get('total', 0))
    if worst:
        text += '; largest difference from nominal %+.1f dB (%.1f -> %.1f dB at %.0f MHz)' % (
            worst['err'], worst['g_hi'], worst['g_lo'], worst['f_mhz'])
    return text + '.'


# ------------------------------------------------------------------ measuring

def survey_ranges(lo=None, hi=None):
    """Narrow ranges, one tile each, every SURVEY_STEP_MHZ."""
    lo = GAIN_CAL_RANGE_MHZ[0] if lo is None else lo
    hi = GAIN_CAL_RANGE_MHZ[1] if hi is None else hi
    out = []
    f = lo
    while f + SURVEY_WIDTH_MHZ <= hi:
        out.append([round(f, 3), round(f + SURVEY_WIDTH_MHZ, 3)])
        f += SURVEY_STEP_MHZ
    return out


def to_db(p):
    return 10. * np.log10(np.maximum(np.asarray(p, dtype=np.float64), 1e-30))


def pick_anchors(collection):
    """Tile centres (Hz) per frequency group: the strongest tile (its signals
    stay above the noise down to the low gains) and the strongest one that
    did not clip in the survey (it can be read at the top gains too)."""
    tiles = [(k, s.powers, float(getattr(s, 'clip_ratio', 0.) or 0.))
             for k, s in collection.sample_sets.items()
             if getattr(s, 'powers', None) is not None and np.size(s.powers)]
    if not tiles:
        return []
    out = []
    for lo, hi in GROUPS_MHZ:
        cand = []
        mine = [p for k, p, _ in tiles if lo <= k / 1e6 < hi]
        if not mine:
            continue
        # the floor of this group: the real gain (and so the floor) differs
        # by frequency
        floor = float(np.percentile(np.concatenate([to_db(p) for p in mine]), 20))
        for k, p, cr in tiles:
            if lo <= k / 1e6 < hi:
                d = to_db(p)
                n = int(np.count_nonzero(d > floor + STRONG_DB))
                if n >= MIN_BINS:
                    cand.append((float(np.percentile(d, 90)), n, cr, k))
        if not cand:
            continue
        cand.sort(reverse=True)
        pick = [cand[0][3]]
        # V20.6.1: a tile that did not clip at all first (no compression at the top gains)
        calm = [c for c in cand if c[2] <= 0. and c[3] not in pick] or \
            [c for c in cand if c[2] < CLIP_LIMIT and c[3] not in pick]
        if calm:
            pick.append(calm[0][3])
        for c in cand:
            if len(pick) >= ANCHORS_PER_GROUP:
                break
            if c[3] not in pick:
                pick.append(c[3])
        out.extend(pick[:ANCHORS_PER_GROUP])
    return out


_HANN = {}


def _hann(n):
    w = _HANN.get(n)
    if w is None:
        w = _HANN[n] = get_window('hann', n)
    return w


def tile_psd(x, fs):
    f, p = _psd.welch(np.asarray(x), fs, _hann(NPERSEG), NPERSEG)
    keep = (np.abs(f) >= KEEP_HZ[0]) & (np.abs(f) <= KEEP_HZ[1])
    o = np.argsort(f[keep])
    return p[keep][o]


def sweep(rx, fc, gains, fs, run=None, budget_s=None, passes=2):
    """Read one tile at every gain: up, then (V20.5.3) down again.
    Returns one list of rows [(gain_set, psd, clip_ratio)] per pass, each in
    the order of ``gains``."""
    out = []
    t0 = time.monotonic()
    for n in range(passes):
        order = list(gains) if n % 2 == 0 else list(gains)[::-1]
        rows = _sweep_once(rx, fc, order, fs, run, budget_s, t0, tune=(n == 0))
        out.append(rows if n % 2 == 0 else rows[::-1])
    return out


def _sweep_once(rx, fc, gains, fs, run, budget_s, t0, tune=True):
    from wwb_scanner.scanner.sample_processing import clip_ratio, run_with_timeout, \
        TUNE_TIMEOUT, READ_TIMEOUT
    call = run or (lambda f, *a: run_with_timeout(f, READ_TIMEOUT, *a))
    if tune:
        run_with_timeout(rx.tune, TUNE_TIMEOUT, fc)
    rows = []
    for g in gains:
        run_with_timeout(setattr, TUNE_TIMEOUT, rx, 'gain', g)
        try:
            gs = float(rx.gain)
        except Exception:
            gs = float(g)
        call(rx.read, DISCARD_SAMPLES)
        x = call(rx.read, READ_SAMPLES)
        rows.append((gs, tile_psd(x, fs), float(clip_ratio(x))))
        if budget_s is not None and time.monotonic() - t0 > budget_s:
            raise RuntimeError('the dongle answers too slowly (%.0f s for one tile)' % (time.monotonic() - t0))
    return rows


def _passes(s):
    """An anchor's sweep: a list of passes (V20.5.3) or one list of rows."""
    return s if s and isinstance(s[0], list) else [s]


def noise_floors(sweeps, gains):
    """Per gain: the 10th percentile of all bins of all anchors (dB)."""
    out = []
    for i in range(len(gains)):
        vals = [to_db(rows[i][1]) for s in sweeps for rows in _passes(s) if len(rows) > i]
        out.append(float(np.percentile(np.concatenate(vals), 10)) if vals else np.nan)
    return np.array(out)


def pass_steps(passes, floors):
    """V20.5.3: steps of one tile from both passes; a step stays only where
    the passes agree within PASS_AGREE_DB (a signal whose power changed
    during the sweep - LTE, GSM traffic - gives different steps)."""
    st = [anchor_steps(rows, floors) for rows in passes]
    if len(st) == 1:
        return st[0]
    a, b = st[0], st[1]
    with np.errstate(invalid='ignore'):
        agree = np.isfinite(a) & np.isfinite(b) & (np.abs(a - b) <= PASS_AGREE_DB)
    return np.where(agree, (a + b) / 2., np.nan)


def overlap_step(level_a, level_b, floor_a, floor_b, clipped_a=0., clipped_b=0.):
    """K-4: the real gain step from one stretch read at two gains.

    ``level_a``, ``level_b``: the same bins (dB) at gain A and at gain B; ``floor_a``, ``floor_b``: the noise
    floor of each reading (dB); ``clipped_*``: share of clipped samples. Returns ``(step_db, bins)``: the median
    level change B - A of the bins that stand MIN_SNR_DB over the floor in BOTH readings (the rule of
    ``anchor_steps``) and how many bins that was. ``step_db`` is NaN when a reading is clipped or fewer than
    MIN_BINS bins qualify: the floor does not follow the gain 1:1 (quantisation noise), so it is never used for
    the step, and an unmeasured step is not replaced by a guess. Only real signals count (carriers, TV blocks).
    The caller compares the result with the nominal / table step; nothing here changes a level.
    """
    a = np.asarray(level_a, float)
    b = np.asarray(level_b, float)
    if a.shape != b.shape:
        raise ValueError('readings of different length: %s and %s' % (a.shape, b.shape))
    if clipped_a >= CLIP_LIMIT or clipped_b >= CLIP_LIMIT:
        return float('nan'), 0
    with np.errstate(invalid='ignore'):
        v = (a >= floor_a + MIN_SNR_DB) & (b >= floor_b + MIN_SNR_DB)
    n = int(np.count_nonzero(v))
    if n < MIN_BINS:
        return float('nan'), n
    return float(np.median(b[v] - a[v])), n


def anchor_steps(rows, floors):
    """Steps (dB) between neighbouring gains measured on one tile; NaN where
    too few bins were usable at both gains."""
    n = len(rows)
    steps = np.full(n - 1, np.nan)
    # rows go up in gain: readings from COMPRESS_MARGIN_STEPS below the
    # first clipped one on are in compression
    first = next((i for i, r in enumerate(rows) if r[2] > 0.), n)
    usable = first - COMPRESS_MARGIN_STEPS if first < n else n
    for i in range(n - 1):
        (_, pa, ca), (_, pb, cb) = rows[i], rows[i + 1]
        if ca >= CLIP_LIMIT or cb >= CLIP_LIMIT or i + 1 >= usable:
            continue
        da, db_ = to_db(pa), to_db(pb)
        v = (da >= floors[i] + MIN_SNR_DB) & (db_ >= floors[i + 1] + MIN_SNR_DB)
        if np.count_nonzero(v) < MIN_BINS:
            continue
        steps[i] = float(np.median(db_[v] - da[v]))
    return steps


def build_table(anchors, sweeps, gains, meta=None):
    """Table from the sweeps of the anchors (Hz -> rows)."""
    gains = [float(g) for g in gains]
    nominal = np.diff(gains)
    floors = noise_floors(sweeps, gains)
    per_anchor = [pass_steps(_passes(s), floors) for s in sweeps]
    groups = []
    measured = 0
    worst = None
    for lo, hi in GROUPS_MHZ:
        idx = [i for i, k in enumerate(anchors) if lo <= k / 1e6 < hi]
        if not idx:
            continue
        st = np.array([per_anchor[i] for i in idx])
        import warnings
        with np.errstate(all='ignore'), warnings.catch_warnings():
            warnings.simplefilter('ignore', RuntimeWarning)     # all-NaN columns (unmeasured steps)
            med = np.nanmedian(st, axis=0) if st.size else np.full(len(nominal), np.nan)
        ok = np.isfinite(med) & (np.abs(med - nominal) <= STEP_MAX_DEV_DB)
        steps = [float(round(m, 2)) if o else None for m, o in zip(med, ok)]
        if not any(s is not None for s in steps):
            continue
        got = float(np.sum(med[ok]))
        if got < GROUP_MIN_SHARE * float(np.sum(nominal[ok])):
            # the level hardly follows the gain: gain setting without effect
            # (AGC?) - such a table would spoil every re-measured tile
            logger.warning('gain steps near %.0f MHz: %.1f dB for %.1f dB nominal - group not used',
                           np.mean([anchors[i] for i in idx]) / 1e6, got, float(np.sum(nominal[ok])))
            continue
        measured += sum(s is not None for s in steps)
        f_mhz = float(np.mean([anchors[i] for i in idx]) / 1e6)
        groups.append({'f_mhz': round(f_mhz, 3), 'anchors_mhz': [round(anchors[i] / 1e6, 3) for i in idx],
                       'steps': steps})
    table = {'version': VERSION, 'date': time.strftime('%Y-%m-%d %H:%M:%S'), 'gains': gains,
             'groups': groups, 'measured': measured, 'total': len(nominal) * len(groups)}
    if meta:
        table.update(meta)
    if groups:
        _prepare(table)
        # the largest difference from nominal between two gains with every
        # step between them measured (V22.14, MATH-04: before, steps replaced
        # by their nominal value counted as measured without a difference).
        # Of equal ones the pair with the highest upper gain is named.
        for grp in table['groups']:
            for j in range(len(gains) - 1, 0, -1):
                for i in range(j - 1, -1, -1):
                    if not grp['_known'][i]:
                        break
                    err = (grp['_real'][j] - grp['_real'][i]) - (gains[j] - gains[i])
                    if worst is None or abs(err) > abs(worst['err']) + 0.05:
                        worst = {'err': round(float(err), 1), 'g_hi': gains[j], 'g_lo': gains[i],
                                 'f_mhz': grp['f_mhz']}
        table['worst'] = worst
        for grp in table['groups']:
            grp.pop('_real', None)
            grp.pop('_known', None)
        for k in ('_gains', '_f'):
            table.pop(k, None)
    return table


def _reopen(scanner):
    """Close the dongle and open it again (a fresh tuner). The new handle or None."""
    wrapper = getattr(scanner, 'sdr_wrapper', None)
    if wrapper is None:
        return None
    from wwb_scanner.scanner.sample_processing import stuck_usb_calls
    if stuck_usb_calls():
        return None                     # a USB call still hangs: never open again
    try:
        wrapper.close_sdr()
    except Exception:
        logger.exception('closing the dongle failed')
    deadline = time.monotonic() + REOPEN_WAIT_S
    while time.monotonic() < deadline:
        time.sleep(0.5)
        try:
            rx = as_receiver(wrapper.open_sdr())
        except Exception:
            rx = None
        if rx is not None:
            return rx
    return None


def calibrate(scanner, running=None):
    """Run after the survey scan, with the dongle still open. Returns
    (ok, text). Saves the table when at least one group was measured.
    V20.5.1: the dongle is opened again before the sweeps (fresh tuner); a
    tile that fails with a USB error is tried once more after opening the
    dongle again, then skipped - the error never ends as "Scan failed"."""
    from wwb_scanner.scanner.sample_processing import run_with_timeout, TUNE_TIMEOUT, SdrTimeout
    coll = scanner.sample_collection
    if scanner.sdr is None:
        return False, 'Gain step calibration: no dongle'
    if getattr(coll, 'aborted', False):
        return False, 'Gain step calibration not saved: the survey did not finish'
    anchors = sorted(pick_anchors(coll))
    try:
        sets = list(coll.sample_sets.values())
        clipped = sum(1 for x in sets if getattr(x, 'clip_ratio', 0.) >= 1e-3) / float(len(sets)) if sets else 0.
    except Exception:
        clipped = 0.
    if clipped >= 0.8:      # V20.7.3
        return False, ('Gain step calibration not saved: %.0f %% of the tiles clip - the dongle input is '
                       'overloaded everywhere. Unplug the dongle and plug it in again (no hub), check what is '
                       'connected to the antenna input' % (100. * clipped))
    if not anchors:
        return False, ('Gain step calibration not saved: no strong signals found. Connect the antenna '
                       '(it needs FM, DAB, TV or mobile signals on the air)')
    try:
        gains = sorted(float(g) for g in (scanner.gains or []))
    except Exception:
        gains = []
    fs = float(scanner.sample_rate)
    try:
        g0 = float(scanner.gain)
    except Exception:
        g0 = None
    rx = _reopen(scanner) or receiver_of(scanner)
    if rx is None or not getattr(rx, 'is_open', True):
        return False, 'Gain step calibration not saved: the dongle could not be opened again after the survey'
    if len(gains) < 2:
        gains = sorted(float(g) for g in rx.gains())
    events.console('measuring the gain steps on %d tile(s): %s MHz' % (
        len(anchors), ', '.join('%.1f' % (k / 1e6) for k in anchors)))
    sweeps, used, skipped = [], [], []
    stopped = False
    reopens = 0
    for k in anchors:
        if running is not None and not running.is_set():
            stopped = True
            break
        rows = None
        for attempt in range(2):
            if not getattr(rx, 'is_open', True):
                # closed by the last error: never call the old handle again
                if reopens >= MAX_REOPENS:
                    stopped = True
                    break
                reopens += 1
                rx = _reopen(scanner)
                if rx is None:
                    stopped = True
                    break
            try:
                rows = sweep(rx, k, gains, fs, budget_s=60.)
                break
            except SdrTimeout as exc:
                logger.error('gain steps at %.3f MHz: %s', k / 1e6, exc)
                stopped = True
                break
            except Exception as exc:
                logger.error('gain steps at %.3f MHz failed (attempt %d): %s', k / 1e6, attempt + 1, exc)
        if rows is not None:
            sweeps.append(rows)
            used.append(k)
        else:
            skipped.append(k)
        if stopped:
            break
    try:
        if rx is not None and getattr(rx, 'is_open', True) and g0 is not None:
            run_with_timeout(setattr, TUNE_TIMEOUT, rx, 'gain', g0)
    except Exception:
        logger.exception('could not set the gain back to %s dB', g0)
    note = ''
    if skipped or stopped:
        note = ' (%d of %d tile(s) not measured: dongle error%s)' % (
            len(anchors) - len(used), len(anchors), ', stopped' if stopped else '')
    if not used:
        return False, 'Gain step calibration not saved: no tile could be measured' + note
    meta = {'sample_rate': fs}
    try:
        meta['serial'] = scanner.device_config.serial_number
    except Exception:
        pass
    table = build_table(used, sweeps, gains, meta)
    if not table['groups']:
        return False, ('Gain step calibration not saved: the signals were too weak to measure '
                       'the steps (move the antenna to a window / outside)' + note)
    path = save_table(table, fs)
    logger.info('gain step table written to %s', path)
    return True, status_text(fs) + note
