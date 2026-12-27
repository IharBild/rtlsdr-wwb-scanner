"""V22.7: own gain per band ("Suggest gain A+", decision of 18-19.11.2026).

One gain for a whole wide scan loses sensitivity: the survey of 10.11.2026
(claude/gain-survey-2026-11-10.md) found 470-560 MHz overloading from
22.9 dB on, while 560-700 MHz is 7.6 dB more sensitive at 49.6 dB than at
33.8 dB. With "Own gain per band" on, a short probe before the scan picks a
gain for every band, and each band is scanned with its own gain:

1. **Probe** (a few seconds): every band of the scan (BANDS, the bands of
   the gain survey) is read in steps of about one tile width at the gain of
   the scan ``g0``: PROBE_SAMPLES samples per step, the peak of the ADC
   samples and the share of clipped ones.
2. **Choice**: the gain may go up from ``g0`` by the headroom of the
   strongest step of the band minus MARGIN_DB, using the real gain steps
   (Scan settings > Calibrate gain steps; nominal ones without). Only gains
   with a floor calibration are taken when the floor is levelled, so every
   band is levelled with its own gain. The gain never goes below ``g0``:
   clipped tiles are re-measured with less gain as before (Overload).
3. **Check**: the strongest step of a band whose gain went up is read again
   at the new gain; if it clips or comes closer than MARGIN_DB / 2 to full
   scale, the next lower gain is tried (at most MAX_CHECKS).
4. **Scan**: bands with the same gain are scanned together (scanner/main.py,
   Scanner._run_banded). Levels are brought to the gain of the scan ``g0``
   (the real gain difference is subtracted), so a carrier keeps its level
   across a band edge and the export says, as always, "dBFS/Hz at the gain
   of the scan". The raw data of the bands stay untouched (only shifted
   by the gain difference); the gains are saved with the scan
   (cleanup_info['gain_plan']).

Bands narrower than MIN_BAND_MHZ get the lower gain of their neighbour
(no sub-scan of a few MHz).

V22.14 (MATH-04): a band is not raised over gain steps that were not
measured at its frequencies (gain_cal.step_known); the plan lists such bands
(``Plan.unmeasured``). Without a step table nothing changes.

V22.10 (A4, decision of 22.11.2026): **noise check**. A higher gain only
helps when the floor referred to the input gets lower: with the antenna
on, the floor is often set by the air or by compression of the tuner, and
then more gain only raises the floor on the screen (the user's dongle,
20.11: no gain on 470-700 MHz above ~36 dB, 200 MHz worse by 7 dB at 49.6
without any clipping). After the headroom check, the floor (20th percentile
of a Welch spectrum, signals do not move it) of the quietest probe step of
each of up to NOISE_SUBBANDS parts of the band is measured at ``g0`` and at
up to NOISE_MAX_GAINS higher gains (V22.14, AUD23-14: NOISE_READS readings,
``g0`` measured anew before every gain). The improvement referred to the
input is the real gain difference minus the rise of the floor, averaged over
the parts. A gain is kept only when it lowers the floor by NOISE_MIN_DB or
more; of the gains within NOISE_TIE_DB of the best one, the lowest is taken
(less risk of overload for the same floor).
"""
import logging
import time

import numpy as np

logger = logging.getLogger(__name__)

# the bands of the gain survey (gain_profile.BANDS_MHZ)
from wwb_scanner.scanner.gain_profile import BANDS_MHZ as BANDS

MARGIN_DB = 6.          # headroom of the ADC left after raising the gain
PEAK_PERCENTILE = 99.9  # peak of the samples (ignores single spikes)
PROBE_SAMPLES = 16384   # per probe step (~7 ms at 2.4 MS/s)
STEP_RATIO = 0.9        # probe step = STEP_RATIO x sample rate
MAX_CHECKS = 3
MIN_BAND_MHZ = 5.

# V22.10 (A4): noise check
NOISE_MIN_DB = 1.0       # the floor referred to the input must get at least this much lower
NOISE_TIE_DB = 0.5       # of the gains this close to the best one, the lowest is taken
NOISE_SUBBANDS = 3       # V22.14: parts of a band, the quietest probe step of each
NOISE_READS = 2          # V22.14: readings per step and gain, the lowest floor counts
NOISE_PERCENTILE = 20.   # V22.14: floor = this percentile of the spectrum
NOISE_MAX_GAINS = 4      # higher gains tried per band
NOISE_NPERSEG = 256


class PlanBand(object):
    def __init__(self, lo, hi, gain, headroom_db=None, clipped=False, strongest_hz=None, why=''):
        self.lo, self.hi = float(lo), float(hi)
        self.gain = float(gain)
        self.headroom_db = headroom_db
        self.clipped = bool(clipped)
        self.strongest_hz = strongest_hz
        self.why = why
        self.noise = None       # V22.10: [[gain, improvement dB], ...] of the noise check

    def as_list(self):
        return [round(self.lo, 6), round(self.hi, 6), round(self.gain, 1)]

    def __repr__(self):
        return 'PlanBand(%g-%g MHz, %.1f dB, %s)' % (self.lo, self.hi, self.gain, self.why)


class Plan(object):
    """The gain of every band of a scan; ``ref_gain``: the gain of the scan
    (levels are given at it)."""
    def __init__(self, ref_gain, bands, note='', seconds=0., unmeasured=None):
        # V22.14: [(lo, hi, highest gain with measured steps)] of the bands
        # that had headroom for more
        self.unmeasured = list(unmeasured or [])
        self.ref_gain = float(ref_gain)
        self.bands = list(bands)
        self.note = note
        self.seconds = seconds

    @property
    def banded(self):
        return any(abs(b.gain - self.ref_gain) > 0.05 for b in self.bands)

    def groups(self):
        """[(gain, [(lo, hi), ...])] - bands of one gain are scanned together."""
        out = {}
        for b in self.bands:
            out.setdefault(round(b.gain, 1), []).append((b.lo, b.hi))
        return [(g, sorted(r)) for g, r in sorted(out.items())]

    def text(self):
        return ', '.join('%g-%g %.1f' % (b.lo, b.hi, b.gain) for b in self.bands) + ' dB'

    def as_list(self):
        return [b.as_list() for b in self.bands]

    def unmeasured_text(self):
        """V22.14: which bands were held back by unmeasured gain steps."""
        if not self.unmeasured:
            return ''
        out = []
        for lo, hi, g in self.unmeasured:
            if out and abs(out[-1][1] - lo) < 1e-6 and abs(out[-1][2] - g) < 0.05:
                out[-1][1] = hi
            else:
                out.append([lo, hi, g])
        return 'gain steps not measured above %s: not raised higher there (Scan settings > ' \
               'Calibrate gain steps)' % ', '.join('%.1f dB at %g-%g MHz' % (g, lo, hi)
                                                   for lo, hi, g in out)


def split(segments, bands=BANDS):
    """The scan ranges cut at the band edges: [(lo, hi)] MHz in order."""
    edges = sorted({float(e) for b in bands for e in b})
    out = []
    for lo, hi in segments:
        cuts = [lo] + [e for e in edges if lo < e < hi] + [hi]
        out.extend((a, b) for a, b in zip(cuts[:-1], cuts[1:]) if b - a > 1e-6)
    return out


def candidates(gains, g0, has_floor=None):
    """Gains above ``g0`` that may be used (``has_floor(g)``: a floor
    calibration exists, when the floor is levelled)."""
    out = []
    for g in sorted(float(x) for x in gains):
        if g <= g0 + 0.05:
            continue
        if has_floor is not None and not has_floor(g):
            continue
        out.append(g)
    return out


def peak_db(iq):
    """Peak of the I and Q samples (PEAK_PERCENTILE) in dB below full scale."""
    a = np.asarray(iq)
    if a.size == 0:
        return -200.
    m = np.maximum(np.abs(a.real), np.abs(a.imag))
    p = float(np.percentile(m, PEAK_PERCENTILE))
    return 20. * np.log10(max(p, 1e-10))


def floor_db(iq, nperseg=NOISE_NPERSEG):
    """Floor of the samples: NOISE_PERCENTILE of the central half of a Welch
    spectrum (Hann, ``nperseg``), dB (relative: only differences are used).
    Carriers and signals over a part of it do not move it; None when too few
    samples."""
    x = np.asarray(iq)
    k = x.size // nperseg
    if k < 4:
        return None
    seg = x[:k * nperseg].reshape(k, nperseg)
    seg = seg - seg.mean(axis=1, keepdims=True)
    w = np.hanning(nperseg)
    p = np.fft.fftshift((np.abs(np.fft.fft(seg * w, axis=1)) ** 2).mean(axis=0))
    mid = np.r_[p[nperseg // 4:nperseg // 2 - 2], p[nperseg // 2 + 3:3 * nperseg // 4]]
    return 10. * np.log10(max(float(np.percentile(mid, NOISE_PERCENTILE)), 1e-30))


def noise_choice(g0, results, min_db=None, tie_db=None):
    """``results``: [(gain, improvement dB)] of the noise check. The gain to
    use: the lowest of those within ``tie_db`` of the best improvement, when
    the best is at least ``min_db``; else ``g0``."""
    min_db = NOISE_MIN_DB if min_db is None else min_db
    tie_db = NOISE_TIE_DB if tie_db is None else tie_db
    ok = [(g, d) for g, d in results if d is not None]
    if not ok:
        return g0
    best = max(d for _, d in ok)
    if best < min_db:
        return g0
    return min(g for g, d in ok if d >= best - tie_db and d >= min_db)


def noise_gains(g0, cands, g_top, n=None):
    """The gains the noise check tries: ``g_top`` and up to ``n``-1 lower
    candidates above ``g0``, spread evenly."""
    n = NOISE_MAX_GAINS if n is None else n
    pool = [c for c in cands if g0 + 0.05 < c <= g_top + 0.05]
    if len(pool) <= n:
        return sorted(pool, reverse=True)
    idx = np.unique(np.round(np.linspace(0, len(pool) - 1, n)).astype(int))
    return sorted((pool[i] for i in idx), reverse=True)


def noise_steps(floors, lo, hi, parts=None):
    """``floors``: [(floor at g0, centre Hz)] of the probe steps of the band
    ``lo``-``hi`` MHz without clipping. The quietest step of each of up to
    ``parts`` equal parts of the band: [centre Hz]."""
    parts = NOISE_SUBBANDS if parts is None else parts
    best = {}
    for fl, c in floors:
        k = min(parts - 1, max(0, int((c / 1e6 - lo) / max(hi - lo, 1e-9) * parts)))
        if k not in best or fl < best[k][0]:
            best[k] = (fl, c)
    return [best[k][1] for k in sorted(best)]


def choose(g0, cands, headroom_db, drop, clipped=False):
    """The highest gain of ``cands`` whose real rise over ``g0``
    (``drop(g, g0)``) stays within ``headroom_db - MARGIN_DB``; ``g0`` when
    none does (or the band clipped at ``g0``)."""
    if clipped or headroom_db is None:
        return g0
    room = headroom_db - MARGIN_DB
    best = g0
    for g in cands:
        if drop(g, g0) <= room + 1e-9:
            best = max(best, g)
    return best


def _merge(bands):
    """Neighbouring bands of one gain become one; narrow bands take the
    lower gain of a neighbour."""
    bands = [b for b in bands]

    def touching(a, b):
        return abs(a.hi - b.lo) < 1e-6 or abs(b.hi - a.lo) < 1e-6
    for i, b in enumerate(bands):
        if b.hi - b.lo < MIN_BAND_MHZ:
            near = [bands[j].gain for j in (i - 1, i + 1)
                    if 0 <= j < len(bands) and touching(bands[j], b)]
            if near and min(near) < b.gain:
                b.gain = min(near)
                b.why = (b.why + '; ' if b.why else '') + 'narrow band: gain of its neighbour'
    out = []
    for b in bands:
        if out and abs(out[-1].hi - b.lo) < 1e-6 and abs(out[-1].gain - b.gain) < 0.05:
            out[-1].hi = b.hi
            out[-1].why = out[-1].why if out[-1].why == b.why else (out[-1].why + '; ' + b.why)
            continue
        out.append(b)
    return out


def probe_steps(lo, hi, sample_rate):
    """Centre frequencies (Hz) of the probe steps of ``lo``-``hi`` MHz."""
    step = STEP_RATIO * sample_rate
    lo_hz, hi_hz = lo * 1e6, hi * 1e6
    n = max(1, int(np.ceil((hi_hz - lo_hz) / step)))
    return [lo_hz + (k + 0.5) * (hi_hz - lo_hz) / n for k in range(n)]


def make_plan(rx, segments, g0, gains, sample_rate, has_floor=None, drop=None,
              should_stop=None, clip_ratio=None, overload_ratio=1e-3, known=None, gain_acts=None):
    """Probe the bands of ``segments`` with the open receiver ``rx`` (at the
    gain ``g0``) and return the Plan. The gain of ``rx`` is ``g0`` again
    afterwards. Never raises for a band: a band that can not be probed
    keeps ``g0``. ``known(g_hi, g_lo, f_hz)``: the gain steps in between are
    measured there (V22.14); a band only gets gains for which this holds at
    all its probe steps. ``gain_acts(lo_mhz)``: False for a band that starts
    where the dongle reads past the tuner; it keeps ``g0`` and is not probed."""
    from wwb_scanner.scanner import sample_processing as sp
    from wwb_scanner.receivers import as_receiver
    rx = as_receiver(rx)
    clip_ratio = clip_ratio or sp.clip_ratio
    if drop is None:
        def drop(g_hi, g_lo, f_hz=None):
            return float(g_hi) - float(g_lo)
    t0 = time.monotonic()
    cands = candidates(gains, g0, has_floor)
    pieces = split(segments)
    if not cands:
        why = ('no gain above %.1f dB has a floor calibration' % g0 if has_floor is not None
               else 'no gain above %.1f dB' % g0)
        return Plan(g0, [PlanBand(lo, hi, g0, why=why) for lo, hi in pieces], note=why)
    run = sp.run_with_timeout
    def floor_at(gain):
        """The lowest floor of NOISE_READS readings at ``gain`` (None: a
        reading clipped or was too short)."""
        run(setattr, sp.TUNE_TIMEOUT, rx, 'gain', gain)
        run(rx.read, sp.READ_TIMEOUT, sp.NUM_SAMPLES_DISCARDED)
        got = []
        for _ in range(NOISE_READS):
            x = run(rx.read, sp.READ_TIMEOUT, PROBE_SAMPLES)
            fl = floor_db(x)
            if fl is None or clip_ratio(x) >= overload_ratio:
                return None
            got.append(fl)
        return min(got)
    bands, unmeasured = [], []
    try:
        for lo, hi in pieces:
            if should_stop is not None and should_stop():
                bands.append(PlanBand(lo, hi, g0, why='stopped'))
                continue
            if gain_acts is not None and not gain_acts(lo):
                bands.append(PlanBand(lo, hi, g0, why='direct sampling: the gain does not act'))
                continue
            worst, worst_hz, clipped = None, None, False
            floors = []                     # V22.10: (floor at g0, step) of the band
            steps = probe_steps(lo, hi, sample_rate)
            for c in steps:
                run(rx.tune, sp.TUNE_TIMEOUT, c)
                run(rx.read, sp.READ_TIMEOUT, sp.NUM_SAMPLES_DISCARDED)
                x = run(rx.read, sp.READ_TIMEOUT, PROBE_SAMPLES)
                step_clips = clip_ratio(x) >= overload_ratio
                if step_clips:
                    clipped = True
                h = -peak_db(x)
                if worst is None or h < worst:
                    worst, worst_hz = h, c
                fl = floor_db(x)
                if fl is not None and not step_clips:
                    floors.append((fl, c))
            fd = (lambda g, gg, f=worst_hz: drop(g, gg, f))
            g = choose(g0, cands, worst, fd, clipped)
            usable = cands
            if known is not None:
                usable = [x for x in cands if all(known(x, g0, f) for f in steps)]
            limit = None
            if known is not None and g > g0 + 0.05:
                held = choose(g0, usable, worst, fd, clipped)
                if g > held + 0.05:
                    limit = max(usable) if usable else g0
                    unmeasured.append((lo, hi, limit))
                    g = held
            why = ('clips at %.1f dB' % g0 if clipped else
                   'headroom %.1f dB at %.3f MHz' % (worst, (worst_hz or 0) / 1e6))
            if limit is not None:
                why += '; gain steps not measured above %.1f dB' % limit
            # check the strongest step at the new gain
            tries = 0
            while g > g0 + 0.05 and tries < MAX_CHECKS:
                tries += 1
                run(rx.tune, sp.TUNE_TIMEOUT, worst_hz)
                run(setattr, sp.TUNE_TIMEOUT, rx, 'gain', g)
                run(rx.read, sp.READ_TIMEOUT, sp.NUM_SAMPLES_DISCARDED)
                x = run(rx.read, sp.READ_TIMEOUT, PROBE_SAMPLES)
                h = -peak_db(x)
                if clip_ratio(x) < overload_ratio and h >= MARGIN_DB / 2.:
                    why += '; checked at %.1f dB: headroom %.1f dB' % (g, h)
                    break
                lower = [c for c in usable if c < g - 0.05]
                why += '; %.1f dB too strong (headroom %.1f dB)' % (g, h)
                g = lower[-1] if lower else g0
            else:
                if g > g0 + 0.05:
                    g = g0
            noise = None
            if g > g0 + 0.05:
                # V22.10 (A4): keep a higher gain only when the floor
                # referred to the input gets lower by NOISE_MIN_DB
                quiet = noise_steps(floors, lo, hi)
                results = []
                for gg in noise_gains(g0, usable, g):
                    if should_stop is not None and should_stop():
                        break
                    imps = []
                    for c in quiet:
                        run(rx.tune, sp.TUNE_TIMEOUT, c)
                        # V22.14 (AUD23-14): the floor at g0 right before it,
                        # not the single reading of the probe a while ago
                        fl0 = floor_at(g0)
                        fl = None if fl0 is None else floor_at(gg)
                        if fl is None:
                            imps = None
                            break
                        imps.append(drop(gg, g0, c) - (fl - fl0))
                    results.append((gg, float(np.mean(imps)) if imps else None))
                g_noise = noise_choice(g0, results) if quiet else g0
                noise = [[round(gg, 1), None if d is None else round(d, 2)] for gg, d in results]
                why += '; noise: %s -> %.1f dB' % (
                    ', '.join('%.1f dB %s' % (gg, 'n/a' if d is None else '%+.1f' % d)
                              for gg, d in results) or 'no quiet step', g_noise)
                g = g_noise
            if not abs(_gain_now(rx, g0) - g0) <= 0.05:
                # V22.10: the next band is probed at g0 again (before, it was
                # probed at the gain the check of this band left set)
                run(setattr, sp.TUNE_TIMEOUT, rx, 'gain', g0)
            pb = PlanBand(lo, hi, g, headroom_db=worst, clipped=clipped,
                          strongest_hz=worst_hz, why=why)
            pb.noise = noise
            bands.append(pb)
    finally:
        # V22.9 (external audit AUD-05): not on a dongle a USB error closed
        # (the scan opens it anew) or one with a call that still hangs
        if getattr(rx, 'is_open', True) and not sp.stuck_usb_calls():
            try:
                run(setattr, sp.TUNE_TIMEOUT, rx, 'gain', g0)
            except Exception:
                logger.exception('could not set the gain back to %s dB', g0)
    bands = _merge(bands)
    plan = Plan(g0, bands, seconds=time.monotonic() - t0, unmeasured=unmeasured)
    if unmeasured and not plan.banded:
        plan.note = plan.unmeasured_text()
    logger.info('gain plan (%.1f s): %s', plan.seconds, '; '.join(
        '%g-%g MHz %.1f dB (%s)' % (b.lo, b.hi, b.gain, b.why) for b in bands))
    return plan


def _gain_now(rx, default):
    try:
        return float(rx.gain)
    except Exception:
        return float('nan')


THRESHOLD_DB = 2.     # K-4: a border whose measured step differs from the table by this much is corrected
                     # (a first guess, not measured on hardware: TODO-HW)


def boundary_offsets(bands, g0, measured, table_diff, threshold=None):
    """K-4 stage 2: corrections (dB, added to the level shift of a band) from the steps measured at the borders
    of touching bands.

    ``bands``: [(lo, hi, gain)] sorted by ``lo``; ``measured``: {i: (step_db, bins)} for the border between band
    i and i + 1, the step B - A of one signal read at both gains (``gain_cal.overlap_step``); ``table_diff``:
    {i: shift of band i + 1 minus shift of band i at the border, from the calibration table}.
    A border with a measured step that differs from the table by ``threshold`` or more is corrected: afterwards
    the difference of the two shifts is the measured step. In a chain of touching bands the band whose gain is
    nearest to ``g0`` keeps its table shift and the others follow along the chain. Everything else (no
    measurement, NaN, a small difference, a gap between bands, equal gains) changes nothing.
    Returns ``(offsets, notes)``: one offset per band and one note per border of two different gains."""
    threshold = THRESHOLD_DB if threshold is None else threshold
    n = len(bands)
    delta = [0.] * max(n - 1, 0)
    notes = []
    for i in range(n - 1):
        if abs(bands[i][1] - bands[i + 1][0]) > 1e-6 or abs(bands[i][2] - bands[i + 1][2]) < 0.05:
            continue
        step, bins = measured.get(i, (float('nan'), 0))
        table = float(table_diff.get(i, float('nan')))
        d = float(step) - table if np.isfinite(step) and np.isfinite(table) else float('nan')
        ok = bool(np.isfinite(d) and abs(d) >= threshold)
        if ok:
            delta[i] = d
        notes.append(dict(index=i, border_mhz=bands[i][1], gains=(bands[i][2], bands[i + 1][2]),
                          step=float(step), table=table, bins=int(bins), corrected=ok,
                          delta=(d if ok else 0.)))
    off = [0.] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and abs(bands[j][1] - bands[j + 1][0]) <= 1e-6:
            j += 1
        anchor = min(range(i, j + 1), key=lambda k: (abs(bands[k][2] - g0), k))
        for k in range(anchor + 1, j + 1):
            off[k] = off[k - 1] + delta[k - 1]
        for k in range(anchor - 1, i - 1, -1):
            off[k] = off[k + 1] - delta[k]
        i = j + 1
    return off, notes


def offsets_at(f_mhz, bands, offsets):
    """The offset of the band every frequency lies in (the last band for a frequency at its upper edge;
    outside all bands: 0)."""
    f = np.asarray(f_mhz, dtype=np.float64)
    out = np.zeros(f.size)
    for (lo, hi, _g), o in zip(bands, offsets):
        out[(f >= lo - 1e-9) & (f < hi - 1e-9)] = o
    if bands:
        out[np.isclose(f, bands[-1][1])] = offsets[-1]
    return out


def level_shift(f_mhz, g_band, g0, drop):
    """dB to subtract from levels measured at ``g_band`` to give them at
    ``g0``: the real gain difference at every frequency (evaluated every
    MHz and interpolated)."""
    f = np.asarray(f_mhz, dtype=np.float64)
    if f.size == 0 or abs(g_band - g0) < 0.05:
        return np.zeros(f.size)
    grid = np.arange(np.floor(f.min()), np.ceil(f.max()) + 1.0, 1.0)
    vals = np.array([drop(g_band, g0, x * 1e6) for x in grid], dtype=np.float64)
    return np.interp(f, grid, vals)
