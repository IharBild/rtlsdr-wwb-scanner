# Copyright (c) 2015-2017 Matthew Reid. Changed since 2026-11-04 by IharBild and contributors, see CHANGELOG.md.
# SPDX-License-Identifier: GPL-2.0-only
"""Settings of a scan.

V22.0 (audit 16.11, item 1): one schema for the whole program.

- The default values ARE the tested configuration (every test and every
  measurement on the user's RTL-SDR Blog V4 since V20.8): 2400 kHz, gain
  33.8 dB, Hann window of 96 points (25 kHz bins), 2048 x 40 samples per
  tile, overlap 0.65 (tile step 775 kHz), overload check, peak check and the
  clean scan switched on. Before V22.0 the core still had the values of the
  original project (2048 kHz, boxcar, 8192 x 20, overlap 0.5): a scan
  started without the window got settings nobody had tested.
- The window (ui/pyside/scanner.py FACTORY) and the QML take their values
  from here (``TESTED``); a test checks the remaining QML copies.
- Only the keys below exist. A key with a typo is an error; keys of earlier
  versions found in stored settings (fft_size, rtl_crop, smoothing ...) are
  dropped when the settings are read.
- V23: the limits of the gain, the sample rate and the frequency are those of
  the receiver profile (receivers/profile.py). Settings without a profile are
  RTL-SDR settings, as before.
"""
import math

from wwb_scanner.utils.config import Config
from wwb_scanner.limits import MIN_FREQ_MHZ, MAX_FREQ_MHZ

# V22.8 (external audit B7): the range a scan may cover is checked against the
# receiver profile (V23); the RTL-SDR profile takes its range from here.
RTL_RANGE_MHZ = (MIN_FREQ_MHZ, MAX_FREQ_MHZ)

# V22.9 (external audit P2-GAIN1, P2-RATE1, P2-FCORR1): what the dongle
# takes. RTL2832U sample rates (librtlsdr): 225-300 kHz and 900-3200 kHz.
# Above 2.56 MS/s the RTL2832U drops samples (RTL-SDR Blog datasheet:
# "2.56 MHz stable (up to 3.2 MHz with drops)"); at 3.2 MS/s the levels were
# ~10 dB lower than at 2.4 MS/s with the narrow IF filter of V22.10 (stress
# audit, 23.11.2026; before the filter ~17 dB) - a warning, the rate stays
# settable.
MIN_GAIN_DB = 0.
MAX_GAIN_DB = 49.6
SAMPLE_RATE_RANGES_HZ = ((225001., 300000.), (900001., 3200000.))
STABLE_SAMPLE_RATE_HZ = 2.56e6
MAX_PPM = 300

# V22.14 (audits 23-24.11, AUD23-04): limits of one tile. Without them a typo
# took gigabytes of memory or a tile that ran into the USB time limit
# (sample_processing.READ_TIMEOUT, 40 s), reported as "unplug the dongle".
MIN_WINDOW_SIZE = 8
MAX_WINDOW_SIZE = 16384
MAX_SAMPLES_PER_TILE = 2 ** 23          # samples per sweep x sweeps
MAX_TILE_READ_S = 20.


def finite_number(v):
    """``v`` as a float, or None when it is not a finite number (V22.14: one
    test for all settings; True is not a gain of 1 dB)."""
    if isinstance(v, bool):
        return None
    try:
        v = float(v)
    except (TypeError, ValueError, OverflowError):
        return None
    return v if math.isfinite(v) else None


def whole_number(v):
    """``v`` as an int, or None when it is not a finite whole number."""
    n = finite_number(v)
    return int(n) if n is not None and n == int(n) else None


# V22.10 (decision of 23.11.2026): the window size is set for this sample
# rate; at another rate the window grows or shrinks with it, so a point of
# the scan stays as wide (96 points at 2.4 MS/s = 25 kHz -> 128 at 3.2,
# 82 at 2.048, 102 at 2.56 MS/s). Off: the window size is used as it is.
WINDOW_REF_RATE_HZ = 2.4e6

# The width of a point of the scan when the window size is not set.
POINT_HZ = 25e3


def window_size_for(sample_rate, bin_hz=POINT_HZ):
    """V23: the FFT window whose bins are about ``bin_hz`` wide (96 at
    2.4 MS/s, 102 at 2.56: bins of 25.098 kHz)."""
    return int(round(sample_rate / bin_hz))


def rate_for_25khz_bins(sample_rate, bin_hz=POINT_HZ):
    """V23.5 (DSP-3): the sample rate nearest to ``sample_rate`` that is a whole number of ``bin_hz`` bins
    (2.56 MS/s -> 2.55, 2.048 -> 2.05, 2.88 -> 2.875)."""
    return round(sample_rate / bin_hz) * bin_hz


def welch_segments(samples, window):
    """Segments scanner/psd.welch averages (50 % overlap)."""
    overlap = window // 2
    return (samples - overlap) // (window - overlap)


def tile_samples(sampling):
    """V23: samples of one tile of a receiver other than the RTL-SDR: as many
    Welch segments as the settings give on the RTL-SDR at 2.4 MS/s (the same
    averaging; decision of the owner, 29.11.2026), a multiple of 512.
    On the RTL-SDR a tile is Samples Per Sweep x Sweeps Per Scan at any rate."""
    rate = float(sampling.get('sample_rate'))
    set_window = sampling.get('window_size')
    if set_window:
        follows = sampling.get('window_follows_rate')
        window = effective_window(set_window, rate, True if follows is None else bool(follows))
        reference = int(set_window)
    else:
        window = window_size_for(rate)
        reference = window_size_for(WINDOW_REF_RATE_HZ)
    segments = welch_segments(int(sampling.get('samples_per_sweep'))
                              * int(sampling.get('sweeps_per_scan')), reference)
    overlap = window // 2
    needed = segments * (window - overlap) + overlap
    return -(-needed // 512) * 512


def effective_window(window_size, sample_rate, follows=True):
    """The FFT window used at ``sample_rate`` for the window size set at
    WINDOW_REF_RATE_HZ (V22.10)."""
    n = finite_number(window_size)
    if n is None:
        raise ValueError('The window size must be a whole number (it is %r).' % (window_size,))
    w = int(n)
    if not follows:
        return w
    fs = finite_number(sample_rate)
    if fs is None or fs <= 0 or abs(fs - WINDOW_REF_RATE_HZ) < 1.:
        return w
    return max(8, int(round(w * fs / WINDOW_REF_RATE_HZ)))


# The tested configuration in the units of the scanner core.
TESTED = dict(
    sample_rate=2.4e6,
    gain=33.8,
    window_type='hann',
    window_size=96,
    window_follows_rate=True,   # V22.10: 25 kHz points at every sample rate
    samples_per_sweep=2048,
    sweeps_per_scan=20,         # V23.1: was 40; noise 0.15 dB per tile is below the 0.16 dB structure of the floor, a scan is 22 % faster
    sweep_overlap_ratio=0.65,
    auto_gain=True,
    verify_peaks=True,
    band_gain=False,        # V22.7: own gain per band (A+); V22.12: on; V23.2: off again (decision of 07.12.2026:
                            # the floor steps of the bands it raises read as a fault)
    clean_ripple=True,
    clean_spurs=True,
    clean_images=False,
    clean_floor=True,
    export_spurs_raw=False,  # V23.5 (DSP-1): off by decision of the owner 20.12.2026: what the clean scan hides (own spurs, lines, comb) stays hidden in the files for WWB / WSM too; True brings it back
)

# V23.6 (expert review UX-16; values of the owner's decision of 22.12.2026): scan profiles. A profile sets these four
# values and nothing else. Standard is the tested configuration. Fast reads half as long. Precise looks at points half as
# wide (window 192: 12.5 kHz, a narrow carrier stands higher over the floor) and reads twice as long, so the noise of a
# point stays that of Standard. The overlap ratio is the same in all three: the file of a floor calibration is named by
# gain, sample rate and window only, so another tile step would break the levelling.
# TODO-HW: neither Fast nor Precise (192 x 40 sweeps) was measured on a dongle.
PROFILE_KEYS = ('samples_per_sweep', 'sweeps_per_scan', 'sweep_overlap_ratio', 'window_size')


def _profile(**changes):
    return dict({k: TESTED[k] for k in PROFILE_KEYS}, **changes)


PROFILES = dict(fast=_profile(sweeps_per_scan=10),
                standard=_profile(),
                precise=_profile(sweeps_per_scan=40, window_size=192))


class ScanConfig(Config):
    DEFAULTS = dict(
        scan_range=[470., 536.],
        scan_ranges=None,         # V18: several ranges [[lo, hi], ...] in one scan
        gain_calibration=False,   # V20.5: survey + gain step calibration (gain_cal)
    )
    # stored with the settings of a scan in db.json
    META_KEYS = ('eid', 'datetime', 'name')
    CHILD_KEYS = ('device', 'sampling', 'processing')
    def __init__(self, initdict=None, **kwargs):
        super(ScanConfig, self).__init__(initdict, **kwargs)
        if 'device' not in self._data:
            self['device'] = DeviceConfig()
        if 'sampling' not in self._data:
            self['sampling'] = SamplingConfig()
        if 'processing' not in self._data:
            self['processing'] = ProcessingConfig()
    def _deserialize_child(self, key, val, cls=None):
        cls = {'device': DeviceConfig, 'sampling': SamplingConfig,
               'processing': ProcessingConfig}[key]
        return super(ScanConfig, self)._deserialize_child(key, val, cls)
    @classmethod
    def for_profile(cls, key):
        """V23: new settings for one kind of receiver, with its own gain and
        sample rate (a gain in dB and a gain index are never mixed)."""
        from wwb_scanner.receivers import profile as profiles
        p = profiles.get_profile(key)
        conf = cls()
        if p is not profiles.RTL_SDR:       # RTL settings are stored as before
            conf.device.profile = p.key
            conf.device.gain = p.default_gain
            conf.sampling.sample_rate = p.default_sample_rate
            conf.sampling.sweep_overlap_ratio = 2 * p.tile_step_ratio
        return conf
    def profile(self):
        """V23: the DeviceProfile of these settings (UnknownProfile)."""
        from wwb_scanner.receivers.profile import get_profile
        return get_profile(self.device.get('profile'))
    def other_profile(self):
        """V23: the profile when these settings are for a receiver other than
        the RTL-SDR, else None (the RTL-SDR rules stay as they were)."""
        if self.device.get('profile') in (None, 'rtlsdr'):
            return None
        return self.profile()
    def segments(self):
        """[(lo, hi)] MHz of this scan. ValueError / TypeError when the
        ranges are not pairs of numbers."""
        if self.get('scan_ranges'):
            return [(float(a), float(b)) for a, b in self.scan_ranges]
        lo, hi = self.scan_range
        return [(float(lo), float(hi))]
    def out_of_range(self):
        """V22.8 (external audit B7): None, or the text when a range of this
        scan is outside what the dongle tunes (0, -100 or 2000 MHz were
        accepted and scanned). Ranges that are not numbers are left to check()."""
        try:
            segs = self.segments()
        except (TypeError, ValueError, OverflowError):
            return None
        try:
            p = self.profile()
        except ValueError as exc:
            return str(exc)
        low, high = p.freq_min_hz / 1e6, p.freq_max_hz / 1e6
        for lo, hi in segs:
            if not (math.isfinite(lo) and math.isfinite(hi)):
                continue
            if lo < low or hi > high:
                return ('The dongle scans %g-%g MHz: %g-%g MHz is outside that range.'
                        % (low, high, lo, hi))
        return None
    def device_problem(self):
        """V22.9: None, or why the dongle can not take the gain, the sample
        rate or the frequency correction of these settings (text). A gain
        that was not a number became 0 dB, 100 dB became 49.6 dB, 100000 ppm
        was passed on."""
        try:
            p = self.profile()
        except ValueError as exc:
            return str(exc)
        g = self.device.get('gain')
        if g is not None:
            if p.gain_unit == 'dB':
                gv = finite_number(g)
                if gv is None or not (p.gain_min - 0.05 <= gv <= p.gain_max + 0.05):
                    return 'The gain must be %g-%g dB (it is %r).' % (p.gain_min, p.gain_max, g)
            else:
                n = whole_number(g)
                if n is None or not p.gain_min <= n <= p.gain_max:
                    return ('The gain of the %s is a gain index, a whole number from %d to %d '
                            '(it is %r).' % (p.name, p.gain_min, p.gain_max, g))
        r = self.sampling.get('sample_rate')
        rv = finite_number(r)
        # V22.14 (AUD23-06): whole Hz, no tolerance - on the V4 225000, 300001,
        # 900000 and 3200001 Hz are refused, 225001 and 900001 are taken
        if p.sample_rates:
            if rv is not None and rv > 0 and rv not in p.sample_rates:
                return ('The %s takes a sample rate of %s kHz (it is %.10g kHz).'
                        % (p.name, ' or '.join('%g' % (x / 1e3) for x in p.sample_rates),
                           rv / 1e3))
        elif rv is not None and rv > 0 and not any(lo <= round(rv) <= hi
                                                   for lo, hi in p.sample_rate_ranges):
            return ('The dongle takes a sample rate of 225-300 kHz or 900-3200 kHz, without '
                    '225 and 900 kHz themselves (it is %.10g kHz).' % (rv / 1e3))
        c = self.device.get('freq_correction')
        if p.has_ppm and c not in (None, 0):      # without ppm the value is not used
            cv = finite_number(c)
            if cv is None or abs(cv) > MAX_PPM or cv != int(cv):
                return ('The frequency correction must be a whole number of ppm, at most %d '
                        '(it is %r).' % (MAX_PPM, c))
        return None
    def settings_problem(self):
        """V22.14 (audits 23-24.11): None, or why a setting of the sampling is
        not usable (text). The ranges are check()'s, the dongle's limits
        device_problem()'s. These errors were reported as a dongle failure,
        as a raw Python text, or took gigabytes of memory."""
        s = self.sampling
        r = s.get('sample_rate')
        rate = finite_number(r)
        if rate is None or rate <= 0:
            return 'The sample rate must be a number above 0 (it is %r).' % (r,)
        if self.device.get('gain') is None:
            return 'The gain is not set: choose it in Device Settings.'
        why = self.device_problem() or self.engine_problem()
        if why:
            return why
        other = self.other_profile()        # V23: None for the RTL-SDR
        follows = s.get('window_follows_rate')
        follows = True if follows is None else bool(follows)
        w = s.get('window_size')
        if w is None:
            window = window_size_for(rate)          # 25 kHz bins (main.Scanner.window_size)
        else:
            n = whole_number(w)
            if n is None or not MIN_WINDOW_SIZE <= n <= MAX_WINDOW_SIZE:
                return ('The window size must be a whole number from %d to %d (it is %r).'
                        % (MIN_WINDOW_SIZE, MAX_WINDOW_SIZE, w))
            window = effective_window(n, rate, follows)
        v = s.get('samples_per_sweep')
        per_sweep = whole_number(v)
        if other is not None:
            # counted like on the RTL-SDR at 2.4 MS/s (tile_samples)
            window = whole_number(w) if w is not None else window_size_for(WINDOW_REF_RATE_HZ)
        if per_sweep is None or per_sweep < max(1, window):
            return ('Samples Per Sweep must be a whole number, at least the window size of %d '
                    'points (it is %r).' % (window, v))
        v = s.get('sweeps_per_scan')
        sweeps = whole_number(v)
        if sweeps is None or sweeps < 1:
            return 'Sweeps Per Scan must be a whole number, at least 1 (it is %r).' % (v,)
        total = per_sweep * sweeps
        counted = 'Samples Per Sweep x Sweeps Per Scan is'
        if other is not None and total <= MAX_SAMPLES_PER_TILE:
            total = tile_samples(s)
            counted = 'These settings need'
        if total > MAX_SAMPLES_PER_TILE:
            return ('%s %d samples per tile: the limit is %d.'
                    % (counted, total, MAX_SAMPLES_PER_TILE))
        if total / rate > MAX_TILE_READ_S:
            return ('One tile would take %.0f s to read (limit %.0f s): lower Samples Per Sweep '
                    'or Sweeps Per Scan.' % (total / rate, MAX_TILE_READ_S))
        v = s.get('sweep_overlap_ratio')
        ov = finite_number(v)
        if ov is None or ov < 0:
            return 'The overlap ratio must be a number above 0 and at most 1 (it is %r).' % (v,)
        keep = s.get('tile_keep_ratio')
        if keep is not None:
            k = finite_number(keep)
            if k is None or not 0 < k <= 0.5:
                return ('tile_keep_ratio must be above 0 and at most 0.5 (it is %r): the edges of '
                        'a tile roll off.' % (keep,))
            if other is not None and 2 * k > other.usable_bandwidth_ratio + 1e-9:
                return ('tile_keep_ratio must be at most %g for the %s (it is %r).'
                        % (other.usable_bandwidth_ratio / 2, other.name, keep))
        else:
            k = None
        gap = s.get('tile_center_gap_hz')
        if gap is not None:
            from wwb_scanner.scanner.sample_processing import tile_keep
            g = finite_number(gap)
            half = (tile_keep(None, other)[0] if k is None else k) * rate
            if g is None or not 0 <= g < half:
                return ('tile_center_gap_hz must be 0 or more and below %.0f Hz, the kept half of '
                        'a tile (it is %r).' % (half, gap))
        return None
    def warnings(self):
        """V22.9 (external audit P3-14): settings that scan, but not well."""
        out = []
        if self.device.get('profile') not in (None, 'rtlsdr'):
            return out                          # both are about the RTL2832U
        r = finite_number(self.sampling.get('sample_rate')) or 0.
        if r > STABLE_SAMPLE_RATE_HZ + 1:
            out.append('Sample rate %.3f MS/s is above %.2f MS/s, the stable limit of the RTL2832U: '
                       'the dongle may drop samples and the levels are not comparable with scans '
                       'at 2.4 MS/s (at 3.2 MS/s they were about 10 dB lower).'
                       % (r / 1e6, STABLE_SAMPLE_RATE_HZ / 1e6))
        elif r > STABLE_SAMPLE_RATE_HZ - 1:
            # V22.14 (dng-01): measured on the user's V4, 23.11.2026
            out.append('At %.2f MS/s the levels are about 1.4 dB lower than at 2.4 MS/s: do not '
                       'compare them directly.' % (r / 1e6))
        out += self._grid_hint(r)
        return out
    def _grid_hint(self, rate):
        """V23.5 (DSP-3): [text] when the bins of a tile do not fall on the 25 kHz channel grid at this rate
        (the window follows the rate, or is not set) and at the nearest rate of whole 25 kHz they do, else []."""
        s = self.sampling
        if rate <= 0:
            return []
        w = s.get('window_size')
        follows = s.get('window_follows_rate')
        follows = True if follows is None else bool(follows)
        if w is not None and not follows:
            return []                       # the user set the window: the bin width is theirs
        def bin_at(r):
            window = window_size_for(r) if w is None else effective_window(w, r, True)
            return r / window if window else 0.

        def on_grid(bin_hz):
            """Is every 25 kHz channel a point: 25 kHz is a whole number of bins."""
            n = round(POINT_HZ / bin_hz) if bin_hz > 0 else 0
            return n >= 1 and abs(n * bin_hz - POINT_HZ) / POINT_HZ < 5e-4

        better = rate_for_25khz_bins(rate)
        if better <= 0 or abs(better - rate) < 1.:
            return []
        try:
            bin_hz, bin_better = bin_at(rate), bin_at(better)
        except ValueError:
            return []
        if not bin_hz or on_grid(bin_hz) or not on_grid(bin_better):
            return []
        return ['At %g MS/s the points are %.3f kHz apart and do not fall on the 25 kHz channel grid. '
                'At %g MS/s they do.' % (rate / 1e6, bin_hz / 1e3, better / 1e6)]
    def unavailable(self):
        """V23: None, or the text when this kind of scan does not exist for
        the receiver of the settings."""
        if not self.get('gain_calibration'):
            return None
        try:
            p = self.other_profile()
        except ValueError:
            return None             # an unknown profile: named by device_problem
        if p is None or p.supports_gain_remeasure:
            return None
        return 'The gain step calibration is not available for the %s.' % p.name
    def engine_problem(self):
        """V23: None, or why the processing engine of the settings can not be used."""
        from wwb_scanner.scanner import dsp
        try:
            dsp.get_backend(self.processing.get('backend'))
        except ValueError as exc:
            return str(exc)
        n = self.processing.get('dsp_threads')
        if n is not None:
            w = whole_number(n)
            if w is None or not 1 <= w <= dsp.MAX_THREADS:
                return ('processing.dsp_threads must be a whole number from 1 to %d (it is %r).'
                        % (dsp.MAX_THREADS, n))
        return None
    def check(self):
        """None, or why these settings can not be scanned (text)."""
        why = self.unavailable()
        if why:
            return why
        try:
            segs = self.segments()
        except (TypeError, ValueError, OverflowError):
            return ('The frequency ranges are not usable: each needs a start and an end in MHz '
                    '(%r).' % (self.get('scan_ranges') or self.get('scan_range'),))
        for lo, hi in segs:
            if not (math.isfinite(lo) and math.isfinite(hi)):   # NaN: empty field
                return 'Start Freq and End Freq must be numbers (MHz).'
            if hi <= lo:
                return 'End Freq (%g MHz) must be above Start Freq (%g MHz).' % (hi, lo)
        why = self.out_of_range()
        if why:
            return why
        why = self.settings_problem()
        if why:
            return why
        ov = finite_number(self.sampling.get('sweep_overlap_ratio'))
        if not 0 < ov <= 1:
            return 'overlap ratio must be above 0 and at most 1'
        return None


class DeviceConfig(Config):
    META_KEYS = ('profile',)    # V23: key of the receiver profile; not stored for the RTL-SDR
    DEFAULTS = dict(
        serial_number=None,
        device_index=None,      # V22.4: used when two dongles have the same serial number
        gain=TESTED['gain'],
        freq_correction=0,
    )


class SamplingConfig(Config):
    DEFAULTS = dict(
        sample_rate=TESTED['sample_rate'],
        sweep_overlap_ratio=TESTED['sweep_overlap_ratio'],
        sweeps_per_scan=TESTED['sweeps_per_scan'],
        samples_per_sweep=TESTED['samples_per_sweep'],
        window_size=TESTED['window_size'],
        window_follows_rate=TESTED['window_follows_rate'],   # V22.10
        window_type=TESTED['window_type'],
        auto_gain=TESTED['auto_gain'],          # V17: re-measure clipped tiles with lower gain
        verify_peaks=TESTED['verify_peaks'],    # V21.2: check peaks next to strong carriers with less gain
        band_gain=TESTED['band_gain'],          # V22.7: own gain per band (scanner/gain_plan.py)
        tile_keep_ratio=None,                   # None: sample_processing.DEFAULT_TILE_KEEP_RATIO
        tile_center_gap_hz=None,                # None: sample_processing.DEFAULT_TILE_CENTER_GAP_HZ
        band_gain_step_check=None,              # V23.6 K-4: None / 'off', 'log' or 'on': the real gain step at the border of two bands (scanner/main.py)
        retune_settle_samples=None,             # V23.6 item 7: samples dropped after a retune; None: 4096 on the RTL-SDR (scanner/sample_processing.py)
    )


class ProcessingConfig(Config):
    # V23: the engine of a tile (scanner/dsp.py) and its threads; stored only when set,
    # so the settings of a scan look as before
    META_KEYS = ('backend', 'dsp_threads')
    DEFAULTS = dict(
        clean_ripple=TESTED['clean_ripple'],    # V17: remove the tile ripple (no calibration needed)
        clean_spurs=TESTED['clean_spurs'],      # V17: hide the dongle's own carriers (V20.9: k x 14.4 MHz, up to +20 dB)
        clean_images=TESTED['clean_images'],    # V20.9: replace images of strong carriers by the floor (off: only marked)
        clean_floor=TESTED['clean_floor'],      # V17: level the floor (needs a calibration)
        pipeline=True,                          # V23: process a tile while the next one is received
        export_spurs_raw=TESTED['export_spurs_raw'],   # V23.5: hidden spurs are written to the export files, the screen stays clean
        mark_overlaps=False,                    # V23.2: mark peaks that only one tile shows (off until tried on transmitters)
    )


def raw_processing():
    """Processing switches for a scan kept exactly as measured
    (calibrations, tests)."""
    return {k: False for k in ProcessingConfig.DEFAULTS}
