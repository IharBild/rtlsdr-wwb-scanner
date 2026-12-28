"""Answers from a scan without WWB: own frequencies and the ranges below a
threshold. No Qt (the window and the tests use the same code).

What was not measured is never called free: points without data, the gaps
between scanned ranges, bands where the dongle lost sensitivity or clipped.
And "below the threshold" says only what was on the air during the scan.
A TV multiplex is never free, whatever the threshold (its fades look quiet);
a scan without any quiet part takes its reference from the floor calibration.
Levels are those of the scan (dBFS/Hz, relative), so the threshold is too."""
import math
import re

import numpy as np

NO_DATA_DB = -139.95        # files write -140 for "not measured"
FLOOR_PERCENTILE = 10.      # the quiet part of the scan
MARGIN_DB = 10.             # suggested threshold above it
# M-3: the quiet part this far above the noise of the calibration is a signal that fills the scan, not noise.
# TODO-HW: an Airspy with an antenna reads 16-18 dB of ambient noise above its terminated floor (one place)
NO_QUIET_DB = 20.
# L-1: a TV channel is a multiplex when nearly all of it, and half of it clearly, is above the quiet level of the
# TV band. TODO-HW: recorded scans of one place (the multiplex of 486-494 MHz: P10 +8 dB, median +11 dB)
TV_MOST_DB = 3.             # 90 % of the channel is this much above it
TV_HALF_DB = 5.             # and half of it this much
TV_RASTERS = ((470., 694., 8.), (470., 608., 6.))      # (first, last MHz, channel width): Europe, America
OWN_HALF_WIDTH_MHZ = 0.1    # an own channel: +-100 kHz around its frequency
MAX_OWN = 200
LISTED_SPANS = 8
MAX_LINE = 1024             # a longer line of own frequencies is not read (audit S-3)
LIST_STEP_MHZ = 0.025       # the tuning step of the frequencies written for WWB
DEAF_DB = 10.               # this much lost sensitivity: not counted (the scan warns from here)

_LINE = re.compile(r'^\s*(\d+(?:[.,]\d+)?)(?:\s*[;:\t]\s*|\s+|$)(.*?)\s*$')
# "518 200", "1 518.200": a number split by a space - the first part is not the frequency (F-7)
_SPLIT = re.compile(r'^\s*\d+\s+\d{3}(?!\d)')


def parse_frequencies(text):
    """([(MHz, name)], [lines that are not understood]). One per line:
    ``518.200 Vocal 1``; a comma as decimal point and kHz (823100) are read
    too; lines starting with # are comments."""
    items, bad = [], []
    for line in str(text or '').splitlines():
        s = line.strip()
        if not s or s.startswith('#'):
            continue
        if len(s) > MAX_LINE:       # the expression below takes quadratic time on such a line
            bad.append(s[:60] + '...')
            continue
        m = None if _SPLIT.match(s) else _LINE.match(s)
        f = float(m.group(1).replace(',', '.')) if m else float('nan')
        if f >= 24000.:
            f /= 1000.
        if not (math.isfinite(f) and 0.5 <= f <= 6000.) or len(items) >= MAX_OWN:
            bad.append(s)
            continue
        items.append((round(f, 4), m.group(2)))
    return items, bad


def _arrays(freqs, levels):
    f = np.asarray(freqs, dtype=np.float64)
    y = np.asarray(levels, dtype=np.float64)
    order = np.argsort(f, kind='stable')
    f, y = f[order], y[order]
    with np.errstate(invalid='ignore'):
        have = np.isfinite(y) & (y > NO_DATA_DB)
    return f, y, have


def _step(f):
    d = np.diff(f)
    d = d[d > 0]
    return float(np.median(d)) if d.size else 0.025


def _inside(f, spans):
    m = np.zeros(f.size, dtype=bool)
    for lo, hi in spans:
        m |= (f >= lo) & (f <= hi)
    return m


def calibrated_floor(spectrum):
    """The noise floor of the receiver in the levels of this scan (dBFS/Hz),
    None when the scan was not levelled with a floor calibration."""
    info = getattr(spectrum, 'cleanup_info', None) or {}
    ref = info.get('floor_ref_db') if info.get('flatten') else None
    return None if ref is None else float(ref)


def quiet_level(values, percentile=FLOOR_PERCENTILE, cal_floor=None):
    """(level, from the calibration): the quiet part of ``values``; the
    calibrated floor instead when they have none (NO_QUIET_DB)."""
    q = float(np.percentile(values, percentile))
    if cal_floor is not None and q > cal_floor + NO_QUIET_DB:
        return float(cal_floor), True
    return q, False


def suggest_threshold(freqs, levels, cal_floor=None):
    """MARGIN_DB above the quiet part of the scan, None without data. Without
    a calibration (``cal_floor``) it assumes that a tenth of the scan at
    least is quiet: look at the line."""
    f, y, have = _arrays(freqs, levels)
    if not have.any():
        return None
    return float(round(2. * (quiet_level(y[have], cal_floor=cal_floor)[0] + MARGIN_DB)) / 2.)


def tv_channels(freqs, levels, cal_floor=None):
    """[(lo, hi)] MHz: TV channels that hold a multiplex, joined. A channel of
    which less than half was measured is not judged."""
    f, y, have = _arrays(freqs, levels)
    band = have & (f >= TV_RASTERS[0][0]) & (f < TV_RASTERS[0][1])
    if not band.any():
        return []
    quiet = quiet_level(y[band], cal_floor=cal_floor)[0]
    step = _step(f)
    found = []
    for first, last, width in TV_RASTERS:
        for k in range(int(round((last - first) / width))):
            lo = first + k * width
            v = y[have & (f >= lo + .2) & (f <= lo + width - .2)]        # inside the guard bands
            if v.size * step < width / 2.:
                continue
            if np.percentile(v, 10) >= quiet + TV_MOST_DB and np.median(v) >= quiet + TV_HALF_DB:
                found.append((lo, lo + width))
    joined = []
    for lo, hi in sorted(found):
        if joined and lo <= joined[-1][1] + 1e-6:
            joined[-1] = (joined[-1][0], max(hi, joined[-1][1]))
        else:
            joined.append((lo, hi))
    return joined


def _runs(f, mask, step, keys=None):
    """[(first index, last index)] of neighbouring points of ``mask`` (a hole
    in the grid or another key ends a run)."""
    ix = np.flatnonzero(mask)
    if not ix.size:
        return []
    cut = (np.diff(ix) > 1) | (np.diff(f[ix]) > 1.5 * step)
    if keys is not None:
        cut |= keys[ix][1:] != keys[ix][:-1]
    starts = np.r_[0, np.flatnonzero(cut) + 1]
    ends = np.r_[np.flatnonzero(cut), ix.size - 1]
    return [(int(ix[a]), int(ix[b])) for a, b in zip(starts, ends)]


def _spans(f, mask, step):
    return [(f[a] - step / 2., f[b] + step / 2.) for a, b in _runs(f, mask, step)]


def free_ranges(freqs, levels, threshold, min_width_mhz, unreliable=(), regions=(), cal_floor=None):
    """dict(free=[dict(lo, hi, status)], not_measured=[(lo, hi)],
    unreliable=[(lo, hi)], not_allowed=[(lo, hi)], tv=[(lo, hi)]), MHz.
    ``regions``: bands.regions() of the country; parts with status 'no' are
    left out of ``free``."""
    f, y, have = _arrays(freqs, levels)
    out = dict(free=[], not_measured=[], unreliable=[], not_allowed=[], tv=[])
    if not f.size:
        return out
    step = _step(f)
    deaf = _inside(f, unreliable) & have
    status = np.full(f.size, '', dtype=object)
    for r in regions:
        status[(f >= r['lo']) & (f < r['hi'])] = r['status']
    forbidden = status == 'no'
    out['tv'] = tv_channels(f, y, cal_floor)
    tv = np.zeros(f.size, dtype=bool)
    for lo, hi in out['tv']:
        tv |= (f >= lo) & (f < hi)
    with np.errstate(invalid='ignore'):
        quiet = have & (y < threshold) & ~deaf & ~tv
    for a, b in _runs(f, quiet & ~forbidden, step, keys=status):
        lo, hi = f[a] - step / 2., f[b] + step / 2.
        if a:                           # a nearer neighbour (a finer part of an imported scan): half way to it (F-6)
            lo = max(lo, (f[a - 1] + f[a]) / 2.)
        if b + 1 < f.size:
            hi = min(hi, (f[b] + f[b + 1]) / 2.)
        for r in regions:               # not across the border of a rule
            if r['lo'] <= f[a] < r['hi']:
                lo = max(lo, r['lo'])
            if r['lo'] <= f[b] < r['hi']:
                hi = min(hi, r['hi'])
        for t_lo, t_hi in out['tv']:    # half a step must not reach into a multiplex
            if t_hi <= f[a]:
                lo = max(lo, t_hi)
            if t_lo > f[b]:
                hi = min(hi, t_lo)
        if hi - lo >= min_width_mhz - 1e-6:
            out['free'].append(dict(lo=float(lo), hi=float(hi), status=status[a]))
    holes = _spans(f, ~have, step)
    jumps = np.flatnonzero(np.diff(f) > 1.5 * step)
    holes += [(f[i] + step / 2., f[i + 1] - step / 2.) for i in jumps]
    out['not_measured'] = sorted((float(a), float(b)) for a, b in holes)
    out['unreliable'] = [(float(a), float(b)) for a, b in _spans(f, deaf, step)]
    out['not_allowed'] = [(float(a), float(b)) for a, b in _spans(f, quiet & forbidden, step)]
    return out


def free_list(ranges, step=LIST_STEP_MHZ, half_width=OWN_HALF_WIDTH_MHZ):
    """MHz on the ``step`` grid whose channel (+-``half_width``) lies inside one
    of ``ranges['free']`` (free_ranges)."""
    step_khz = int(round(step * 1000))
    out = []
    for r in ranges['free']:
        first = int(math.ceil((r['lo'] + half_width) * 1000. / step_khz - 1e-3))
        last = int(math.floor((r['hi'] - half_width) * 1000. / step_khz + 1e-3))
        out += [k * step_khz / 1000. for k in range(first, last + 1)]
    return out


def free_list_text(frequencies):
    """The file of "Import frequencies from file" of a WWB inclusion group."""
    return ''.join('%.3f\n' % f for f in frequencies)


def _gap_in(f, lo, hi, step):
    """True when points are missing from the grid ``f`` (sorted) somewhere in lo..hi (F-2)."""
    a, b = np.searchsorted(f, lo, 'right'), np.searchsorted(f, hi, 'left')
    d = np.diff(f[max(a - 1, 0):b + 1])
    return bool(d.size) and float(d.max()) > 1.5 * step


def check_frequencies(freqs, levels, threshold, frequencies, unreliable=(),
                      half_width=OWN_HALF_WIDTH_MHZ, cal_floor=None):
    """For every own frequency: dict(mhz, name, state, over). state 'above':
    a measured point near it reaches the threshold; 'below': all of its channel
    was measured and stays under it; 'tv': the same, on a TV multiplex;
    'unknown': anything else."""
    f, y, have = _arrays(freqs, levels)
    step = _step(f)
    deaf = _inside(f, unreliable)
    tv = tv_channels(f, y, cal_floor)
    # a grid coarser than the channel still needs one measured point in it: none is never "below" (F-1)
    need = max(1, int(math.floor(2. * half_width / step + 1e-6)))
    out = []
    for mhz, name in frequencies:
        near = (f >= mhz - half_width - 1e-6) & (f <= mhz + half_width + 1e-6)
        seen = near & have
        top = float(y[seen].max()) if seen.any() else None
        if top is not None and top >= threshold:
            state = 'above'
        elif seen.sum() >= need and not (near & (deaf | ~have)).any() \
                and not _gap_in(f, mhz - half_width, mhz + half_width, step):
            state = 'tv' if any(lo <= mhz + half_width and hi >= mhz - half_width for lo, hi in tv) else 'below'
        else:
            state = 'unknown'
        out.append(dict(mhz=mhz, name=name, state=state,
                        over=None if top is None else top - threshold))
    return out


def _list(spans):
    text = ', '.join('%.3f-%.3f' % s for s in spans[:LISTED_SPANS])
    if len(spans) > LISTED_SPANS:
        text = '%s (+%d more)' % (text, len(spans) - LISTED_SPANS)
    return text


def sensitivity_marks(spectrum):
    """(unreliable [(lo, hi)], weak [(lo, hi, dB)]) from the marks of a scan."""
    unreliable, weak = [], []
    for m in getattr(spectrum, 'loss_bands', None) or []:
        if m.get('db', DEAF_DB) >= DEAF_DB:
            unreliable.append((m['lo'], m['hi']))
        else:
            weak.append((m['lo'], m['hi'], m['db']))
    unreliable += [(m['lo'], m['hi']) for m in getattr(spectrum, 'unmeasurable_bands', None) or []]
    # 16.12.2026 (owner): a band where the receiver clipped is as unreliable as an unmeasurable one - the
    # levels are kept as measured, but a level under the threshold there does not make the range free
    unreliable += [(m['lo'], m['hi']) for m in getattr(spectrum, 'overload_bands', None) or []]
    # M-5: points that one tile alone showed, replaced on the screen: a slotted transmitter looks like that too
    unreliable += [(m['lo'], m['hi']) for m in getattr(spectrum, 'one_tile_bands', None) or []]
    return unreliable, weak


def report(freqs, levels, threshold, min_width_mhz, unreliable=(), regions=(),
           frequencies=(), labels=None, weak=(), cal_floor=None, max_ranges=None):
    """The text for the window (one fact a line, so that it can be translated
    line by line and copied). ``labels``: {status: name of the status}."""
    f, y, have = _arrays(freqs, levels)
    if not have.any():
        return 'This scan has no measured points.'
    lines = []
    if quiet_level(y[have], cal_floor=cal_floor)[1]:
        lines.append('No quiet part in this scan: judged by the noise floor of the calibration.')
    if frequencies:
        lines.append('Your frequencies:')
        for c in check_frequencies(f, y, threshold, frequencies, unreliable, cal_floor=cal_floor):
            who = ('%.3f %s' % (c['mhz'], c['name'])).rstrip()
            if c['state'] == 'above':
                lines.append('%s: %.1f dB above the threshold' % (who, c['over']))
            elif c['state'] == 'below':
                lines.append('%s: below the threshold' % who)
            elif c['state'] == 'tv':
                lines.append('%s: below the threshold, but on a TV multiplex' % who)
            else:
                lines.append('%s: not measured' % who)
    got = free_ranges(f, y, threshold, min_width_mhz, unreliable, regions, cal_floor)
    # window audit of 27.12.2026 (D1, D2): "free" is what the rules allow; ranges for which the country has no
    # rule come after those, under their own heading, and are not in the sum
    allowed = [r for r in got['free'] if r['status'] != 'unknown']
    no_rule = [r for r in got['free'] if r['status'] == 'unknown']
    if regions:
        lines.append('Free and allowed: %.1f MHz' % sum(r['hi'] - r['lo'] for r in allowed))
    # P-2: a threshold in the noise gives thousands: ``max_ranges`` of them are listed, the rest counted
    left = len(got['free']) if max_ranges is None else max_ranges
    for part, heading in ((allowed, 'Below the threshold, %d range(s), MHz:'),
                          (no_rule, 'Below the threshold, no rule for the country, %d range(s), MHz:')):
        if not part or left <= 0:
            continue
        lines.append(heading % len(part))
        for r in part[:left]:
            label = (labels or {}).get(r['status'], '')
            line = '%.3f-%.3f (%d kHz)' % (r['lo'], r['hi'], round((r['hi'] - r['lo']) * 1000))
            if label:
                line += '  ' + label
            lost = max([db for lo, hi, db in weak if lo < r['hi'] and hi > r['lo']] or [0.])
            if lost:
                line = '%s  sensitivity down %d dB in a part' % (line, round(lost))
            lines.append(line)
        left -= len(part[:left])
    if max_ranges is not None and len(got['free']) > max_ranges:
        lines.append('And %d more range(s): Copy and Save for WWB have all of them.'
                     % (len(got['free']) - max_ranges))
    if not got['free']:
        lines.append('No range of this width is below the threshold.')
    if got['not_measured']:
        lines.append('Not measured: %s' % _list(got['not_measured']))
    if got['unreliable']:
        lines.append('Sensitivity lost, clipped or unsure reading, not counted: %s' % _list(got['unreliable']))
    if got['tv']:
        lines.append('TV multiplex, not counted: %s' % _list(got['tv']))
    if got['not_allowed']:
        lines.append('Not allowed in this country, left out: %s' % _list(got['not_allowed']))
    lines.append('A transmitter that was switched off during the scan is not in it.')
    return '\n'.join(lines)
