"""V23.6: the narrow re-read of candidates (owner, 22.12.2026), "Narrow check" in the window.

A scan looks at every frequency for some tens of milliseconds in bins of 25 kHz. After it the dongle reads a few
chosen frequencies again, ``READ_S`` long, in bins of about ``FINE_BIN_HZ``:

- an unmodulated carrier stands out about 19 dB more than in a 25 kHz bin, so one that the scan hardly shows is
  found (nothing is gained on a wide or modulated signal);
- the frequency of a line is known to a few hundred Hz, so the dongle's own spur (on its own grid) is told apart
  from a transmitter a few kHz off, also when the transmitter is beside a stronger spur (expert review DSP-1).

The scan is not changed and nothing is saved. The answer of a line is "likely": a transmitter that is exactly on
the frequency of an own spur reads like the spur.

# TODO-HW: FOUND_DB, OWN_TOL_HZ, WIDE_HZ and READ_S were chosen on the simulator. Measured on one RTL-SDR Blog V4
# (21.12.2026): own spurs at -97...-98 Hz from k x 14.4 MHz, a foreign signal at -1994 Hz of 489.6 MHz.
"""
import logging
import time
import contextlib
from collections import namedtuple

import numpy as np

logger = logging.getLogger(__name__)

FINE_BIN_HZ = 300.          # the FFT of the check has bins of this width or finer
READ_S = 0.1                # time read at every tile
OFFSET_HZ = 400e3           # the tuner this far below the first frequency of a tile (away from DC)
GROUP_HZ = 500e3            # frequencies this close behind the first one are read in the same tile
SEARCH_HZ = 15e3            # a line is looked for this far around the point of the scan
FLOOR_HZ = 200e3            # the floor is read this far around
FLOOR_PERCENTILE = 20.      # ... as this percentile, so a wide signal next door does not lift it
FOUND_DB = 4.               # a line: this much over the floor in a fine bin (noise alone stays under 2 dB)
WIDE_DB = 3.                # no line, but the median of the search span this much over the floor: wide
WIDE_HZ = 3e3               # wider than this at -6 dB: not an unmodulated carrier
BESIDE_HZ = 1e3             # two lines are at least this far apart (the Hann window is +-2 bins wide)
BESIDE_DB = 25.             # ... and the weaker one within this of the stronger (window side lobes)
OWN_TOL_HZ = 400.           # an own spur: this close to its frequency on the dongle's grid
ON_GRID_HZ = 12.5e3         # a point of the scan belongs to a grid frequency within this
MAX_CANDIDATES = 20
MAX_WATCH = 40              # View > Watch: frequencies watched at once
WATCH_RETRIES = 3       # openings in a row without a full round before Watch gives up (audit C-3)
WATCH_RETRY_S = 2.      # pause before the receiver is opened again
# occupied must not read as free: a signal wider than the span of the floor lifts the floor with it
RAISED_DB = 6.              # the floor around the frequency this far over the quiet floor: inside a broad signal
TILE_PERCENTILE = 10.       # the quiet floor of the record ...
TILE_HALF = 0.4             # ... over this part of the sample rate on each side of the tuner
DC_HZ = 60e3                # ... but not around DC
SCAN_WIDE_MHZ = 5.0         # in a scan the quiet floor is read this far around

# candidates of a scan
WEAK_MIN_DB, WEAK_MAX_DB = 1.5, 15.     # over the local floor of the scan
FLOOR_REACH_MHZ = 1.0
SAME_MHZ = 0.03

Result = namedtuple('Result', 'status rows text')       # status: 'ok', 'stopped', 'none', 'error'


def nfft_for(fs):
    return 1 << int(np.ceil(np.log2(fs / FINE_BIN_HZ)))


def spectrum_of(iq, fs, centre_hz):
    """(frequencies Hz, power) of a record: Hann, half overlap, averaged."""
    iq = np.asarray(iq)
    n = nfft_for(fs)
    seg = (len(iq) - n // 2) // (n // 2)
    if seg < 1:
        raise ValueError('record too short')
    win = np.hanning(n + 1)[:-1]
    p = np.zeros(n)
    for i in range(seg):
        x = iq[i * (n // 2): i * (n // 2) + n]
        p += np.abs(np.fft.fft(x * win)) ** 2
    f = centre_hz + np.fft.fftshift(np.fft.fftfreq(n, 1. / fs))
    return f, np.fft.fftshift(p) / seg


def _peak_hz(f, db, k):
    """The frequency of the peak at bin ``k``, finer than a bin (parabola on dB)."""
    if 0 < k < db.size - 1:
        a, b, c = db[k - 1], db[k], db[k + 1]
        den = a - 2 * b + c
        if den != 0:
            return float(f[k] + 0.5 * (a - c) / den * (f[1] - f[0]))
    return float(f[k])


def _width_hz(f, db, k):
    lo = k
    while lo > 0 and db[lo - 1] >= db[k] - 6.:
        lo -= 1
    hi = k
    while hi < db.size - 1 and db[hi + 1] >= db[k] - 6.:
        hi += 1
    return float(f[hi] - f[lo] + (f[1] - f[0]))


def _scan_over_db(narrow_over_db, fs, scan_window):
    """The height a line of ``narrow_over_db`` (fine bins) has over the floor in a point of the scan."""
    p = 10. ** (narrow_over_db / 10.) - 1.
    return 10. * np.log10(1. + p * scan_window / float(nfft_for(fs)))


def _floor_of(db, p, mask, percentile):
    """The noise floor of the bins of ``mask``: the percentile of averaged noise lies under its mean, so the floor
    is the mean of the bins near the percentile."""
    at = float(np.percentile(db[mask], percentile))
    return float(10. * np.log10(p[mask][db[mask] <= at + 3.].mean() + 1e-30))


def analyse(iq, fs, centre_hz, f_hz, own_grid=(), scan_window=96, own_max_db=20., ppm=0., raised=False,
            ref_floor=None):
    """What is at ``f_hz`` in the record: dict(verdict, offset_hz, over_db, width_hz, own_too).

    verdict: 'nothing', 'carrier' (a narrow line that is not the own spur), 'own' (only the own spur), 'wide'.
    A frequency inside a broad signal is never 'nothing': the floor around it is compared with the quiet floor of the
    record and with ``ref_floor`` (the floor here read earlier); ``raised``: the scan shows it inside one (a signal
    wider than the whole record is known only so). ``floor_db`` of the answer is the floor around the frequency.
    ``own_grid``: frequencies (MHz) where the dongle makes its own lines; ``own_max_db``: no own line is higher
    than this over the floor of a scan (``scan_window`` points per tile width)."""
    f, p = spectrum_of(iq, fs, centre_hz)
    db = 10. * np.log10(p + 1e-30)
    around = np.abs(f - f_hz) <= FLOOR_HZ
    near = np.abs(f - f_hz) <= SEARCH_HZ
    if not near.any() or not around.any():
        raise ValueError('the frequency is outside the record')
    floor = _floor_of(db, p, around, FLOOR_PERCENTILE)
    tile = (np.abs(f - centre_hz) <= TILE_HALF * fs) & (np.abs(f - centre_hz) >= DC_HZ)
    ref = _floor_of(db, p, tile, TILE_PERCENTILE)
    if ref_floor is not None:
        ref = min(ref, float(ref_floor))
    lifted = floor - ref >= RAISED_DB
    out = dict(verdict='nothing', offset_hz=None, over_db=None, width_hz=None, own_too=False,
               floor_db=round(floor, 2))
    idx = np.flatnonzero(near)
    peaks = [k for k in idx if 0 < k < db.size - 1 and db[k] >= db[k - 1] and db[k] > db[k + 1]
             and db[k] >= floor + FOUND_DB]
    peaks.sort(key=lambda k: -db[k])
    lines = []
    for k in peaks:
        if db[k] < db[peaks[0]] - BESIDE_DB or any(abs(f[k] - f[j]) < BESIDE_HZ for j in lines):
            continue
        lines.append(k)
    grid = [g * 1e6 for g in own_grid if abs(g * 1e6 - f_hz) <= ON_GRID_HZ]
    if not lines:
        over = float(np.median(db[near]))
        if lifted:
            out.update(verdict='wide', over_db=round(over - ref, 1))
        elif over >= floor + WIDE_DB:
            out.update(verdict='wide', over_db=round(over - floor, 1))
        elif raised:
            out['verdict'] = 'wide'
        return out
    tol = OWN_TOL_HZ + abs(ppm) * f_hz * 1e-6

    def is_own(k):
        if not grid or abs(_peak_hz(f, db, k) - grid[0]) > tol:
            return False
        return _scan_over_db(db[k] - floor, fs, scan_window) <= own_max_db
    foreign = [k for k in lines if not is_own(k)]
    k = foreign[0] if foreign else lines[0]
    width = _width_hz(f, db, k)
    nominal = grid[0] if grid else f_hz
    out.update(offset_hz=round(_peak_hz(f, db, k) - nominal), over_db=round(float(db[k]) - floor, 1),
               width_hz=round(width))
    if not foreign:
        out['verdict'] = 'wide' if lifted or raised else 'own'
    elif width > WIDE_HZ:
        out['verdict'] = 'wide'
    else:
        out.update(verdict='carrier', own_too=len(foreign) < len(lines))
    return out


def not_measured():
    """The row of a frequency the receiver did not measure (the tuner did not lock, it sent no signal). It is
    never 'nothing': a silence nobody listened to."""
    return dict(verdict='unmeasured', offset_hz=None, over_db=None, width_hz=None, own_too=False, floor_db=None)


def plan(freqs_mhz, fs=2.4e6):
    """[(centre Hz, [MHz, ...])]: frequencies of one tile together, the tuner ``OFFSET_HZ`` below the first."""
    group = min(GROUP_HZ, 0.39 * fs - OFFSET_HZ)
    out = []
    for f in sorted(freqs_mhz):
        if out and f * 1e6 - (out[-1][0] + OFFSET_HZ) <= group:
            out[-1][1].append(f)
        else:
            out.append((f * 1e6 - OFFSET_HZ, [f]))
    return out


def candidates(spectrum, marks=(), limit=MAX_CANDIDATES):
    """[dict(f=MHz, why=...)] worth a second look, at most ``limit``: the frequencies of ``marks`` ('marker'),
    spurs the clean scan hid ('hidden'), lines it kept on the spur grid ('kept'), then weak narrow peaks of the
    scan ('weak'), the highest first."""
    sd = getattr(spectrum, 'sample_data', None)
    if sd is None or sd.size == 0:
        return []
    out = []
    f = np.asarray(sd['frequency'], dtype=np.float64)
    y = np.asarray(sd['dbFS'], dtype=np.float64)

    def add(mhz, why):
        if len(out) < limit and all(abs(c['f'] - mhz) > SAME_MHZ for c in out):
            out.append(dict(f=round(float(mhz), 4), why=why))
            if inside_broad(f, y, mhz):
                out[-1]['raised'] = True
    for mhz in marks:
        add(mhz, 'marker')
    info = getattr(spectrum, 'cleanup_info', None) or {}
    hidden = list(info.get('spurs_removed') or []) + list(info.get('own_lines_hidden') or [])
    raw = getattr(spectrum, 'raw_dbFS', None)
    if raw is not None and len(raw) == f.size:
        # the ones that stood highest before they were hidden first
        rise = np.asarray(raw, dtype=np.float64) - y
        hidden.sort(key=lambda m: -rise[int(np.argmin(np.abs(f - m)))])
    for mhz in hidden:
        add(mhz, 'hidden')
    for row in info.get('spurs_kept') or []:
        add(row[0], 'kept')
    for mhz in _weak_peaks(f, y):
        add(mhz, 'weak')
    return out


def inside_broad(f, y, mhz):
    """Is ``mhz`` inside a broad raised part of the scan (a TV multiplex, a wide system): the floor right around
    it ``RAISED_DB`` over the quiet floor ``SCAN_WIDE_MHZ`` around."""
    ok = np.isfinite(y)
    near = y[ok & (np.abs(f - mhz) <= FLOOR_HZ / 1e6)]
    wide = y[ok & (np.abs(f - mhz) <= SCAN_WIDE_MHZ)]
    if not near.size or not wide.size:
        return False
    return bool(np.percentile(near, FLOOR_PERCENTILE) - np.percentile(wide, TILE_PERCENTILE) >= RAISED_DB)


def _weak_peaks(f, y):
    """Narrow peaks ``WEAK_MIN_DB``...``WEAK_MAX_DB`` over the floor around them, the highest first."""
    if f.size < 5:
        return []
    step = float(np.median(np.diff(f)))
    reach = max(2, int(round(FLOOR_REACH_MHZ / step)))
    ok = np.isfinite(y)
    # P-3: the local maxima first, then the floor around all of them at once (a loop with a median for every
    # point took 0.3-0.6 s of the window's thread on a full scan)
    with np.errstate(invalid='ignore'):
        tops = np.flatnonzero(ok[2:-2] & (y[2:-2] >= y[1:-3]) & (y[2:-2] > y[3:-1])) + 2
    if not tops.size:
        return []
    edge = np.full(reach, np.nan)
    padded = np.concatenate([edge, np.where(ok, y, np.nan), edge])
    windows = np.lib.stride_tricks.sliding_window_view(padded, 2 * reach + 1)
    floor = np.empty(tops.size)
    for lo in range(0, tops.size, 2048):                 # in parts: the memory stays small
        part = np.sort(windows[tops[lo:lo + 2048]], axis=1)         # not measured (NaN) goes to the end
        count = np.sum(~np.isnan(part), axis=1)
        rows = np.arange(len(part))
        floor[lo:lo + 2048] = 0.5 * (part[rows, (count - 1) // 2] + part[rows, count // 2])
    over = y[tops] - floor
    left, right = y[tops - 2], y[tops + 2]
    with np.errstate(invalid='ignore'):
        higher = np.where(right > left, right, left)     # as max(left, right): a NaN on the left stays
        keep = (over >= WEAK_MIN_DB) & (over <= WEAK_MAX_DB) & ~(higher > y[tops] - over / 2.)
    found = sorted(zip(over[keep].tolist(), np.asarray(f)[tops[keep]].tolist()), reverse=True)
    return [mhz for _, mhz in found]


def _own_grid(receiver, f_mhz):
    from wwb_scanner.scanner import cleanup
    profile = getattr(receiver, 'profile', None)
    if profile is None or profile.has_rtl_artifacts:
        return cleanup.spur_freqs(f_mhz - 0.1, f_mhz + 0.1)
    step = profile.own_line_fixed_grid_mhz or profile.own_line_grid_mhz
    if not step:
        return []
    return [round(k * step, 4) for k in range(int(np.ceil((f_mhz - 0.1) / step)),
                                              int((f_mhz + 0.1) // step) + 1)]


def watch_list(own=(), marks=(), spectrum=None, limit=MAX_WATCH):
    """The frequencies View > Watch listens to: ``own`` [(MHz, name)] (Bands > My frequencies), then the markers
    ``marks`` (MHz), ``limit`` at most. ``raised`` as in ``candidates`` when a scan is given."""
    f = y = None
    sd = getattr(spectrum, 'sample_data', None)
    if sd is not None and sd.size:
        f = np.asarray(sd['frequency'], dtype=np.float64)
        y = np.asarray(sd['dbFS'], dtype=np.float64)
    out = []
    for mhz, name, why in [(m, n, 'own') for m, n in own] + [(m, '', 'marker') for m in marks]:
        if len(out) >= limit or any(abs(c['f'] - mhz) < 0.001 for c in out):
            continue
        out.append(dict(f=round(float(mhz), 4), name=name, why=why))
        if f is not None and inside_broad(f, y, mhz):
            out[-1]['raised'] = True
    return out


class _NoDongle(Exception):
    pass


@contextlib.contextmanager
def _listener(base, scanner_class):
    """The receiver of the settings ``base`` (not changed), open; yields a function that tunes and reads once:
    ``(centre Hz, [MHz], {MHz: candidate}, ref floors) -> rows``; and the receiver. The dongle is closed at the end."""
    if scanner_class is None:
        from wwb_scanner.scanner.main import Scanner as scanner_class
    from wwb_scanner.scanner.config import effective_window
    from wwb_scanner.scanner.sample_processing import (run_with_timeout, dead_buffer, READ_TIMEOUT,
                                                       TUNE_TIMEOUT)
    from wwb_scanner.scanner import cleanup
    conf = base.copy()
    conf.sampling.auto_gain = False
    scanner = scanner_class(config=conf, history=None)
    wrapper = scanner.sdr_wrapper
    try:
        wrapper.open_sdr()
        rx = wrapper.receiver
        if rx is None:
            raise _NoDongle()
        fs = float(rx.sample_rate)
        n = int(fs * READ_S) // 1024 * 1024
        settle = int(getattr(rx.profile, 'settle_samples', 16384)) if rx.name != 'airspy' else 0
        window = effective_window(scanner.window_size, fs)
        ppm = float(scanner.freq_correction or getattr(wrapper.sdr, 'correction_ppm', 0.) or 0.)

        def read(centre, freqs, by_f, floors):
            for attempt in range(2):
                run_with_timeout(rx.tune, TUNE_TIMEOUT, centre)
                locked = rx.tuner_locked() is not False
                if locked:
                    break
            if locked:
                if settle:
                    run_with_timeout(rx.read, READ_TIMEOUT, settle)
                iq = run_with_timeout(rx.read, READ_TIMEOUT, n)
                locked = not dead_buffer(iq)
            if not locked:
                logger.warning('nothing measured at %.3f MHz: the tuner did not lock or sent no signal', centre / 1e6)
                return [dict(by_f[mhz], **not_measured()) for mhz in freqs]
            rows = []
            for mhz in freqs:
                found = analyse(iq, fs, centre, mhz * 1e6, own_grid=_own_grid(rx, mhz), scan_window=window,
                                own_max_db=cleanup.SPUR_HIDE_MAX_DB, ppm=ppm,
                                raised=bool(by_f[mhz].get('raised')), ref_floor=floors.get(mhz))
                rows.append(dict(by_f[mhz], **found))
            return rows
        yield read, rx, fs
    finally:
        wrapper.close_sdr()


def _in_range(rx, by_f):
    """The frequencies the receiver can tune to."""
    lo, hi = rx.profile.freq_min_hz / 1e6, rx.profile.freq_max_hz / 1e6
    return [mhz for mhz in by_f if lo <= mhz <= hi]


def run(base, cands, scanner_class=None, should_stop=lambda: False, progress=None):
    """Read the candidates again with the receiver and the gain of the settings ``base`` (not changed) and return
    Result: rows are the candidates with what ``analyse`` found. Never raises; the dongle is closed."""
    if not cands:
        return Result('none', [], 'Narrow check: no frequency to look at. Make a scan or put a marker first.')
    rows = []
    try:
        with _listener(base, scanner_class) as (read, rx, fs):
            by_f = dict((c['f'], c) for c in cands)
            groups = plan(_in_range(rx, by_f), fs)
            for i, (centre, freqs) in enumerate(groups):
                if should_stop():
                    return Result('stopped', rows, 'Narrow check stopped.')
                rows += read(centre, freqs, by_f, {})
                if progress is not None:
                    progress(i + 1, len(groups))
    except _NoDongle:
        return Result('error', [], 'Narrow check failed: dongle not found or busy.')
    except Exception as exc:
        logger.exception('narrow check')
        return Result('error', rows, 'Narrow check failed: %s' % exc)
    rows.sort(key=lambda r: r['f'])
    lost = sum(r['verdict'] == 'unmeasured' for r in rows)
    if lost:
        return Result('ok', rows, 'Narrow check: %d frequencies read, %d not measured: check again.'
                      % (len(rows) - lost, lost))
    return Result('ok', rows, 'Narrow check: %d frequencies read.' % len(rows))


BUSY = ('carrier', 'wide')      # an own spur of the dongle is not somebody on the frequency


def _count(row, found, when):
    """The history of one watched frequency after one more reading. A round in which nothing was measured is
    not counted."""
    if found['verdict'] == 'unmeasured':
        kept = dict(passes=row.get('passes', 0), seen=row.get('seen', 0), busy=False,
                    max_over_db=row.get('max_over_db'), last_seen=row.get('last_seen'))
        return dict(row, **dict(found, **kept))
    busy = found['verdict'] in BUSY
    over = found['over_db']
    best = row.get('max_over_db')
    row = dict(row, **found)
    row['passes'] = row.get('passes', 0) + 1
    row['seen'] = row.get('seen', 0) + int(busy)
    row['busy'] = busy
    row['max_over_db'] = best if not busy or over is None else over if best is None else max(best, over)
    row['last_seen'] = when if busy else row.get('last_seen')
    return row


def watch(base, cands, scanner_class=None, should_stop=lambda: False, on_pass=None, clock=time.time):
    """Listen to the frequencies of ``watch_list`` in turn until ``should_stop``. After every round ``on_pass(rows,
    passes, seconds of the round)``; a row: the candidate, the last reading (as ``analyse``), busy, seen (rounds with
    a signal), passes, max_over_db, last_seen (time or None). Never raises; the dongle is closed. A signal shorter
    than a round can be missed."""
    if not cands:
        return Result('none', [], 'Watch: no frequency to listen to. Write them in Bands > My frequencies or put a '
                                  'marker.')
    from wwb_scanner.scanner import main
    state, floors, passes, lost = {}, {}, 0, 0
    main.keep_awake(True)               # per thread on Windows: called in the thread that listens
    try:
        while True:
            try:
                with _listener(base, scanner_class) as (read, rx, fs):
                    by_f = dict((c['f'], c) for c in cands)
                    freqs = _in_range(rx, by_f)
                    if not freqs:
                        return Result('none', [], 'Watch: the receiver can not tune to any of the frequencies.')
                    groups = plan(freqs, fs)
                    while not should_stop():
                        started = clock()
                        for centre, part in groups:
                            if should_stop():
                                break
                            for found in read(centre, part, by_f, floors):
                                mhz = found['f']
                                if found['floor_db'] is not None:
                                    floors[mhz] = min(found['floor_db'], floors.get(mhz, found['floor_db']))
                                state[mhz] = _count(state.get(mhz, {}), found, clock())
                        else:
                            passes, lost = passes + 1, 0
                            if on_pass is not None:
                                on_pass([state[k] for k in sorted(state)], passes, clock() - started)
                break
            except Exception as exc:
                lost += 1
                first = exc if lost == 1 else first     # the cause; a later opening may fail for another reason
                if should_stop() or lost > WATCH_RETRIES:
                    if isinstance(first, _NoDongle):
                        return Result('error', _deaf(state), 'Watch failed: dongle not found or busy.')
                    logger.error('watch', exc_info=first)
                    return Result('error', _deaf(state), 'Watch failed: %s' % first)
                logger.warning('watch: %s - the receiver is opened again (%d of %d)',
                               str(exc) or 'dongle not found or busy', lost, WATCH_RETRIES)
                time.sleep(WATCH_RETRY_S)
    finally:
        main.keep_awake(False)
    return Result('stopped', [state[k] for k in sorted(state)], 'Watch stopped after %d rounds.' % passes)


def _deaf(state):
    """The rows of a watch that was lost: nothing listens any more, so no row says "Quiet"."""
    return [_count(state[k], not_measured(), None) for k in sorted(state)]
