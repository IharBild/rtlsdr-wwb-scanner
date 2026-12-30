# Copyright (c) 2015-2023 Matthew Reid. Changed since 2026-11-01 by IharBild and contributors, see CHANGELOG.md.
# SPDX-License-Identifier: GPL-2.0-only
from wwb_scanner import events, models
from wwb_scanner.limits import MIN_FREQ_MHZ
from wwb_scanner.receivers import SamplesDropped, as_receiver, receiver_of
import bisect
import time
import threading
import numpy as np
# V21.3.1: own Welch (one batched FFT); scipy 1.16+ welch loops in Python
from wwb_scanner.scanner import psd as _psd
# V23: the engine of a tile (conversion, clipping, PSD) is chosen by name (dsp.py)
from wwb_scanner.scanner import dsp as _dsp
# V22.6: own windows (hann, blackmanharris, flattop): scipy is not needed
from wwb_scanner.scanner import windows as _windows
from wwb_scanner.scanner.windows import WINDOW_TYPES  # noqa: F401  (re-export: the tests take it here)
# V23: pure functions of the V20 - V21.2 handling of strong signals; the old names stay
# here (a test that replaces one of the constants does it in rtl_heuristics)
from wwb_scanner.scanner.rtl_heuristics import (
    classify_peak, narrow_peaks, to_db, wide_signal_mask, merge_low_gain, low_limited_bins,
    SIGNAL_OVER_FLOOR_DB, FLOOR_PERCENTILE, KNOWN_BELOW_LOW_DB, WIDE_SIGNAL_MHZ,
    WIDE_SIGNAL_DB, KNOWN_AT_FLOOR_DB, VERIFY_NARROW_HZ, VERIFY_NARROW_DB, VERIFY_STABLE_DB,
    VERIFY_REAL_TOL_DB, VERIFY_PRODUCT_MIN_DB, VERIFY_PRODUCT_FRACTION, VERIFY_SEEN_DB)
_OLD_NAMES = (
    classify_peak, narrow_peaks, to_db, wide_signal_mask, merge_low_gain, low_limited_bins,
    SIGNAL_OVER_FLOOR_DB, FLOOR_PERCENTILE, KNOWN_BELOW_LOW_DB, WIDE_SIGNAL_MHZ,
    WIDE_SIGNAL_DB, KNOWN_AT_FLOOR_DB, VERIFY_NARROW_HZ, VERIFY_NARROW_DB, VERIFY_STABLE_DB,
    VERIFY_REAL_TOL_DB, VERIFY_PRODUCT_MIN_DB, VERIFY_PRODUCT_FRACTION, VERIFY_SEEN_DB)

import logging
logger = logging.getLogger(__name__)

from wwb_scanner.core import JSONMixin
from wwb_scanner.scanner.scan_timing import ScanTiming
from wwb_scanner.scanner import watchdog as _watchdog
from wwb_scanner.scanner.pipeline import TilePipeline

_window_cache = {}
def make_window(name, size):
    """Window array for ``name``; never raises. V22.6: a window that is no
    longer offered (hamming, kaiser, ...) becomes hann (windows.resolve)."""
    key = (name, size)
    w = _window_cache.get(key)
    if w is not None:
        return w
    w = _windows.get_window(_windows.resolve(name), size)
    _window_cache[key] = w
    return w

NPERSEG = 128

# Samples thrown away after retuning (about 7 ms at 2.4 MS/s)
NUM_SAMPLES_DISCARDED = 16384
# Experiment (tools/settle_experiment.py): samples dropped after the retune of a
# scan tile; None: NUM_SAMPLES_DISCARDED. Reads after a change of the gain keep
# the full number (their settling was not measured). TODO-HW
RETUNE_SAMPLES_DISCARDED = None
# V23.6 item 7 (decision of the owner, 22.12.2026): the RTL-SDR drops this many samples after the retune of a scan tile
# (the setting ``sampling.retune_settle_samples`` changes it; the reads after a change of the gain keep
# NUM_SAMPLES_DISCARDED). Measured on one RTL-SDR Blog V4 (21.12.2026, tools/qa_v236_hw.py V4): 4096 is 8.3 % faster and
# the levels differ by 0.13 dB, within the noise between two scans. TODO-HW: one receiver and one place. Other receivers
# (Airspy Mini) keep NUM_SAMPLES_DISCARDED here and their own profile.settle_samples.
RETUNE_SETTLE_DEFAULT = 4096
# 28.12.2026 (owner): nothing below the measured 4096 (audit L-4: a shorter wait leaves old samples in the read)
RETUNE_SETTLE_RANGE = (RETUNE_SETTLE_DEFAULT, NUM_SAMPLES_DISCARDED)


def retune_discard(sampling_config=None, other=None):
    """Samples dropped after the retune of a scan tile: the experiment variable, else the setting, else
    RETUNE_SETTLE_DEFAULT (the RTL-SDR: ``other`` is None) or NUM_SAMPLES_DISCARDED. A setting out of
    RETUNE_SETTLE_RANGE (or not a whole number) is ignored and says so."""
    if RETUNE_SAMPLES_DISCARDED:
        return RETUNE_SAMPLES_DISCARDED
    default = RETUNE_SETTLE_DEFAULT if other is None else NUM_SAMPLES_DISCARDED
    get = getattr(sampling_config, 'get', None)
    value = get('retune_settle_samples') if get else None
    if value is None:
        return default
    lo, hi = RETUNE_SETTLE_RANGE
    if isinstance(value, int) and not isinstance(value, bool) and lo <= value <= hi:
        return value
    if value not in _bad_settle_seen:
        _bad_settle_seen.add(value)
        logger.warning('sampling.retune_settle_samples = %r ignored (a whole number from %d to %d): %d is used',
                       value, lo, hi, default)
    return default


_bad_settle_seen = set()

# Fraction of the sample rate on each side of the centre that is kept
# (0.39 -> about +-0.94 MHz of 2.4 MHz). RTL-SDR tile edges roll off by ~3 dB.
DEFAULT_TILE_KEEP_RATIO = 0.39
# Bins closer than this to the centre are dropped (RTL DC spike), in Hz.
DEFAULT_TILE_CENTER_GAP_HZ = 30000.


# V23.5 (expert review DSP-4): half width of the main lobe of the windows in bins (null to null / 2). The
# cut around the DC spike is 0.8 x bin x (half width - 0.5): exactly 30 kHz for hann at 25 kHz bins (the
# value of all earlier versions), 70 kHz for blackmanharris, 90 kHz for flattop. It is never below 30 kHz.
# TODO-HW: the level of the DC spike of the V4 is not measured; the factor 0.8 is the one that gives 30 kHz
# for the default, not a measured value.
MAIN_LOBE_HALF_BINS = {'hann': 2., 'blackmanharris': 4., 'flattop': 5.}
CENTER_GAP_PER_BIN = 0.8


def auto_center_gap(sampling_config):
    """The cut around the DC spike (Hz) for the window of the settings; DEFAULT_TILE_CENTER_GAP_HZ when the
    window cannot be read from them."""
    get = getattr(sampling_config, 'get', None)
    if get is None:
        return DEFAULT_TILE_CENTER_GAP_HZ
    try:
        from wwb_scanner.scanner import config as _cfg
        rate = _cfg.finite_number(get('sample_rate'))
        size = _cfg.whole_number(get('window_size'))
        if rate is None or rate <= 0:
            return DEFAULT_TILE_CENTER_GAP_HZ
        if size is None:
            window = _cfg.window_size_for(rate)
        else:
            follows = get('window_follows_rate')
            window = _cfg.effective_window(size, rate, True if follows is None else bool(follows))
        if window < 1:
            return DEFAULT_TILE_CENTER_GAP_HZ
        lobe = MAIN_LOBE_HALF_BINS[_windows.resolve(get('window_type'))]
        gap = CENTER_GAP_PER_BIN * (rate / window) * (lobe - 0.5)
    except (TypeError, ValueError, KeyError, ZeroDivisionError):
        return DEFAULT_TILE_CENTER_GAP_HZ
    return max(DEFAULT_TILE_CENTER_GAP_HZ, round(gap, 3))


def tile_keep(sampling_config, profile=None):
    """(keep ratio, centre gap Hz) of the tiles: the settings, or the
    defaults above when they are not set (V22.0: one place for both the
    tile step and the bins kept). V23: ``profile`` of a receiver other than
    the RTL-SDR - half of its usable bandwidth is kept by default."""
    get = getattr(sampling_config, 'get', None)
    half = get('tile_keep_ratio') if get else None
    gap = get('tile_center_gap_hz') if get else None
    usual = DEFAULT_TILE_KEEP_RATIO if profile is None else profile.usable_bandwidth_ratio / 2
    # -1: nothing is left out at the centre, not even the bin of the tuning frequency
    usual_gap = ((auto_center_gap(sampling_config) if profile is None else DEFAULT_TILE_CENTER_GAP_HZ)
                 if profile is None or profile.has_dc_spike else -1.0)
    return (usual if half is None else float(half),
            usual_gap if gap is None else float(gap))

def other_profile(scanner):
    """V23: ScanConfig.other_profile of a scanner; None without settings."""
    fn = getattr(getattr(scanner, 'config', None), 'other_profile', None)
    return None if fn is None else fn()

def and_more(items, shown):
    """'a, b and 3 more': the first ``shown`` of a list (one template, so that the window can translate it)."""
    text = ', '.join(items[:shown])
    return '%s and %d more' % (text, len(items) - shown) if len(items) > shown else text


def can_remeasure(scanner):
    """V23: True when a clipped tile can be read again with less gain (and
    with it the neighbour tiles, the peak check, image removal and the gain
    per band). So far only the RTL-SDR (DeviceProfile.supports_gain_remeasure)."""
    p = other_profile(scanner)
    return p is None or p.supports_gain_remeasure

def reads_past_tuner(scanner, freq_hz):
    """True when the dongle of ``scanner`` reads ``freq_hz`` in direct sampling (models.direct_sampling)."""
    model = getattr(getattr(scanner, 'sdr_wrapper', None), 'model', None)
    return models.direct_sampling(model, freq_hz)


def gain_levels(scanner):
    """{gain index: dB} for a receiver whose gain is an index (Airspy); None for a gain
    given in dB (the RTL-SDR); {} when there is no table for the index."""
    p = other_profile(scanner)
    if p is None or p.gain_model != 'airspy_index':
        return None
    from wwb_scanner.scanner import gain_profile
    return gain_profile.airspy_levels()

def gain_db(g, levels):
    """The gain value ``g`` in dB (``levels``: gain_levels), None when the table has not it."""
    if levels is None:
        return float(g)
    if abs(float(g) - round(float(g))) > 1e-6:
        return None
    return levels.get(int(round(float(g))))

def can_reread(scanner):
    """True when one tile can be read again with less gain: a clipped tile and the peak
    check. More than that (neighbour tiles, images, gain per band) asks can_remeasure."""
    p = other_profile(scanner)
    if p is None or p.supports_gain_remeasure:
        return True
    return p.rereads_clipped and bool(gain_levels(scanner))

def sort_psd(f, Pxx):
    return np.fft.fftshift(f), np.fft.fftshift(Pxx)

# ADC overload (V16): share of samples at the 8-bit limit (0 or 255 ->
# +-1.0 after the scaling of librtlsdr.to_complex). From ~0.1 % on, clipping makes false
# peaks (intermodulation, harmonics) all over the tile.
CLIP_LEVEL = 0.995
OVERLOAD_RATIO = 1e-3


def clip_ratio(iq, level=None):
    """Share of the samples with I or Q at ``level`` (full scale 1.0) or
    above; ``level`` None: CLIP_LEVEL, the one of the RTL-SDR."""
    a = np.asarray(iq)
    if a.size == 0:
        return 0.
    if level is None:
        level = CLIP_LEVEL
    clipped = (np.abs(a.real) >= level) | (np.abs(a.imag) >= level)
    return float(np.count_nonzero(clipped)) / a.size


# V23.5 (expert review DSP-9): headroom of the input. Clipping of the output samples is the only overload the
# scan saw; an input at 70-99 % of full scale does not clip, but the ADC and the mixer make products there.
# Per tile: RMS in dBFS and the share of samples with I or Q above HEADROOM_LEVEL of full scale. A note, no
# change of the levels. TODO-HW: the share (1 %) is a first guess, it is not measured with a real transmitter.
HEADROOM_LEVEL = 0.7
HEADROOM_RATIO = 0.01


def headroom(iq, level=None):
    """(RMS of the tile in dBFS or None, share of the samples with I or Q at ``level`` of full scale (default
    HEADROOM_LEVEL) or above)."""
    a = np.asarray(iq)
    if a.size == 0:
        return None, 0.
    if level is None:
        level = HEADROOM_LEVEL
    power = float(np.mean(a.real.astype(np.float64) ** 2 + a.imag.astype(np.float64) ** 2))
    rms = 10. * np.log10(power) if power > 0 else None
    high = (np.abs(a.real) >= level) | (np.abs(a.imag) >= level)
    return rms, float(np.count_nonzero(high)) / a.size


def dead_buffer(iq):
    """V22.14 (audit AUD23-03 / DSPC-02): True when every sample is the same
    (all bytes 127, all 0 ...): the dongle sent no signal. Taken as a tile it
    gave levels of -140 or -420 dBFS/Hz ("free"), or a false overload."""
    a = np.asarray(iq)
    if a.size < 2:
        return True
    return bool(np.all(a == a.flat[0]))


class SdrTimeout(Exception):
    """The dongle did not answer in time (a USB call that never returns)."""

_STUCK = []      # V18.1: helper threads still inside a USB call that never returned


def stuck_usb_calls():
    """V18.1 (audit 1.2): how many USB calls of earlier scans still hang."""
    _STUCK[:] = [t for t in _STUCK if t.is_alive()]
    return len(_STUCK)


def run_with_timeout(func, timeout, *args):
    """Call ``func`` in a helper thread. If it does not return within
    ``timeout`` seconds raise SdrTimeout, so the scan can stop instead of
    freezing the program. (A stuck USB call itself cannot be killed.)
    V22.8: every call tells the watchdog (watchdog.py) when it starts and ends."""
    box = {}
    def target():
        try:
            box['result'] = func(*args)
        except BaseException as exc:
            box['exc'] = exc
    _watchdog.beat()
    t = threading.Thread(target=target, daemon=True, name='wwb-usb-call')
    t.start()
    t.join(timeout)
    _watchdog.beat()
    if t.is_alive():
        _STUCK.append(t)
        raise SdrTimeout('no answer from the dongle in %s s' % timeout)
    if 'exc' in box:
        raise box['exc']
    return box.get('result')


def timing_report_path(scanner):
    """V22.8: the time report of a scan goes next to the history the scan is
    saved to (its folder); None (the data folder of the process) for the
    default history or a scan that is not saved. Before V22.8 a scan with
    a history somewhere else still wrote into the real data folder."""
    import os
    h = getattr(scanner, 'history', None)
    if h is None:
        return None
    try:
        if h == 'default':
            from wwb_scanner.utils.dbstore import db_store as h
        d = os.path.dirname(str(h.scan_db_path))
        if d and not os.path.isdir(d):
            os.makedirs(d, exist_ok=True)
        return os.path.join(d, 'wwb_scan_timing.txt')
    except Exception:
        return None


def set_gain_back(coll, rx, g0, after, stop=True):
    """V22.8 (external audit B2): set the gain of the scan back after a
    reading with less gain. Before V22.8 a failure was only written to the
    log: the next tiles were then measured with the low gain and came out
    lower, with nothing to show it. Now it is an error of the scan: with
    ``stop`` the scan ends (what was measured before is kept) and the reason
    is in the status line. Never on a closed handle (V20.4). Returns True
    when the gain is back."""
    if not getattr(rx, 'is_open', True):
        return False           # a new handle (reopen) gets the gain of the scan when it opens
    if stuck_usb_calls():
        return False           # never another call on a handle that hangs (the scan stops already)
    try:
        run_with_timeout(setattr, TUNE_TIMEOUT, rx, 'gain', g0)
        return True
    except Exception as exc:
        text = ('the gain could not be set back to %s dB after %s (%s): the rest of the scan '
                'would be measured with the wrong gain' % (g0, after, exc))
        if coll is not None:
            coll.gain_lost = text
            if stop:
                coll.aborted = True
                coll.abort_reason = text
        logger.error('Scan stopped: %s; the part measured before is kept' % text if stop else
                     'Peak check: %s' % text, exc_info=not isinstance(exc, SdrTimeout))
        return False

# V17: a clipped tile is read again with lower gain (these steps down, until
# it is no longer clipped) and scaled back by the gain difference. Such a
# tile counts in the merge only where no normal tile has the point.
AUTO_GAIN_DROPS_DB = (6., 12., 20., 30.)
REMEASURED_WEIGHT = 0.01

# V20 (user's series 08.11.2026: mic 632.925 MHz next to the antenna, gain
# 0/7/21/33.8/49.6 dB):
# - after the steps above the gain goes down to the lowest value of the
#   table; if every step still clips, the least clipped reading is used;
# - tiles up to NEIGHBOUR_HZ from such a strong carrier are read again with
#   the same low gain: the dongle's internal ADC clips there too, but the
#   8 output bits do not show it (false peaks at 631.4 / 634.5 MHz);
# - a tile with a low-gain reading is merged point by point: where the
#   low-gain reading shows a signal (more than SIGNAL_OVER_FLOOR_DB above
#   its own floor) its level is used; elsewhere the lower of the two
#   readings (the plateau of the low gain and the false peaks of the
#   normal gain both go away), but not lower than the usual floor of the
#   scan; a normal reading that the carrier made deaf (all of it below the
#   usual floor) is raised by that loss first, up to DESENSE_MAX_DB;
# - a point that only knows "not above the low-gain floor" counts in the
#   spectrum only where no other tile has a real measurement (weight 0.01);
# - the status line says which band lost sensitivity and by how much.
# Tested on the simulator with a wide-band ADC model (tests/sim.py WideAdc)
# against a scan of the same air without the mic (tests/test_v20.py).
AUTO_GAIN_TO_MIN = True
NEIGHBOUR_HZ = 4e6
# at most this share of all tiles is read again as neighbours (a scan
# full of strong carriers must not take twice as long)
MAX_NEIGHBOUR_SHARE = 0.25
# a normal reading this many dB (or more) below the usual floor: the
# dongle was made deaf by the strong carrier, the loss is added back
DESENSE_MIN_DB = 3.
# ... but not more than this: deafer than that, the normal reading is not used
DESENSE_MAX_DB = 30.
# sensitivity loss reported as a warning from this many dB
LOSS_WARN_DB = 10.

# V20.1 (user's log 08.11.2026 22:00, 49.6 dB, mic 632.925 MHz):
# - one gain per carrier zone: some clipped tiles stopped at -6 dB (their
#   8 output bits no longer clipped, the internal ADC still did) and gave
#   products of +30...+46 dB (632.300 / 631.65 / 631.05). Every tile of the
#   zone, clipped or not, is now read with the gain the zone needs;
# - the carrier of a zone is its strongest level (was: nearest product);
# - at least MIN_NEIGHBOUR_TILES tiles are read again (was: 13 of 55);
# - a "signal" seen by the low-gain reading of one tile only, while another
#   tile shows the same frequency PRODUCT_DB lower, is a product of that tile;
# - the low-gain floor of a tile is that of its zone, so a wide signal
#   (DVB-T) is a signal and not "lost sensitivity";
# - the dongle goes deaf up to ~9 MHz from the mic (49.6 dB: 635.4-642 MHz
#   6-9 dB below the floor): normal tiles up to DESENSE_HZ are checked
#   against the floor of the scan and raised by the loss;
# - images of the carrier at +-fs (aliases, 630.525 / 635.325) and at
#   +-28.8 MHz (crystal, 661.725) are seen by every tile there; they are
#   replaced by the floor around them and named in the status line.
MIN_NEIGHBOUR_TILES = 30
PRODUCT_DB = 10.
PRODUCT_WEIGHT = 1e-3
# V23.2 (plan 4.3): a peak one tile shows and every other tile that covers the same frequency
# shows this much lower is marked as a probable artefact of that tile (mixer image, LO spur)
OVERLAP_DB = 10.
OVERLAP_PEAK_BINS = 2          # the peak is the highest of +-2 bins of its own tile
DESENSE_HZ = 10e6
XTAL_HZ = 28.8e6
# V23.2 (owner's decision 07.12.2026): the leak of the upconverter's oscillator sits at 0 MHz.
# A tile that holds it clips on its own (up to 72 % of the samples, 50 ohm terminator): it is not
# measured again with less gain - the floor calibration does not know such a reading, so the
# floor levelling made a 6-10 dB hump of it - and it is named apart from the real overloads.
LO_LEAK_HZ = 0.
IMAGE_HALF_HZ = 150e3
IMAGE_OVER_DB = 6.

# V20.2 (user's series 08.11.2026 23:34, V20.1 on the dongle):
# - where no tile has a real measurement (only "not above the floor of the
#   low-gain reading") the plateau of that reading is shown, flat, instead
#   of the spikes of a clipped normal reading (631.05 MHz +31 dB at 49.6 dB:
#   not a signal, only "unknown up to the plateau"); such bands are drawn
#   shaded on the graph with the dB lost;
# - "lost sensitivity" only where the level is not above the plateau of
#   its zone (dips of a DVB-T multiplex are signal, not loss);
# - images at +-fs / +-28.8 MHz also of strong narrow carriers that did not
#   clip (635.325 MHz +12 dB at 0 dB gain), if their level fits the
#   dongle's image rejection (alias -36...-52 dBc, crystal -60...-80 dBc).
# V20.9 (audit A2, user's decision 11.11.2026): an image is only marked on
# the graph and named in the status line; it stays in the scan and in the
# exported files. A real signal 2.4 MHz from a strong carrier and 36-52 dB
# below it (a far microphone next to a near one) looks exactly like an
# image and was erased. processing.clean_images=True (Scan settings >
# "Hide images of strong signals") replaces them by the floor as before.
STRONG_CARRIER_DB = 45.
ALIAS_DBC = (-52., -36.)       # user's V4: -44 dBc at every gain
XTAL_DBC = (-80., -60.)        # user's V4: -70 dBc
PLATEAU_MARGIN_DB = 6.
# V20.4: tiles clipped even at the lowest gain are "not measurable".
# V20.7.3: when (almost) every tile clips even at the lowest gain it is not an
# antenna signal but the dongle or what is plugged into it (10.11: 2241 of
# 2241 tiles 30-1766 MHz at 0 dB, 20 % of samples clipped)
EVERYWHERE_SHARE = 0.8
EVERYWHERE_TEXT = ('THE RESULT IS NOT VALID: %d of %d tiles clip even at the lowest gain - the dongle input '
                   'is overloaded everywhere. Unplug the dongle and plug it in again (no hub), check what '
                   'is connected to the antenna input, then scan again')

# V21.2: second-gain check of narrow peaks next to strong carriers. Two
# strong carriers make products in the tuner itself (LNA / mixer) even when
# the ADC does not clip (2 f1 - f2, 2 f2 - f1). Such a product follows the
# gain more steeply than a real signal: with VERIFY_DROP_DB less gain and the
# reading scaled back by the real gain difference, a real signal stays where
# it was, a third-order product falls by about twice the drop. A peak that
# falls at least VERIFY_PRODUCT_FRACTION x the drop (and VERIFY_PRODUCT_MIN_DB)
# in two readings with less gain, while two readings with the normal gain
# (the scan and one more) agree within VERIFY_STABLE_DB, is a product of the
# dongle: it is marked on the graph and named in the status line. It is NOT
# removed from the scan or the files (as images, audit A2).
VERIFY_DROP_DB = 10.          # nominal gain drop of the check readings
VERIFY_MIN_DROP_DB = 6.       # less available below the scan gain: no check
VERIFY_SOURCE_DB = 30.        # narrow carrier this far above the floor: may make products
VERIFY_CAND_DB = 10.          # narrow peak this far above the floor is checked ...
VERIFY_BELOW_SOURCE_DB = 6.   # ... if at least this much weaker than the 2nd strongest carrier
# V22.8 (external audit B5): how many tiles are read again is set by time,
# not by a fixed 30 tiles (a full 31-1766 MHz scan left 60 peaks unchecked):
# the check may take VERIFY_BUDGET_SHARE of the time the scan took, at
# least VERIFY_MIN_BUDGET_S and at most VERIFY_MAX_BUDGET_S. A tile of the
# check is 3 readings, each as long as a tile of the scan.
VERIFY_BUDGET_SHARE = 0.15
VERIFY_MIN_BUDGET_S = 10.
VERIFY_MAX_BUDGET_S = 60.
VERIFY_MAX_TILES = 400        # upper limit whatever the time
VERIFY_MIN_TILES = 6
# V22.15: a tile whose low readings still clip is read again (both low
# readings) with this much less gain than the scan, step by step, until it
# no longer clips. Only such tiles: a deeper drop raises the floor of the
# low reading (scaled back) and weak peaks could no longer be told.
VERIFY_DEEPER_DB = (20., 30.)





MAX_TILE_ERRORS = 5
TUNE_TIMEOUT = 30.
READ_TIMEOUT = 40.
# V20.4: one tile normally takes 0.1 s (up to ~1 s with auto gain). A USB that
# answers every call just under READ_TIMEOUT kept one tile 458 s on the PC.
TILE_BUDGET_S = 15.
# V20.4: after a USB error the dongle is opened again (once per scan), with
# up to REOPEN_WAIT_S for it to come back; a new scan also waits that long.
REOPEN_WAIT_S = 10.
REOPEN_PAUSE_S = 1.
MAX_REOPENS = 1
# V23: the Airspy opens again in about 1 s; its stream stopped twice on the PC in one
# afternoon (cause not found), so one such stop per scan is not the limit there
MAX_REOPENS_OTHER = 3
# 17.12.2026: four stops in one scan ended it with "unplug and replug" though every next tile
# read well. For the Airspy the limit counts the stops in a row (no tile measured between).

class SampleSet(JSONMixin):
    clip_ratio = 0.
    rms_dbfs = None             # V23.5 (DSP-9): RMS of the tile and the share of samples above 0.7 FS
    high_ratio = 0.
    clip_ratio_first = None     # V17: before the re-measurement with lower gain
    gain_drop = 0.              # V17: dB the gain was lowered for this tile (V20.5: real)
    reread = False              # V23: the tile needed a second reading
    nominal_drop = 0.           # V20.5: the same, nominal (for messages)
    raw_normal = None           # V20: samples of the normal-gain reading (until processed)
    powers_normal = None        # V20: PSD with the normal gain (kept bins)
    powers_low = None           # V20: PSD with the low gain, scaled back
    low_gain = None             # V20: gain of the low-gain reading, dB
    low_floor_db = None         # V20: floor of the low-gain reading (20th percentile)
    carrier_hz = None           # V20: strongest signal of a clipped tile
    neighbour = False           # V20: read again because a strong carrier is near
    clip_ratio_low = None       # V20: clipping of the low-gain reading of a neighbour
    floor_ref = None            # V20: usual floor at the bins of this tile (linear)
    bin_weight = None           # V20: weight of every bin in the spectrum merge
    signal_mask = None          # V20: bins with a signal in the low-gain reading
    desense_db = 0.             # V20: normal reading this much below the usual floor
    carrier_db = None           # V20.1: level of carrier_hz (low gain, scaled back)
    lo_leak_kept = False        # V23.2: clipped by the leak of the oscillator, not measured again
    zone_reread = False         # V20.1: clipped tile read again with the gain of its zone
    product_bins = None         # V20.1: bins found to be a product of this tile
    powers_orig = None          # V20.1: powers before the deafness was added back
    tile_t0 = None              # V20.4: when reading this tile started (TILE_BUDGET_S)
    __slots__ = ('scanner', 'center_frequency', 'raw', 'complete',
                 '_frequencies', 'powers', 'collection')
    _serialize_attrs = ('center_frequency', '_frequencies', 'powers')
    def __init__(self, **kwargs):
        for key in self.__slots__:
            if key == '_frequencies':
                key = 'frequencies'
            setattr(self, key, kwargs.get(key))
        self.complete = threading.Event()
        if self.scanner is None and self.collection is not None:
            self.scanner = self.collection.scanner
    @property
    def frequencies(self):
        f = getattr(self, '_frequencies', None)
        if f is None:
            f = self._frequencies= self.calc_expected_freqs()
        return f
    @frequencies.setter
    def frequencies(self, value):
        self._frequencies = value
    def _tile_shape(self):
        shape = getattr(self.scanner, 'tile_shape', None)
        if shape is None:
            return self.scanner.sweeps_per_scan, self.scanner.samples_per_sweep
        return shape()
    @property
    def sweeps_per_scan(self):
        return self._tile_shape()[0]
    @property
    def samples_per_sweep(self):
        return self._tile_shape()[1]
    @property
    def window_size(self):
        return getattr(self.scanner, 'window_size', NPERSEG)
    def _tick(self, stage):
        _watchdog.beat()                # V22.8: the scan moves
        collection = self.collection
        timing = getattr(collection, 'timing', None)
        if timing is not None:
            timing.tick(self.center_frequency, stage)
    def device_closed(self, rx):
        """RtlSdr closes the device after any library error. Another call
        on a closed device uses a freed handle (can crash the program), so
        this tile stops. V20.4: the dongle is opened again (a new handle) and
        the scan goes on; the tile is read again at the end. Only when that
        fails does the scan stop."""
        rx = as_receiver(rx)     # V22.3: a raw RtlSdr object is accepted too
        if getattr(rx, 'is_open', True):
            return False
        coll = self.collection
        reopen = getattr(coll, 'reopen_dongle', None)
        if reopen is not None and reopen():
            logger.error('the dongle was closed after an error at %.3f MHz; opened again, '
                         'the scan goes on', self.center_frequency / 1e6)
            return True
        logger.error('the dongle was closed after an error, stopping the scan')
        self.abort_scan()
        return True

    def check_budget(self):
        """V20.4: raise SdrTimeout when this tile has taken TILE_BUDGET_S."""
        t0 = self.tile_t0
        if t0 is None:
            return
        el = time.monotonic() - t0
        if el > TILE_BUDGET_S:
            raise SdrTimeout('the dongle needed %.0f s for one tile (normally 0.1 s): USB problem '
                             'or the computer went to sleep' % el)

    def abort_scan(self):
        coll = self.collection
        if coll is not None:
            coll.aborted = True

    def tune(self, rx, freq):
        """Set the centre frequency. A tuner that cannot lock must not
        kill the whole scan: retry once, then give up on this tile."""
        rx = as_receiver(rx)     # V22.3: a raw RtlSdr object is accepted too
        if not getattr(rx, 'is_open', True):
            # V20.4: closed by an error in the last tile: never call it again
            self.device_closed(rx)
            return False
        for attempt in range(2):
            try:
                run_with_timeout(rx.tune, TUNE_TIMEOUT, freq)
                # scan edition DLL: the stock library says "OK" even when
                # the tuner PLL did not lock; such a tile would be garbage
                if rx.tuner_locked() is False:
                    # V21.1: a warning (status line, log); the tile that stays
                    # without data is reported at the end of the scan
                    logger.warning('PLL not locked at %s Hz (attempt %d)', freq, attempt + 1)
                    continue
                return True
            except SdrTimeout as exc:
                logger.error('set_center_freq(%s): %s', freq, exc)
                self.abort_scan()
                return False
            except Exception as exc:
                # V21.1: a warning, not an error. When the dongle is pulled out
                # this raw text opened the "Problem" dialog before the message
                # that says what to do ("the dongle stopped answering ...").
                logger.warning('set_center_freq(%s) failed (attempt %d): %s',
                               freq, attempt + 1, exc)
                if self.device_closed(rx):
                    return False
        return False

    def read_samples(self):
        self._tick('start')
        self.tile_t0 = time.monotonic()
        scanner = self.scanner
        freq = self.center_frequency
        sweeps_per_scan, samples_per_sweep = self.sweeps_per_scan, self.samples_per_sweep
        rx = receiver_of(scanner)
        if not self.tune(rx, freq):
            self._tick('tuned')
            self.raw = None
            self.complete.set()
            self._tick('returned')
            return
        self._tick('tuned')
        self.raw = np.zeros((sweeps_per_scan, samples_per_sweep), 'complex')
        self.powers = np.zeros((sweeps_per_scan, samples_per_sweep), 'float64')
        self.read_samples_sync(rx, sweeps_per_scan * samples_per_sweep)
        self._tick('returned')
    def read_samples_sync(self, rx, num_samples):
        """One blocking read per tile. Starting and cancelling the async
        reader for every tile cost more time than the reading itself, and
        a cancel that never completes was one source of hangs."""
        rx = as_receiver(rx)     # V22.3: a raw RtlSdr object is accepted too
        if hasattr(rx, 'sample_dtype'):   # V23: a receiver that can hand out single precision
            rx.sample_dtype = _dsp.backend_of(self.scanner).sample_dtype
        num_samples = int(-(-num_samples // 512) * 512)   # multiple of 512
        iq = None
        self.reread = False
        for attempt in range(2):
            self.reread = attempt > 0
            try:
                # old data from before retuning
                run_with_timeout(rx.read, READ_TIMEOUT,
                                 retune_discard(getattr(self.scanner, 'sampling_config', None),
                                                other_profile(self.scanner)))
                iq = run_with_timeout(rx.read, READ_TIMEOUT, num_samples)
                self.check_budget()
                if dead_buffer(iq):
                    logger.warning('read at %s Hz: all samples are the same, no signal from the '
                                   'dongle (attempt %d)', self.center_frequency, attempt + 1)
                    iq = None
                    continue
                break
            except SdrTimeout as exc:
                logger.error('read at %s Hz: %s', self.center_frequency, exc)
                self.abort_scan()
                break
            except SamplesDropped as exc:
                # V23: like a PLL that did not lock: tried again, else the tile stays
                # without data and is read again after the others
                logger.warning('read at %s Hz: %s (attempt %d)',
                               self.center_frequency, exc, attempt + 1)
                iq = None
                continue
            except Exception:
                logger.exception('read failed at %s Hz (attempt %s)', self.center_frequency, attempt + 1)
                if self.device_closed(rx):
                    break
        if iq is None:
            self.raw = None
            self.complete.set()
            return
        sweeps, per_sweep = self.raw.shape
        other = other_profile(self.scanner)     # V23: None for the RTL-SDR
        engine = _dsp.backend_of(self.scanner)
        self.clip_ratio = self._clip_share(iq)
        self.raw_normal = None
        try:        # V23.5 (DSP-9): headroom at the gain of the scan, before a re-reading with less gain
            self.rms_dbfs, self.high_ratio = headroom(
                iq, HEADROOM_LEVEL * (other.clip_level if other is not None else 1.))
        except (TypeError, ValueError):
            self.rms_dbfs, self.high_ratio = None, 0.
        if self.clip_ratio >= OVERLOAD_RATIO and self._auto_gain_enabled():
            if self._holds_lo_leak():
                self.lo_leak_kept = True          # V23.2: named apart in the report
        if (self.clip_ratio >= OVERLOAD_RATIO and self._auto_gain_enabled()
                and not self.lo_leak_kept and not self.direct_sampling):
            normal = iq
            iq = self.remeasure_lower_gain(rx, num_samples, iq)
            if iq is not normal:
                # V20: both readings go into the tile (merge_low_gain)
                self.raw_normal = engine.iq_to_complex(normal[:sweeps * per_sweep])
        self.raw = engine.iq_to_complex(iq[:sweeps * per_sweep]).reshape(sweeps, per_sweep)
        dispatch = getattr(self.collection, 'dispatch', None)
        if dispatch is None:
            self.process_samples()
        else:
            dispatch(self)
    def _clip_share(self, x):
        """Share of the samples at the limit of this receiver."""
        engine = _dsp.backend_of(self.scanner)
        other = other_profile(self.scanner)
        return engine.clip_ratio(x) if other is None else engine.clip_ratio(x, other.clip_level)

    @property
    def direct_sampling(self):
        """The tile is read past the tuner: a gain step does not change what is received."""
        return reads_past_tuner(self.scanner, self.center_frequency)

    @property
    def overload(self):
        """V23: the tile clipped and can not be read again with less gain (the
        receiver, or direct sampling): its levels are kept as measured and may be wrong."""
        return self.clip_ratio >= OVERLOAD_RATIO and (not can_remeasure(self.scanner) or self.direct_sampling)
    def _holds_lo_leak(self):
        """V23.2: True when 0 MHz (the leak of the upconverter's oscillator) is in the kept
        part of this tile."""
        coll = getattr(self, 'collection', None)
        try:
            half = coll._keep_ratio() * coll._sample_rate()
        except Exception:
            half = 2.4e6 * DEFAULT_TILE_KEEP_RATIO        # no collection (a bare tile)
        return abs(self.center_frequency - LO_LEAK_HZ) <= half

    def _auto_gain_enabled(self):
        if not can_reread(self.scanner):
            return False
        try:
            return bool(self.scanner.sampling_config.get('auto_gain'))
        except Exception:
            return False
    def remeasure_lower_gain(self, rx, num_samples, iq):
        """The ADC clipped: read the tile again with lower gain and scale the
        samples back by the gain difference, so levels stay comparable.
        The gain is always set back. Returns the samples to use."""
        rx = as_receiver(rx)     # V22.3: a raw RtlSdr object is accepted too
        scanner = self.scanner
        try:
            g0 = float(rx.gain)
        except Exception:
            g0 = float(scanner.gain or 0.)
        gains = None
        try:
            gains = sorted(float(g) for g in scanner.gains)
        except Exception:
            pass
        if not gains:
            return iq
        levels = gain_levels(self.scanner)
        if levels is None:
            candidates = self.lower_gain_steps(g0, gains)
        else:       # an index: the steps are chosen in dB
            by_db = {gain_db(g, levels): g for g in gains if gain_db(g, levels) is not None}
            d0 = gain_db(g0, levels)
            if d0 is None:
                return iq       # no measured step down from this gain
            candidates = [by_db[d] for d in self.lower_gain_steps(d0, sorted(by_db))]
        first = self.clip_ratio
        best = None
        tried = []
        try:
            for g in candidates:
                if best is not None and g >= best[1]:
                    continue
                run_with_timeout(setattr, TUNE_TIMEOUT, rx, 'gain', g)
                try:
                    g_set = float(rx.gain)
                except Exception:
                    g_set = g
                run_with_timeout(rx.read, READ_TIMEOUT, NUM_SAMPLES_DISCARDED)
                x = run_with_timeout(rx.read, READ_TIMEOUT, num_samples)
                self.check_budget()
                if dead_buffer(x):
                    continue
                cr = self._clip_share(x)
                tried.append((x, g_set, cr))
                best = (x, g_set, cr)
                if cr < OVERLOAD_RATIO:
                    break
            if best is not None and best[2] >= OVERLOAD_RATIO and tried:
                # V20: still clipped even at the lowest gain - the least
                # clipped reading (the higher gain of equal ones)
                best = min(tried, key=lambda t: (t[2], -t[1]))
        except SdrTimeout as exc:
            logger.error('auto gain at %s Hz: %s', self.center_frequency, exc)
            self.abort_scan()
        except Exception:
            logger.exception('auto gain at %s Hz failed, clipped tile kept', self.center_frequency)
        finally:
            # V22.8 (audit B2): a gain that does not come back stops the scan
            set_gain_back(self.collection, rx, g0,
                          'the auto gain at %.3f MHz' % (self.center_frequency / 1e6))
        if best is None:
            return iq
        x, g_set, cr = best
        self.clip_ratio_first = first
        self.clip_ratio = cr
        self.gain_drop = self.real_drop(g0, g_set)
        self.nominal_drop = g0 - g_set if levels is None else self.gain_drop
        self.low_gain = g_set
        return np.asarray(x) * (10. ** (self.gain_drop / 20.))

    def real_drop(self, g_hi, g_lo):
        """V20.5: real gain difference at this tile (gain step table of
        Scan settings > Calibrate gain steps), nominal without a table.
        Airspy: from the step table of the gain index."""
        levels = gain_levels(self.scanner)
        if levels is not None:
            a, b = gain_db(g_hi, levels), gain_db(g_lo, levels)
            if a is None or b is None:      # never a difference of indices as dB
                raise ValueError('no measured gain step between %s and %s' % (g_hi, g_lo))
            return a - b
        try:
            from wwb_scanner.scanner import gain_cal
            d = gain_cal.real_drop(g_hi, g_lo, self.center_frequency,
                                   sample_rate=self.scanner.sample_rate)
            return d if d > 0 else float(g_hi) - float(g_lo)
        except Exception:
            logger.exception('gain step table')
            return float(g_hi) - float(g_lo)

    def read_low_gain(self, rx, g_low, g0):
        """V20: this tile is near a strong carrier: read it again with the
        gain ``g_low`` (the caller has set it) and merge the reading with
        the normal one of the scan. V20.1: also a clipped tile whose own
        low-gain reading was made with more gain than its zone needs.
        The spectrum is rebuilt by the caller."""
        rx = as_receiver(rx)     # V22.3: a raw RtlSdr object is accepted too
        if self.powers is None:
            return False
        was_low = self.powers_low is not None
        normal = self.powers_normal if was_low else self.powers
        if normal is None:
            return False
        self.tile_t0 = time.monotonic()
        if not self.tune(rx, self.center_frequency):
            return False
        sweeps, per_sweep = self.sweeps_per_scan, self.samples_per_sweep
        n = int(-(-(sweeps * per_sweep) // 512) * 512)
        run_with_timeout(rx.read, READ_TIMEOUT, NUM_SAMPLES_DISCARDED)
        x = run_with_timeout(rx.read, READ_TIMEOUT, n)
        self.check_budget()
        if x is None or dead_buffer(x):
            return False
        engine = _dsp.backend_of(self.scanner)
        cr = self._clip_share(x)
        drop = self.real_drop(g0, g_low)        # V20.5 (nominal without a table)
        self.nominal_drop = float(g0) - float(g_low)
        x = engine.iq_to_complex(x[:sweeps * per_sweep]) * (10. ** (drop / 20.))
        offs, Pfull, keep = self.tile_psd(x)
        P = Pfull[keep]
        if P.shape != np.shape(normal):
            return False
        self.powers = self.merge_readings(normal, P)
        self.gain_drop = drop
        self.low_gain = float(g_low)
        if was_low:
            self.zone_reread = True
            self.clip_ratio = cr
            self._find_carrier(offs, Pfull)
        else:
            self.clip_ratio_low = cr
            self.neighbour = True
        return True

    def read_check(self, rx):
        """V21.2: one more reading of this tile with the gain that is set
        now, for the second-gain check of its peaks. Linear PSD of the kept
        bins (not scaled), or None (tuning failed, clipped, other shape)."""
        rx = as_receiver(rx)     # V22.3: a raw RtlSdr object is accepted too
        if self.powers is None:
            return None
        self.tile_t0 = time.monotonic()
        self.check_clipped = False          # V22.15: why a check reading is None
        if not self.tune(rx, self.center_frequency):
            return None
        sweeps, per_sweep = self.sweeps_per_scan, self.samples_per_sweep
        n = int(-(-(sweeps * per_sweep) // 512) * 512)
        run_with_timeout(rx.read, READ_TIMEOUT, NUM_SAMPLES_DISCARDED)
        x = run_with_timeout(rx.read, READ_TIMEOUT, n)
        self.check_budget()
        engine = _dsp.backend_of(self.scanner)
        if x is None or dead_buffer(x):
            return None
        if self._clip_share(x) >= OVERLOAD_RATIO:
            self.check_clipped = True
            return None
        x = engine.iq_to_complex(x[:sweeps * per_sweep])
        offs, Pfull, keep = self.tile_psd(x)
        P = Pfull[keep]
        if P.shape != np.shape(self.powers):
            return None
        return P

    def _find_carrier(self, offs, Pfull):
        """V20: the strongest signal of a clipped tile (anywhere in the tile
        except DC): its zone is read again after the scan."""
        cfg = self.scanner.sampling_config
        gap = getattr(cfg, 'tile_center_gap_hz', None)
        if gap is None:
            gap = DEFAULT_TILE_CENTER_GAP_HZ
        ok = np.abs(offs) > gap
        if ok.any():
            i = int(np.flatnonzero(ok)[np.argmax(Pfull[ok])])
            self.carrier_hz = float(self.center_frequency + offs[i])
            self.carrier_db = float(to_db(Pfull[i]))

    @staticmethod
    def lower_gain_steps(g0, gains):
        """Gains to try for a clipped tile, high to low: the table gain at
        least each AUTO_GAIN_DROPS_DB below ``g0``, then (V20) the lowest."""
        out = []
        for drop in AUTO_GAIN_DROPS_DB:
            lower = [g for g in gains if g <= g0 - drop + 0.5]
            if not lower:
                lower = [gains[0]]
            out.append(lower[-1])
        if AUTO_GAIN_TO_MIN:
            out.append(gains[0])
        steps = []
        for g in out:
            if g < g0 and g not in steps and (not steps or g < steps[-1]):
                steps.append(g)
        return steps
    def tile_psd(self, samples):
        """PSD of one reading of the tile, centred on fc. Returns
        (offsets_hz, Pxx, keep): all bins, and the mask of the bins used."""
        rs = self.scanner.sample_rate
        samples = np.asarray(samples).ravel()
        win_size = self.window_size
        win = make_window(self.scanner.sampling_config.window_type, win_size)
        freqs, Pxx = _dsp.backend_of(self.scanner).welch(samples, rs, win, win_size)

        # Plain PSD of the tile, centred on fc. (The old irfft -> translate_freq
        # -> rfft chain made the result depend on the centre frequency.)
        freqs, Pxx = sort_psd(freqs, Pxx)
        freqs = np.around(freqs)

        # Drop the weak tile edges and the DC spike in the middle of the tile.
        # Every frequency is also seen by a neighbouring tile at another
        # position, so nothing is lost as long as step < kept half-width.
        keep = self.good_bins_mask(freqs, rs)
        return freqs, Pxx, keep

    def merge_readings(self, p_normal, p_low, floor=None, normal_gain_db=0., low_floor_db=None):
        """V20: keep both readings and merge them (merge_low_gain).
        ``normal_gain_db``: the normal reading is raised by this much first
        (desensitization measured by merge_again)."""
        p_low = np.asarray(p_low, dtype=np.float64)
        pn = np.asarray(p_normal, dtype=np.float64)
        if normal_gain_db is None:
            # the normal reading is of no use (dongle completely deaf)
            merged, sig, low_floor = merge_low_gain(p_low, p_low, low_floor_db=low_floor_db)
            merged = p_low.copy()
            limited = ~sig
        else:
            use = pn * (10. ** (normal_gain_db / 10.)) if normal_gain_db else pn
            merged, sig, low_floor = merge_low_gain(use, p_low, floor=floor, low_floor_db=low_floor_db)
            limited = low_limited_bins(use, p_low, sig, floor=floor)
        # V20.2: where the normal reading tells nothing (limited) the honest
        # value is the low-gain reading itself - "unknown up to here" - not
        # the spikes of the clipped normal reading
        merged = np.where(limited, p_low, merged)
        self.powers_normal = pn
        self.powers_low = p_low
        self.low_floor_db = low_floor
        self.signal_mask = sig
        self.bin_weight = np.where(limited, REMEASURED_WEIGHT, 1.0)
        return merged

    def merge_again(self, floor, low_floor_db=None):
        """V20: merge the two readings again, now that the usual floor of
        the scan at these bins (``floor``, linear) is known. A strong
        carrier can also make the dongle deaf: the whole normal reading
        (noise and weak signals alike) comes out lower than the usual
        floor. That loss is measured on the quiet bins and added back."""
        if self.powers_low is None or self.powers_normal is None:
            return False
        d = 0.
        if floor is not None and np.size(floor) == np.size(self.powers_normal):
            sig = getattr(self, 'signal_mask', None)
            quiet = ~np.asarray(sig, bool) if sig is not None and np.size(sig) == np.size(floor) \
                else np.ones(np.size(floor), bool)
            if np.count_nonzero(quiet) >= 8:
                d = float(np.percentile(to_db(np.asarray(floor)[quiet]), FLOOR_PERCENTILE)
                          - np.percentile(to_db(self.powers_normal[quiet]), FLOOR_PERCENTILE))
        self.desense_db = d if d >= DESENSE_MIN_DB else 0.
        gain_db = self.desense_db
        if d > DESENSE_MAX_DB:
            # nearly nothing came through: only the low-gain reading counts
            self.desense_db = 0.
            gain_db = None
        self.powers = self.merge_readings(self.powers_normal, self.powers_low, floor=floor,
                                          normal_gain_db=gain_db, low_floor_db=low_floor_db)
        return True

    def process_samples(self, deferred=False):
        """PSD of the tile, then into the spectrum. ``deferred`` (V23): this
        runs in the worker thread, beside the reading of the next tile."""
        self._tick('process_start' if deferred else 'got_data')

        offs, Pfull, keep = self.tile_psd(self.raw)
        freqs = offs[keep]
        Pxx = Pfull[keep]
        if self.raw_normal is not None:
            # V20: clipped tile read again with low gain. The strongest
            # signal (anywhere in the tile except DC) is the carrier whose
            # neighbour tiles are read again after the scan.
            self._find_carrier(offs, Pfull)
            _, Pn_full, _ = self.tile_psd(self.raw_normal)
            self.raw_normal = None
            if Pn_full.shape == Pfull.shape:
                Pxx = self.merge_readings(Pn_full[keep], Pxx)

        freqs = self.on_grid(freqs)
        freqs /= 1e6

        self.powers = Pxx
        if not np.array_equal(freqs, self.frequencies):
            # diagnostic only (the tile is used as measured): no status line message
            logger.info('freq not equal: %s, %s' % (self.frequencies.size, freqs.size))
            self.frequencies = freqs
        self.raw = None
        self._tick('processed')
        self.collection.on_sample_set_processed(self)
        self._tick('inserted')
        self.complete.set()
    def good_bins_mask(self, offsets_hz, rs):
        """True for FFT bins that are used: not near the tile edge, not at DC."""
        half, gap = tile_keep(self.scanner.sampling_config, other_profile(self.scanner))
        a = np.abs(offsets_hz)
        return (a <= half * rs) & (a > gap)
    def calc_expected_freqs(self):
        scanner = self.scanner
        rs = scanner.sample_rate
        win_size = self.window_size
        # V21.3.1: only the bin frequencies are needed (was a welch of zeros
        # for every tile: 20+ ms each with scipy 1.18)
        f_expected = np.fft.fftshift(_psd.welch_freqs(win_size, rs))

        f_expected = np.around(f_expected)
        f_expected = f_expected[self.good_bins_mask(f_expected, rs)]

        f_expected = self.on_grid(f_expected)
        f_expected /= 1e6
        return f_expected
    def on_grid(self, offsets_hz):
        """Frequencies (Hz) of the bins at ``offsets_hz`` from the centre of this tile, on the one grid of
        the scan (first tile centre + k x bin), so that two tiles name the same bin alike also when a bin is
        not a whole number of Hz. Whole-Hz bins: centre + offset, as before."""
        fc = self.center_frequency
        origin = getattr(self.scanner, 'grid_origin_hz', None)
        rs, n = float(self.scanner.sample_rate), self.window_size
        if origin is None or rs % n == 0:
            return offsets_hz + fc
        bin_hz = rs / n
        k = round((fc - origin) / bin_hz) + np.around(offsets_hz / bin_hz)
        return origin + np.around(k * bin_hz)
    def _serialize(self):
        return {k:getattr(self, k) for k in self._serialize_attrs}


class SampleCollection(JSONMixin):
    def __init__(self, **kwargs):
        self.scanner = kwargs.get('scanner')
        self.scanning = threading.Event()
        self.stopped = threading.Event()
        self.sample_sets = {}
        self.timing = ScanTiming()
        self.aborted = False
        self.abort_reason = ''       # V22.8: why the scan stopped by itself (status line)
        self.gain_lost = ''          # V22.8 (audit B2): the gain did not come back
        self.tile_errors = 0
        self.processed_keys = set()
        self.missing_tiles = []
        self.t_scan_start = None     # V22.8: time budget of the peak check
        self.pipeline = None         # V23 stage 8: TilePipeline while the tiles are scanned
        self._insert_lock = threading.RLock()
    def calc_progress(self):
        num_sets = len(self.sample_sets)
        if not num_sets:
            return 0
        done = getattr(self, 'processed_keys', None)
        if done is not None and self.scanning.is_set():
            # counting the "complete" flag of every tile for every tile was
            # O(n^2): 1.1 s of Python time on a full-range scan
            return min(1., len(done) / float(num_sets))
        num_complete = 0.
        for sample_set in self.sample_sets.values():
            if sample_set.complete.is_set():
                num_complete += 1
        return num_complete / num_sets
    def add_sample_set(self, sample_set):
        self.sample_sets[sample_set.center_frequency] = sample_set
    def build_sample_set(self, freq):
        sample_set = SampleSet(collection=self, center_frequency=freq)
        self.add_sample_set(sample_set)
        return sample_set
    # ------------------------------------------------------------ V23 stage 8
    def _new_pipeline(self):
        """The worker that processes tiles beside the reading; None when
        processing.pipeline is off."""
        try:
            on = self.scanner.config.processing.get('pipeline')
        except Exception:
            return None
        if on is not None and not on:
            return None
        return TilePipeline(self._processing_failed)

    def _close_pipeline(self):
        pipeline, self.pipeline = self.pipeline, None
        if pipeline is not None:
            pipeline.close()

    def dispatch(self, sample_set):
        """Process a tile that has just been received: in the worker thread,
        or here when there is none. A clipped tile and a tile that had to be
        read again are processed here, after the tiles before them."""
        pipeline = self.pipeline
        if pipeline is None:
            sample_set.process_samples()
            return
        if (sample_set.raw_normal is not None or sample_set.clip_ratio >= OVERLOAD_RATIO
                or sample_set.reread):
            pipeline.drain()
            try:
                sample_set.process_samples()
            except Exception as exc:
                self._processing_failed(sample_set, exc)
                sample_set.complete.set()
            return
        sample_set._tick('got_data')
        pipeline.submit(sample_set)

    def _processing_failed(self, sample_set, exc):
        """An error in the processing of a tile ends the scan: with the tiles
        processed beside the reading it would otherwise be seen late and
        repeat. What was measured is kept."""
        mhz = sample_set.center_frequency / 1e6
        sample_set.raw = sample_set.raw_normal = None
        reason = 'processing of the tile at %.3f MHz failed' % mhz
        if not self.abort_reason:
            self.abort_reason = reason
        self.tile_errors += 1
        self.aborted = True
        logger.error('Scan stopped: %s (%s: %s). The measured part is kept; see the log.',
                     reason, type(exc).__name__, exc, exc_info=exc)

    def _scan_tiles(self, keys, complete_events):
        """Receive every tile in the order of ``keys``."""
        for n, key in enumerate(keys):
            if not self.scanning.is_set():
                break
            if self.aborted:
                if not self.abort_reason:       # V22.8: the reason was told already
                    logger.error('Scan stopped: the dongle stopped answering. '
                                 'Unplug and replug it, then start again.')
                break
            if n % 20 == 0:
                events.console('scan tile %d/%d at %.3f MHz' % (n + 1, len(keys), key / 1e6))
            sample_set = self.sample_sets[key]
            try:
                sample_set.read_samples()
            except Exception:
                # one bad tile must not kill the scan thread: the program
                # would stay "running" forever and Stop would hang
                logger.exception('tile at %s Hz failed', key)
                sample_set.complete.set()
                self.tile_errors += 1
                if self.tile_errors >= MAX_TILE_ERRORS:
                    logger.error('Scan stopped: %d tiles failed, see the log.', self.tile_errors)
                    self.aborted = True
            if not sample_set.complete.is_set():
                complete_events.add(sample_set.complete)
    def scan_all_freqs(self):
        self.scanning.set()
        if getattr(self.scanner, 'stop_requested', False):
            # V22.8 (audit A6): Stop came between the start and this line
            self.scanning.clear()
        self.reopened = 0        # V20.4: dongle opened again after a USB error
        self.reopened_in_row = 0 # ... and since the last tile that was measured
        complete_events = set()
        self.aborted = False
        self.abort_reason = ''
        self.gain_lost = ''
        self.t_scan_start = time.monotonic()
        self.tile_errors = 0
        self.processed_keys = set()
        keys = sorted(self.sample_sets.keys())
        if RETUNE_SAMPLES_DISCARDED:
            logger.warning('experiment: %d samples dropped after a retune (normal: %d)',
                           RETUNE_SAMPLES_DISCARDED, NUM_SAMPLES_DISCARDED)
        self.pipeline = self._new_pipeline()
        try:
            self._scan_tiles(keys, complete_events)
        finally:
            # every tile that was accepted is processed before anything looks at the result
            self._close_pipeline()
        self._after_tiles('retry_failed_tiles', keys)
        self.missing_tiles = [k for k in keys if k not in self.processed_keys]    # also when the retry failed
        self._after_tiles('remeasure_neighbours', keys)
        self._phase('Processing the scan...')
        self._after_tiles('remove_images')
        try:
            self.mark_overlaps()
        except Exception:
            logger.exception('overlap check failed, the scan is kept as measured')
        try:
            self.verify_peaks()
        except Exception:
            logger.exception('second-gain check of the peaks failed, the scan is kept as measured')
        if self.scanning.is_set():
            for e in complete_events.copy():
                if e.is_set():
                    complete_events.discard(e)
                else:
                    e.wait()
        self.scanning.clear()
        self._after_tiles('report_pll')
        self._after_tiles('report_overload')
        self.timing.write_report(timing_report_path(self.scanner))
        self.stopped.set()
    def _after_tiles(self, name, *args):
        """One step after the last tile. An error in it does not lose the measured scan: it is still
        cropped, cleaned and saved, and Scanner.run_scan says that a step is missing."""
        try:
            getattr(self, name)(*args)
        except Exception:
            logger.exception('%s failed, the scan is kept without this step', name)
            self.scanner.step_failed = True

    def reopen_dongle(self):
        """V20.4: after a USB error RtlSdr has closed the dongle. Open it
        again (it often comes back after a few seconds), at most MAX_REOPENS
        (V23: Airspy MAX_REOPENS_OTHER) times per scan and never while a USB call is still stuck.
        Returns True when the scan can go on with the new handle."""
        other = other_profile(self.scanner) is not None
        limit = MAX_REOPENS_OTHER if other else MAX_REOPENS
        used = getattr(self, 'reopened_in_row', 0) if other else getattr(self, 'reopened', 0)
        if used >= limit or stuck_usb_calls():
            return False
        wrapper = getattr(self.scanner, 'sdr_wrapper', None)
        if wrapper is None or not hasattr(wrapper, 'open_sdr'):
            return False
        self.reopened = getattr(self, 'reopened', 0) + 1
        self.reopened_in_row = getattr(self, 'reopened_in_row', 0) + 1
        try:
            wrapper.close_sdr()
        except Exception:
            logger.exception('closing the dongle after the error failed')
        deadline = time.monotonic() + REOPEN_WAIT_S
        while time.monotonic() < deadline and self.scanning.is_set():
            time.sleep(REOPEN_PAUSE_S)
            try:
                rx = wrapper.open_sdr()
            except Exception:
                rx = None
            if rx is not None:
                events.console('dongle opened again after a USB error')
                return True
        return False

    def retry_failed_tiles(self, keys):
        """One more try for tiles that gave no data (PLL not locked, USB
        error). Without it the WWB file gets a straight line there and a
        signal in that place is lost without notice."""
        done = self.processed_keys
        failed = [k for k in keys if k not in done]
        if not failed or self.aborted or not self.scanning.is_set():
            self.missing_tiles = failed
            return
        if len(failed) > max(3, 0.2 * len(keys)):
            # most tiles failed: something is wrong with the dongle itself,
            # measuring them all again would only double the time
            self.missing_tiles = failed
            logger.error('%d of %d tiles have no data: check the dongle', len(failed), len(keys))
            return
        events.console('retrying %d tile(s) without data' % len(failed))
        for key in failed:
            if self.aborted or not self.scanning.is_set():
                break
            sample_set = self.sample_sets[key]
            sample_set.complete.clear()
            try:
                sample_set.read_samples()
            except Exception:
                logger.exception('tile at %s Hz failed again', key)
                sample_set.complete.set()
        self.missing_tiles = [k for k in keys if k not in done]
        if self.missing_tiles:
            logger.warning('%d tile(s) have no data, e.g. %.3f MHz: the scan has a gap there',
                           len(self.missing_tiles), self.missing_tiles[0] / 1e6)

    def carrier_zones(self):
        """V20.1: strong carriers found by clipped tiles, grouped: carriers
        closer than NEIGHBOUR_HZ belong to one zone. Each zone:
        {'carrier': Hz of its strongest level, 'level': dB, 'gain': lowest
        gain any of its clipped tiles needed, 'members': [carrier Hz]}."""
        cs = sorted((s.carrier_hz, s.carrier_db if s.carrier_db is not None else -1e9, s.low_gain)
                    for s in self.sample_sets.values()
                    if s.carrier_hz is not None and s.low_gain is not None and not s.neighbour)
        zones = []
        for c, db, g in cs:
            if zones and c - zones[-1]['members'][-1] <= NEIGHBOUR_HZ:
                z = zones[-1]
                z['members'].append(c)
                z['gain'] = min(z['gain'], g)
                if db > z['level']:
                    z['level'], z['carrier'] = db, c
            else:
                zones.append({'carrier': c, 'level': db, 'gain': g, 'members': [c]})
        return zones

    @staticmethod
    def zone_of(key, zones, reach=None):
        """V20.1: the zone tile ``key`` belongs to (None: none)."""
        if reach is None:
            reach = NEIGHBOUR_HZ
        best = None
        for z in zones:
            d = min(abs(key - c) for c in z['members'])
            if d <= reach and (best is None or d < best[0]):
                best = (d, z)
        return best

    def _phase(self, text):
        """V23.1: tell the window (and the watchdog) what is going on now."""
        _watchdog.beat()
        setter = getattr(getattr(self, 'scanner', None), 'set_phase', None)
        if setter is not None:
            setter(text)

    def remeasure_neighbours(self, keys):
        """V20: tiles up to NEIGHBOUR_HZ from the carrier of a clipped tile are
        read again with the low gain of that tile and merged. Their own 8
        output bits did not clip, but the dongle's internal ADC did (false
        peaks next to a strong mic / IEM). V20.1: one gain for the whole
        zone - also clipped tiles that stopped at a smaller gain drop are
        read again with it. The spectrum is rebuilt after."""
        self.neighbours = []
        self.zone_rereads = []
        self.zone_floors = []
        self.neighbours_skipped = 0
        if self.aborted or not self.scanning.is_set():
            return
        zones = self.carrier_zones() if can_remeasure(self.scanner) else []
        if not zones:
            self.finish_low_gain()
            return
        done_keys = self.processed_keys
        targets = {}
        for k in keys:
            s = self.sample_sets[k]
            if k not in done_keys or s.powers is None or s.direct_sampling:
                continue
            hit = self.zone_of(k, zones)
            if hit is None:
                continue
            d, z = hit
            if s.powers_low is None:
                targets[k] = (z['gain'], d)
            elif not s.neighbour and s.low_gain is not None and s.low_gain > z['gain'] + 0.5:
                targets[k] = (z['gain'], -1.)          # clipped tile first
        if not targets:
            self.finish_low_gain()
            return
        limit = max(MIN_NEIGHBOUR_TILES, int(MAX_NEIGHBOUR_SHARE * len(keys)))
        if len(targets) > limit:
            keep = sorted(targets, key=lambda k: targets[k][1])[:limit]
            self.neighbours_skipped = len(targets) - limit
            targets = dict((k, targets[k]) for k in keep)
        scanner = self.scanner
        rx = receiver_of(scanner)
        try:
            g0 = float(rx.gain)
        except Exception:
            g0 = float(scanner.gain or 0.)
        by_gain = {}
        for k, (g, _) in targets.items():
            by_gain.setdefault(g, []).append(k)
        events.console('reading %d tile(s) next to strong carriers again with less gain' % len(targets))
        done = []
        n_read = 0
        try:
            for g in sorted(by_gain, reverse=True):
                if self.aborted or not self.scanning.is_set():
                    break
                run_with_timeout(setattr, TUNE_TIMEOUT, rx, 'gain', g)
                try:
                    g_set = float(rx.gain)
                except Exception:
                    g_set = g
                for k in sorted(by_gain[g]):
                    if self.aborted or not self.scanning.is_set():
                        break
                    self._phase('Reading tiles next to strong signals again: %d of %d' % (n_read + 1, len(targets)))
                    n_read += 1
                    if self.sample_sets[k].read_low_gain(rx, g_set, g0):
                        done.append(k)
                    if not getattr(rx, 'is_open', True):
                        # V20.4: USB error - the old handle must not be used again
                        logger.error('dongle error while reading tiles next to a strong carrier: '
                                     'the rest are kept as measured')
                        break
                if not getattr(rx, 'is_open', True):
                    break
        except SdrTimeout as exc:
            logger.error('reading tiles next to a strong carrier: %s', exc)
            self.aborted = True
        except Exception:
            logger.exception('reading tiles next to a strong carrier failed, they are kept as measured')
        finally:
            # V22.8 (audit B2): the peak check after this needs the gain of the scan
            set_gain_back(self, rx, g0, 'reading the tiles next to strong carriers')
        self.neighbours =sorted(k for k in done if self.sample_sets[k].neighbour)
        self.zone_rereads = sorted(k for k in done if self.sample_sets[k].zone_reread)
        self.finish_low_gain()

    def _sample_rate(self):
        try:
            return float(self.scanner.sample_rate)
        except Exception:
            return 2.4e6

    def _keep_ratio(self):
        """V22.13 (external audit AUD-20): the keep ratio of the tiles as the
        tiles were cut (tile_keep of the settings), not the default 0.39."""
        try:
            return tile_keep(self.scanner.sampling_config, other_profile(self.scanner))[0]
        except Exception:
            return DEFAULT_TILE_KEEP_RATIO

    def far_tiles(self, reach=None):
        """V20: keys of normal tiles far from every strong carrier. V20.1:
        beyond DESENSE_HZ (the dongle can be deaf that far) if there are at
        least 4 such tiles, else beyond NEIGHBOUR_HZ + fs."""
        carriers = [s.carrier_hz for s in self.sample_sets.values() if s.carrier_hz is not None]
        fs = self._sample_rate()
        reaches = [reach] if reach is not None else [DESENSE_HZ + fs / 2., NEIGHBOUR_HZ + fs]
        out = []
        for far in reaches:
            out = []
            for k, s in self.sample_sets.items():
                if s.powers is None or s.powers_low is not None or not np.size(s.powers):
                    continue
                if any(abs(k - c) <= far for c in carriers):
                    continue
                out.append(k)
            if len(out) >= 4:
                break
        return sorted(out)

    def _tile_floor_db(self, k):
        cache = getattr(self, '_floor_db_cache', None)
        if cache is not None and k in cache:
            return cache[k]
        s = self.sample_sets[k]
        p = s.powers_orig if s.powers_orig is not None else s.powers
        v = float(np.percentile(to_db(p), FLOOR_PERCENTILE))
        if cache is not None:
            cache[k] = v
        return v

    def floor_template(self, key, far_keys=None, span_hz=20e6):
        """V20: the usual floor at the bins of the tile ``key`` (linear): per
        bin the 30th percentile of normal tiles far from strong carriers,
        nearest ones (within ``span_hz``) if there are at least 4. V20.1:
        only quiet tiles (own floor within 3 dB of the quietest quarter) -
        a DVB-T multiplex next to the zone is not a floor. None if there is
        nothing to compare with."""
        if far_keys is None:
            far_keys = self.far_tiles()
        n = np.size(self.sample_sets[key].powers)
        same = [k for k in far_keys if np.size(self.sample_sets[k].powers) == n]
        if not same:
            return None
        near = [k for k in same if abs(k - key) <= span_hz]
        use = near if len(near) >= 4 else same
        # V23.1: finish_low_gain asks for hundreds of tiles in a row, most of
        # them with the same set of reference tiles; with strong carriers on
        # the air (user's antenna scan 03.12.2026) this took 60-80 s while
        # the window showed nothing. The tiles used here are far from every
        # carrier and do not change meanwhile, so one answer per set is kept.
        cache = getattr(self, '_template_cache', None)
        ckey = tuple(use)
        if cache is not None and ckey in cache:
            return cache[ckey]
        floors = np.array([self._tile_floor_db(k) for k in use])
        quiet = [k for k, f in zip(use, floors) if f <= np.percentile(floors, 25) + 3.]
        if len(quiet) >= 2:
            use = quiet
        stack = np.vstack([np.asarray(self.sample_sets[k].powers_orig if self.sample_sets[k].powers_orig
                                      is not None else self.sample_sets[k].powers, dtype=np.float64)
                           for k in use])
        out = np.percentile(stack, 30, axis=0)
        if cache is not None:
            out.setflags(write=False)       # shared by many tiles
            cache[ckey] = out
        return out

    def finish_low_gain(self):
        self._phase('Processing the scan...')
        self._floor_db_cache, self._template_cache = {}, {}
        try:
            self._finish_low_gain()
        finally:
            self._floor_db_cache = self._template_cache = None

    def _finish_low_gain(self):
        """V20: after the scan the usual floor is known: tiles with a
        low-gain reading are merged again with it, then the spectrum is
        built again from all tiles. V20.1: with the low-gain floor of the
        whole zone, products of single tiles taken out, normal tiles made
        deaf by the carrier raised, images of the carrier replaced."""
        low = [k for k in sorted(self.sample_sets)
               if self.sample_sets[k].powers_low is not None and k in self.processed_keys]
        self.desensed = []
        self.images = []
        if not low:
            return
        zones = self.carrier_zones()
        far_keys = self.far_tiles()
        # floor of the low-gain readings of each zone
        zone_floor = {}
        for z in zones:
            ks = [k for k in low if (self.zone_of(k, [z]) is not None)]
            if ks:
                allp = np.concatenate([to_db(self.sample_sets[k].powers_low) for k in ks])
                zone_floor[id(z)] = float(np.percentile(allp, FLOOR_PERCENTILE))
        for k in low:
            s = self.sample_sets[k]
            hit = self.zone_of(k, zones)
            zf = zone_floor.get(id(hit[1])) if hit is not None else None
            s.floor_ref = self.floor_template(k, far_keys)
            s.merge_again(s.floor_ref, low_floor_db=zf)
        try:
            self._mark_tile_products(low)
        except Exception:
            logger.exception('product check failed')
        try:
            if can_remeasure(getattr(self, 'scanner', None)):
                self._raise_deaf_tiles(zones, far_keys)
        except Exception:
            logger.exception('deafness check failed')
        self.zone_floors = [(z, zone_floor.get(id(z))) for z in zones]
        rebuild = getattr(self.scanner, 'rebuild_spectrum', None)
        if rebuild is not None:
            rebuild()

    def _mark_tile_products(self, low):
        """V20.1: a "signal" of one tile's low-gain reading that another tile
        shows PRODUCT_DB lower at the same frequency is a product of that
        tile (a real signal is in every tile that covers it): there it gets
        the other tile's value and almost no weight."""
        where = {}
        for k in low:
            s = self.sample_sets[k]
            fr = np.round(np.asarray(s.frequencies, dtype=np.float64) * 1e6).astype(np.int64)
            dl = to_db(s.powers_low)
            for i in range(fr.size):
                where.setdefault(int(fr[i]), []).append((k, i, float(dl[i])))
        n = 0
        seen = []       # M-5: it may have been an intermittent transmitter: not free, and kept in the export files
        for f, lst in where.items():
            if len(lst) < 2:
                continue
            kmin, imin, ref = min(lst, key=lambda t: t[2])
            for k, i, v in lst:
                s = self.sample_sets[k]
                if v > ref + PRODUCT_DB and s.signal_mask is not None and s.signal_mask[i]:
                    seen.append({'lo': f / 1e6 - .0125, 'hi': f / 1e6 + .0125,
                                 'db': round(float(to_db(s.powers[i])), 1)})
                    s.powers[i] = self.sample_sets[kmin].powers[imin]
                    s.bin_weight[i] = PRODUCT_WEIGHT
                    if s.product_bins is None:
                        s.product_bins = []
                    s.product_bins.append(i)
                    n += 1
        self.product_points = n
        spectrum = getattr(getattr(self, 'scanner', None), 'spectrum', None)
        if spectrum is not None:
            spectrum.one_tile_bands = seen
        if n:
            logger.info('%d point(s) seen by one tile only next to strong carriers: taken from the other tiles', n)

    def find_overlap_inconsistencies(self):
        """V23.2 (plan 4.3): [{'f': MHz, 'delta': dB, 'tile': MHz}, ...] - peaks that one tile
        shows OVERLAP_DB or more above what EVERY other tile covering that frequency shows. Only
        tiles at the normal gain are compared (a low-gain reading or a neighbour re-read has
        another scale). Nothing is changed: a real signal is in every tile that covers it, but a
        packet source that is on during one tile only is marked too (hence off by default).
        Not caught: lines tied to an RF frequency (k x 28.8 MHz, 480 MHz) and overload
        products, which stand in several tiles."""
        where = {}
        peaks = []
        for k in sorted(self.sample_sets):
            s = self.sample_sets[k]
            if (s.powers is None or s.neighbour or s.powers_low is not None
                    or getattr(s, 'gain_drop', 0.) > 0 or not np.size(s.powers)):
                continue
            fr = np.round(np.asarray(s.frequencies, dtype=np.float64) * 1e6).astype(np.int64)
            db = to_db(np.asarray(s.powers, dtype=np.float64))
            if fr.size != db.size:
                continue
            for i in range(fr.size):
                where.setdefault(int(fr[i]), []).append((k, float(db[i])))
                lo, hi = max(i - OVERLAP_PEAK_BINS, 0), min(i + OVERLAP_PEAK_BINS + 1, db.size)
                if db[i] >= db[lo:hi].max():
                    peaks.append((int(fr[i]), k, i))
        found = []
        for f, k, i in peaks:
            lst = where[f]
            if len(lst) < 2:
                continue
            mine = [v for kk, v in lst if kk == k][0]
            others = [v for kk, v in lst if kk != k]
            delta = mine - max(others)
            if delta >= OVERLAP_DB:
                found.append({'f': f / 1e6, 'delta': float(delta),
                              'tile': self.sample_sets[k].center_frequency / 1e6})
        found.sort(key=lambda m: m['f'])
        return found

    def mark_overlaps(self):
        """V23.2: with ``processing.mark_overlaps`` on, remember (self.overlap_marks, also on the
        spectrum) the peaks that only one tile shows. The scan data are not changed."""
        self.overlap_marks = []
        try:
            on = bool(self.scanner.config.processing.get('mark_overlaps'))
        except Exception:
            on = False
        if on and not self.aborted:
            self.overlap_marks = self.find_overlap_inconsistencies()
            if self.overlap_marks:
                logger.info('%d peak(s) seen by one tile only (not by the tiles that cover the same '
                            'frequency): marked, the scan is not changed', len(self.overlap_marks))
        spectrum = getattr(self.scanner, 'spectrum', None)
        if spectrum is not None:
            spectrum.overlap_marks = list(self.overlap_marks)

    def _raise_deaf_tiles(self, zones, far_keys):
        """V20.1: normal tiles up to DESENSE_HZ from a strong carrier whose
        floor is DESENSE_MIN_DB or more below the usual one: the dongle was
        deaf there (noise and weak signals alike); the loss is added back
        (up to DESENSE_MAX_DB)."""
        if not zones:
            return
        fs = self._sample_rate()
        for k in sorted(self.sample_sets):
            s = self.sample_sets[k]
            if s.powers is None or s.powers_low is not None or k in far_keys or not np.size(s.powers):
                continue
            if self.zone_of(k, zones, reach=DESENSE_HZ + fs / 2.) is None:
                continue
            tmpl = self.floor_template(k, far_keys)
            if tmpl is None:
                continue
            base = s.powers_orig if s.powers_orig is not None else s.powers
            d = float(np.percentile(to_db(tmpl), FLOOR_PERCENTILE)
                      - np.percentile(to_db(base), FLOOR_PERCENTILE))
            if d < DESENSE_MIN_DB:
                continue
            d = min(d, DESENSE_MAX_DB)
            s.powers_orig = np.asarray(base, dtype=np.float64)
            s.powers = s.powers_orig * (10. ** (d / 10.))
            s.desense_db = d
            self.desensed.append(k)
        if self.desensed:
            logger.info('%d tile(s) near strong carriers were deaf, raised by up to %.1f dB',
                        len(self.desensed), max(self.sample_sets[k].desense_db for k in self.desensed))

    def strong_carriers(self):
        """V20.2: narrow carriers of the merged spectrum STRONG_CARRIER_DB or
        more above the usual floor (they need not have clipped):
        [(Hz, level dB), ...]."""
        spectrum = getattr(self.scanner, 'spectrum', None)
        ref = self._reference_floor_db()
        if spectrum is None or ref is None:
            return []
        with spectrum.data_update_lock:
            f = np.asarray(spectrum.sample_data['frequency'], dtype=np.float64).copy()
            y = np.asarray(spectrum.sample_data['dbFS'], dtype=np.float64).copy()
        if f.size < 16:
            return []
        out = []
        df = float(np.median(np.diff(f)))
        w = max(2, int(round(0.15 / df))) if df > 0 else 6
        for i in np.flatnonzero(y >= ref + STRONG_CARRIER_DB):
            a, b = max(i - w, 0), min(i + w, y.size - 1)
            if y[i] < y[a:b + 1].max():
                continue
            # narrow: 150 kHz away it is at least 20 dB lower on both sides
            if y[a] > y[i] - 20. or y[b] > y[i] - 20.:
                continue
            out.append((f[i] * 1e6, float(y[i])))
        return out

    # ------------------------------------------------------------ V21.2
    def _verify_enabled(self):
        sc = self.scanner
        if not can_reread(sc):
            return False
        try:
            if not bool(sc.sampling_config.get('verify_peaks')):
                return False
            if sc.config.get('gain_calibration'):
                return False
        except Exception:
            return False
        return True

    def _verify_budget(self):
        """V22.8 (audit B5): (seconds the peak check may take, seconds one
        tile of the check takes - 3 readings - judged by the scan)."""
        t0 = getattr(self, 't_scan_start', None)
        done = len(getattr(self, 'processed_keys', ()) or ())
        scan_s = (time.monotonic() - t0) if t0 is not None else 0.
        per_reading = scan_s / done if done and scan_s > 0 else 0.1
        per_reading = min(max(per_reading, 0.02), 2.)
        budget = min(VERIFY_MAX_BUDGET_S, max(VERIFY_MIN_BUDGET_S, VERIFY_BUDGET_SHARE * scan_s))
        self.peak_check_budget = budget
        return budget, 3. * per_reading

    def verify_peaks(self):
        """V21.2: second-gain check of narrow peaks next to strong carriers
        (see VERIFY_DROP_DB). Only marks: the scan data are not changed.
        Sets self.peak_checks = [{'f': MHz, 'db': dB over the floor, 'tile': MHz,
        'kind': 'product' | 'real' | 'varying' | 'unclear', 'delta': dB or
        None, 'drop': real gain drop dB, 'pair': (MHz, MHz) or None}, ...],
        self.peak_check_skipped (candidates beyond the tile limit) and
        self.peak_check_info (why nothing was checked, or '')."""
        self.peak_checks = []
        self.peak_check_skipped = 0
        self.peak_check_info = ''
        self.peak_check_late = False       # V22.8: the time limit cut the check short
        self.peak_check_clipped = 0        # V22.15: peaks clipped even with less gain
        self.peak_check_budget = None      # V22.8: seconds the check may take
        if self.aborted or not self.scanning.is_set() or not self._verify_enabled():
            return
        spectrum = getattr(self.scanner, 'spectrum', None)
        ref = self._reference_floor_db()
        if spectrum is None or ref is None:
            return
        with spectrum.data_update_lock:
            sd = spectrum.sample_data
            f = np.asarray(sd['frequency'], dtype=np.float64).copy()
            y = np.asarray(sd['dbFS'], dtype=np.float64).copy()
            w = np.asarray(sd._get_counts(), dtype=np.float64).copy()
        if f.size < 16 or w.shape != f.shape:
            return
        wide = wide_signal_mask(f, y, w, ref)
        sources = sorted(narrow_peaks(f, y, ref + VERIFY_SOURCE_DB, exclude=wide),
                         key=lambda t: -t[1])
        if len(sources) < 2:
            return          # one strong carrier (or none) makes no 2 f1 - f2 products
        cap = sources[1][1] - VERIFY_BELOW_SOURCE_DB
        src_mhz = [float(f[i]) for i, _ in sources[:12]]
        df = float(np.median(np.diff(f)))
        cands = [(i, v) for i, v in narrow_peaks(f, y, ref + VERIFY_CAND_DB, exclude=wide) if v <= cap]
        if not cands:
            return
        # predicted third-order products of the strongest carriers come first
        pairs = {}
        for a in src_mhz:
            for b in src_mhz:
                if a != b:
                    pairs[round(2. * a - b, 4)] = (a, b)

        def pair_of(m):
            best = None
            for p, ab in pairs.items():
                d = abs(p - m)
                if d <= 1.5 * df and (best is None or d < best[0]):
                    best = (d, ab)
            return best[1] if best else None
        cl = []
        for i, v in cands:
            m = float(f[i])
            cl.append({'f': round(m, 4), 'db': round(v - ref, 1), 'pair': pair_of(m),
                       'dist': min(abs(m - c) for c in src_mhz)})
        cl.sort(key=lambda c: (c['pair'] is None, c['dist']))
        # the tile that measured each peak with the normal gain (nearest
        # centre); tiles sorted by centre, looked up by bisection (a full
        # 30-1766 MHz scan has ~2240 tiles and may have hundreds of peaks)
        done = self.processed_keys
        elig = []
        for k, st in self.sample_sets.items():
            if k not in done or st.powers is None or st.powers_low is not None \
                    or getattr(st, 'desense_db', 0.) or not np.size(st.powers) or st.direct_sampling:
                continue
            fr = np.asarray(st.frequencies, dtype=np.float64)
            if fr.shape != np.shape(st.powers):
                continue
            elig.append((k / 1e6, k, fr))
        elig.sort(key=lambda t: t[0])
        centres = [t[0] for t in elig]
        reach = max([max(abs(t[2][0] - t[0]), abs(t[2][-1] - t[0])) for t in elig] or [0.]) + df
        for c in cl:
            best = None
            cover = []
            lo = bisect.bisect_left(centres, c['f'] - reach)
            hi = bisect.bisect_right(centres, c['f'] + reach)
            for mhz, k, fr in elig[lo:hi]:
                if not (fr[0] - df / 2. <= c['f'] <= fr[-1] + df / 2.):
                    continue
                j = int(np.searchsorted(fr, c['f']))
                j = min(max(j, 0), fr.size - 1)
                if j > 0 and abs(fr[j - 1] - c['f']) < abs(fr[j] - c['f']):
                    j -= 1
                if abs(fr[j] - c['f']) > df / 2.:
                    continue
                d = abs(mhz - c['f'])
                cover.append((d, k, j, float(to_db(self.sample_sets[k].powers[j]))))
                if best is None or d < best[0]:
                    best = (d, k, j)
            if best is not None:
                # V22.15: overlapping tiles are averaged. A product made by a
                # clipped tile is only in that tile; the nearest tile may not
                # see it at all (it then reads the floor and the peak is
                # "unclear"). The tile that measured the peak is checked.
                top = max(cover, key=lambda t: t[3])
                near = [t for t in cover if t[1] == best[1]][0]
                if top[3] - near[3] > VERIFY_STABLE_DB:
                    best = top[:3]
                c['tile'], c['bin'] = best[1], best[2]
        cl = [c for c in cl if 'tile' in c]
        budget, per_tile = self._verify_budget()
        limit = min(VERIFY_MAX_TILES, max(VERIFY_MIN_TILES, int(budget / per_tile)))
        order = []
        for c in cl:
            if c['tile'] not in order:
                order.append(c['tile'])
        keep_tiles = set(order[:limit])
        self.peak_check_skipped = len([c for c in cl if c['tile'] not in keep_tiles])
        cl = [c for c in cl if c['tile'] in keep_tiles]
        if not cl:
            return
        scanner = self.scanner
        rx = receiver_of(scanner)
        try:
            g0 = float(rx.gain)
        except Exception:
            g0 = float(scanner.gain or 0.)
        try:
            gains = sorted(float(g) for g in scanner.gains)
        except Exception:
            gains = []
        levels = gain_levels(scanner)
        gains = [g for g in gains if gain_db(g, levels) is not None]
        d0 = gain_db(g0, levels)
        lower = [] if d0 is None else [g for g in gains
                                       if gain_db(g, levels) <= d0 - VERIFY_DROP_DB + 0.5]
        g_low = lower[-1] if lower else (gains[0] if gains else None)
        if (d0 is None or g_low is None
                or d0 - gain_db(g_low, levels) < VERIFY_MIN_DROP_DB - 0.05):
            if levels is None:
                self.peak_check_info = (
                    'peaks next to strong carriers not checked: the gain %.1f dB '
                    'is too low for a reading with %.0f dB less' % (g0, VERIFY_DROP_DB))
            else:
                self.peak_check_info = (
                    'peaks next to strong carriers not checked: gain index %d is too low '
                    'for a reading with %.0f dB less' % (round(g0), VERIFY_DROP_DB))
            logger.info(self.peak_check_info)
            return
        keys = sorted(keep_tiles)
        events.console('checking %d peak(s) next to strong carriers with %.1f dB less gain (%d tile(s))'
              % (len(cl), d0 - gain_db(g_low, levels), len(keys)))
        reads = {k: {} for k in keys}
        clipped = {k: set() for k in keys}     # V22.15: readings that clipped
        low_of = {}                            # V22.15: low gain set per tile (deeper steps)
        g_set_low = g_low
        was_aborted = self.aborted
        t_check = time.monotonic()          # V21.4.1: time of the check in the console
        # V22.8 (audit B5): the time limit holds even when the dongle is
        # slower than the scan promised: the first reading of a tile takes
        # about a third of the time, tiles it did not reach are left out
        # of the other two readings (and counted as not checked)
        first_until = t_check + budget / 3.
        hard_until = t_check + budget * 1.5
        stuck = False
        n_chk = 0
        try:
            for name, g in (('l1', g_low), ('n2', g0), ('l2', g_low)):
                if self.aborted or not self.scanning.is_set() or not getattr(rx, 'is_open', True):
                    break
                run_with_timeout(setattr, TUNE_TIMEOUT, rx, 'gain', g)
                if name != 'n2':
                    try:
                        g_set_low = float(rx.gain)
                    except Exception:
                        g_set_low = g
                for k in keys:
                    if self.aborted or not self.scanning.is_set() or not getattr(rx, 'is_open', True):
                        break
                    if name != 'l1' and 'l1' not in reads[k]:
                        continue
                    now = time.monotonic()
                    if (name == 'l1' and now > first_until and reads[keys[0]]) or now > hard_until:
                        self.peak_check_late = True
                        break
                    n_chk += 1
                    self._phase('Checking peaks next to strong signals: %d of %d readings' % (n_chk, 3 * len(keys)))
                    reads[k][name] = self.sample_sets[k].read_check(rx)
                    if getattr(self.sample_sets[k], 'check_clipped', False):
                        clipped[k].add(name)
            # V22.15: tiles clipped with the low gain: deeper steps
            low_of = self._verify_deeper(rx, g0, gains, keys, reads, clipped, g_set_low, hard_until)
        except SdrTimeout as exc:
            logger.error('second-gain check of the peaks: %s', exc)
            stuck = True
        except Exception:
            logger.exception('second-gain check of the peaks failed, the peaks are left unchecked')
        finally:
            if self.aborted and not was_aborted:
                # a USB timeout in tune(): every tile of the scan is measured,
                # only the check is cut short - the scan is not "stopped"
                stuck = True
                self.aborted = False
            # never on a closed handle; not on a hanging one either. Every tile
            # is measured by now: a gain that does not come back is an error,
            # but the scan is kept (V22.8, audit B2)
            if not stuck:
                set_gain_back(self, rx, g0, 'the peak check', stop=False)
        if stuck:
            self.peak_check_info = 'peak check stopped: the dongle did not answer in time'

        if self.peak_check_late:
            # V22.8 (audit B5): peaks of the tiles the time limit cut off are
            # "not checked", not "unclear"
            full = set(k for k, r in reads.items() if all(n in r for n in ('l1', 'n2', 'l2')))
            late = [c for c in cl if c['tile'] not in full]
            self.peak_check_skipped += len(late)
            cl = [c for c in cl if c['tile'] in full]
        out = []
        for c in cl:
            k, j = c['tile'], c['bin']
            st = self.sample_sets[k]
            r = reads.get(k, {})
            drop = st.real_drop(g0, low_of.get(k, g_set_low))
            a_db = float(to_db(st.powers[j]))
            n2 = r.get('n2')
            lows = [r.get('l1'), r.get('l2')]
            kind, delta = 'unclear', None
            clip = clipped.get(k, set())
            if all(x is not None for x in lows) and (n2 is not None or 'n2' in clip):
                low_db = [to_db(x) + drop for x in lows]
                floor_low = max(float(np.percentile(d, FLOOR_PERCENTILE)) for d in low_db)
                # V22.15: the second normal reading clipped again (the ADC is
                # overloaded at the scan gain): the scan reading stands for it.
                # The two low readings still have to agree with each other.
                n_db = float(to_db(n2[j])) if n2 is not None else a_db
                kind, delta = classify_peak(a_db, n_db, [float(d[j]) for d in low_db],
                                            floor_low, drop)
            elif 'l1' in clip or 'l2' in clip:
                # V22.15: clipped even with less gain - cannot be told
                kind = 'clipped'
            out.append({'f': c['f'], 'db': c['db'], 'kind': kind, 'tile': k / 1e6,
                        'delta': None if delta is None else round(delta, 1),
                        'drop': round(drop, 1), 'pair': c['pair']})
        self.peak_checks = out
        prods = [c for c in out if c['kind'] == 'product']
        n_real = len([c for c in out if c['kind'] == 'real'])
        self.peak_check_clipped = len([c for c in out if c['kind'] == 'clipped'])
        self.peak_check_low_drop = max(d0 - gain_db(g, levels)
                                       for g in [g_set_low] + list(low_of.values()))
        self.peak_check_seconds = time.monotonic() - t_check
        events.console('peak check: %d product(s) of the dongle, %d real, %d not clear (%.1f s)'
              % (len(prods), n_real, len(out) - len(prods) - n_real, self.peak_check_seconds))
        # V21.4.1: every checked peak in one line - frequency, level above the
        # floor, verdict and how much more than the gain it fell (dB)
        events.console('peaks checked: ' + '; '.join(
            '%.3f +%.0f dB %s%s' % (c['f'], c['db'], c['kind'],
                                   '' if c['delta'] is None else ' (%+.0f)' % c['delta'])
            for c in sorted(out, key=lambda c: c['f'])))
        for c in prods:
            logger.info('%.3f MHz (+%.0f dB) is a product of the dongle%s: %.1f dB less gain lowered it '
                        'by %.0f dB or more (a real signal: 0 dB); marked, kept in the scan',
                        c['f'], c['db'], ' (2 x %.3f - %.3f)' % c['pair'] if c['pair'] else '',
                        c['drop'], c['delta'])

    def _verify_deeper(self, rx, g0, gains, keys, reads, clipped, g_low, hard_until):
        """V22.15: both low readings again with VERIFY_DEEPER_DB less gain
        for the tiles whose low readings clipped, step by step. A tile takes
        the new readings only when both were made. Returns {tile: low gain
        set} for the tiles read again."""
        low_of = {}
        last = g_low
        for extra in VERIFY_DEEPER_DB:
            todo = [k for k in keys if ('l1' in clipped[k] or 'l2' in clipped[k])
                    and all(n in reads[k] for n in ('l1', 'n2', 'l2'))]
            if not todo:
                break
            levels = gain_levels(self.scanner)
            d0 = gain_db(g0, levels)
            lower = [g for g in gains if gain_db(g, levels) <= d0 - extra + 0.5
                     and gain_db(g, levels) < gain_db(last, levels) - 0.05]
            if not lower:
                break
            g = lower[-1]
            if self.aborted or not self.scanning.is_set() or not getattr(rx, 'is_open', True):
                break
            run_with_timeout(setattr, TUNE_TIMEOUT, rx, 'gain', g)
            try:
                g_set = float(rx.gain)
            except Exception:
                g_set = g
            last = g_set
            events.console('peak check: %d tile(s) clipped with less gain, read with %.1f dB less'
                           % (len(todo), d0 - gain_db(g_set, levels)))
            new = {k: {} for k in todo}
            clip = {k: set() for k in todo}
            for name in ('l1', 'l2'):
                for k in todo:
                    if self.aborted or not self.scanning.is_set() or not getattr(rx, 'is_open', True):
                        return low_of
                    if time.monotonic() > hard_until:
                        self.peak_check_late = True
                        break
                    new[k][name] = self.sample_sets[k].read_check(rx)
                    if getattr(self.sample_sets[k], 'check_clipped', False):
                        clip[k].add(name)
            for k in todo:
                if 'l1' in new[k] and 'l2' in new[k]:
                    reads[k]['l1'], reads[k]['l2'] = new[k]['l1'], new[k]['l2']
                    clipped[k] = (clipped[k] - {'l1', 'l2'}) | clip[k]
                    low_of[k] = g_set
            if self.peak_check_late:
                break
        return low_of

    def remove_images(self):
        """V20.2: images of strong carriers (clipping zones and, with the
        auto gain or the spur cleaning on, any strong narrow carrier)."""
        self.images = []
        self.images_hidden = False
        spectrum = getattr(self.scanner, 'spectrum', None)
        if spectrum is not None:
            spectrum.image_originals = None
        if self.aborted or not can_remeasure(getattr(self, 'scanner', None)):
            return
        zones = list(getattr(self, 'zone_floors', None) and [z for z, _ in self.zone_floors] or [])
        if not zones:
            zones = self.carrier_zones() if any(
                s.powers_low is not None for s in self.sample_sets.values()) else []
        carriers = [(z['carrier'], None) for z in zones]
        auto = False
        try:
            auto = bool(self.scanner.sampling_config.get('auto_gain'))
        except Exception:
            pass
        spurs = False
        hide = False
        try:
            spurs = bool(self.scanner.config.processing.get('clean_spurs'))
            hide = bool(self.scanner.config.processing.get('clean_images'))
        except Exception:
            pass
        self.images_hidden = hide
        if auto or spurs or hide:
            for c, lv in self.strong_carriers():
                if all(abs(c - z) > IMAGE_HALF_HZ for z, _ in carriers):
                    carriers.append((c, lv))
        # V22.15: below the range of the dongle there is no signal to have an
        # image - a "carrier" at 0.000 MHz is the leak of the upconverter's
        # oscillator in the first tile; it gave an image at 28.800 MHz
        carriers = [(c, lv) for c, lv in carriers if c >= MIN_FREQ_MHZ * 1e6]
        if not carriers:
            return
        try:
            self._replace_images([{'carrier': c, 'members': [c], 'level_db': lv} for c, lv in carriers],
                                 replace=hide)
        except Exception:
            logger.exception('image check failed')

    def _replace_images(self, zones, replace=True):
        """V20.1: images of a strong carrier that every tile there sees - at
        +-fs (aliases of the dongle's filter) and +-28.8 MHz (crystal) - are
        replaced by the floor around them. Sets self.images = [(MHz of the
        image, dB above its surroundings, MHz of the carrier), ...].
        V20.9: replace=False only finds them (the scan is not changed)."""
        spectrum = getattr(self.scanner, 'spectrum', None)
        if spectrum is None or not zones:
            return
        fs = self._sample_rate()
        ref = self._reference_floor_db()
        with spectrum.data_update_lock:
            sd = spectrum.sample_data
            f = np.asarray(sd['frequency'], dtype=np.float64)
            if f.size < 8:
                return
            y = np.asarray(sd['dbFS'], dtype=np.float64)
            measured = np.array(y)          # V22.14: as measured, before any replacement
            replaced = np.zeros(f.size, dtype=bool)
            changed = False
            for z in zones:
                c = z['carrier'] / 1e6
                ci = int(np.argmin(np.abs(f - c)))
                c_db = float(y[max(ci - 2, 0):ci + 3].max()) if abs(f[ci] - c) < 0.1 else None
                for off in (fs, -fs, XTAL_HZ, -XTAL_HZ):
                    p = c + off / 1e6
                    # below the range of the dongle (28.8 MHz line - 28.8 MHz
                    # = 0) there is nothing to be an image of a signal
                    if p + IMAGE_HALF_HZ / 1e6 < MIN_FREQ_MHZ:
                        continue
                    win = np.abs(f - p) <= IMAGE_HALF_HZ / 1e6
                    ring = (np.abs(f - p) > IMAGE_HALF_HZ / 1e6) & (np.abs(f - p) <= 2.5 * IMAGE_HALF_HZ / 1e6)
                    if np.count_nonzero(win) < 3 or np.count_nonzero(ring) < 4:
                        continue
                    if np.any(np.abs(f[win] - c) <= IMAGE_HALF_HZ / 1e6):
                        continue
                    base = float(np.median(y[ring]))
                    top = float(y[win].max())
                    if top < base + IMAGE_OVER_DB:
                        continue
                    if ref is not None and base > ref + IMAGE_OVER_DB:
                        continue            # inside a wide signal (DVB-T): leave it
                    if c_db is not None and z.get('level_db') is not None:
                        # V20.2: a carrier that did not clip: the image must
                        # be as much below it as the dongle's images are (a
                        # real signal there is left alone). In a clipping
                        # zone the tiles were merged, levels differ: no check.
                        lo_dbc, hi_dbc = ALIAS_DBC if abs(off) < 10e6 else XTAL_DBC
                        if not (lo_dbc <= top - c_db <= hi_dbc):
                            continue
                    idx = np.flatnonzero(win)
                    # the image is a copy of the carrier: as wide as it is
                    # above the floor around it
                    hi = idx[y[idx] > base + 3.]
                    if not hi.size:
                        continue
                    a, b = int(hi.min()), int(hi.max())
                    self.images.append((round(p, 3), round(top - base, 1), round(c, 3)))
                    if not replace:
                        continue
                    left = y[max(a - 3, 0):a]
                    right = y[b + 1:b + 4]
                    lv = float(np.median(left)) if left.size else base
                    rv = float(np.median(right)) if right.size else base
                    for i in range(a, b + 1):
                        t = (f[i] - f[a]) / (f[b] - f[a]) if f[b] > f[a] else 0.5
                        v = min(lv + (rv - lv) * t, y[i])
                        sd.data['magnitude'][i] = 10. ** (v / 10.)
                        sd.data['dbFS'][i] = v
                        replaced[i] = True
                    changed = True
            if changed:
                # V22.14 (audit RF-01, invariant 2): the images are only hidden;
                # the values as measured go into raw_dbFS (main.measured_levels)
                spectrum.image_originals = (f[replaced].copy(), measured[replaced].copy())
        if changed:
            spectrum.set_data_updated()
            logger.info('images of strong carriers replaced by the floor around them: %s',
                        ', '.join('%.3f (+%.0f dB, of %.3f)' % t for t in self.images))
        elif self.images:
            logger.info('possible images of strong carriers (left in the scan): %s',
                        ', '.join('%.3f (+%.0f dB, of %.3f)' % t for t in self.images))

    def _reference_floor_db(self):
        """V20: usual floor of this scan - median of the tile floors (20th
        percentile) of tiles far from every strong carrier."""
        vals = [self._tile_floor_db(k) for k in self.far_tiles()]
        return float(np.median(vals)) if vals else None

    def sensitivity_loss(self):
        """V20: [(lo_mhz, hi_mhz, loss_db, carrier_mhz), ...] - bands next to
        strong carriers where weak signals may be missed, and by how many dB:
        points of the merged spectrum where every tile only had the floor of
        a low-gain reading (loss = that floor above the usual one), and tiles
        whose normal reading was made deaf by the carrier (loss = the deafness
        that was added back; the levels there are less certain). V20.1: the
        carrier named is the strongest of its zone; points of a wide signal
        (above the low-gain floor of the zone) are not "lost"."""
        low = [k for k, s in self.sample_sets.items() if s.powers_low is not None]
        if not low:
            return []
        fs = self._sample_rate()
        # V22.13 (external audit AUD-20): the tile keep ratio of the settings
        half = self._keep_ratio() * fs / 1e6
        spans = []          # (lo, hi, loss) in MHz
        ref = self._reference_floor_db()
        spectrum = getattr(self.scanner, 'spectrum', None)
        if ref is not None and spectrum is not None:
            with spectrum.data_update_lock:
                sd = spectrum.sample_data
                f = np.asarray(sd['frequency'], dtype=np.float64).copy()
                y = np.asarray(sd['dbFS'], dtype=np.float64).copy()
                w = np.asarray(sd._get_counts(), dtype=np.float64).copy()
            if f.size and w.shape == f.shape:
                zfl = [(z, zf) for z, zf in (getattr(self, 'zone_floors', None) or []) if zf is not None]
                reach = NEIGHBOUR_HZ + fs
                wide = wide_signal_mask(f, y, w, ref)
                for i in np.flatnonzero(w < 0.5):
                    if y[i] - ref < 3.:
                        continue
                    if wide[i]:
                        continue    # V20.4: a dip inside a TV multiplex / DAB block
                    # V20.2: above the plateau of its zone it is a signal
                    # (dips of a DVB-T multiplex), not lost sensitivity
                    hit = [zf for z, zf in zfl if self.zone_of(f[i] * 1e6, [z], reach=reach) is not None]
                    if hit and y[i] > min(hit) + PLATEAU_MARGIN_DB:
                        continue
                    spans.append((f[i], f[i], y[i] - ref))
        for k, s in self.sample_sets.items():
            d = getattr(s, 'desense_db', 0.) or 0.
            if d >= DESENSE_MIN_DB:
                spans.append((k / 1e6 - half, k / 1e6 + half, d))
        if not spans:
            return []
        spans.sort()
        groups = []
        for lo, hi, loss in spans:
            if groups and lo <= groups[-1][1] + 0.5:
                g = groups[-1]
                g[1] = max(g[1], hi)
                g[2] = max(g[2], loss)
            else:
                groups.append([lo, hi, loss])
        try:
            lo_r, hi_r = [float(v) for v in self.scanner.config.scan_range]
        except Exception:
            lo_r, hi_r = -1e9, 1e9
        zones = self.carrier_zones()
        out = []
        for lo, hi, loss in groups:
            lo, hi = max(lo, lo_r), min(hi, hi_r)
            if hi < lo:
                continue
            mid = (lo + hi) / 2.
            c = None
            if zones:
                z = min(zones, key=lambda z: min(abs(mid * 1e6 - m) for m in z['members']))
                c = round(z['carrier'] / 1e6, 3)
            out.append((lo, hi, loss, c))
        return out

    def report_overload(self):
        """Warn about tiles where the ADC clipped (signal too strong).
        Sets self.overload = [(lo_mhz, hi_mhz, max_ratio), ...] and (V20)
        self.sensitivity, self.overload_note (for the status line) and
        self.overload_warn."""
        self.overload = []
        self.remeasured = []
        self.sensitivity = []
        self.overload_note = ''
        self.overload_warn = False
        self.unmeasurable = []
        try:
            if not can_remeasure(getattr(self, 'scanner', None)):
                self._report_flagged_overload()
                self._report_rereads()
                return
            try:
                self._report_overload()
            finally:
                self._note_sensitivity()
            self._report_direct_overload()
        finally:
            self._add_headroom_note()

    def _headroom_note(self):
        """V23.5 (DSP-9): '' or '<n> tile(s) with little headroom ...': tiles that did not clip (and were not
        read again with less gain) but have HEADROOM_RATIO of their samples above HEADROOM_LEVEL."""
        n = 0
        for s in getattr(self, 'sample_sets', {}).values():
            if getattr(s, 'neighbour', False) or getattr(s, 'powers_low', None) is not None \
                    or getattr(s, 'direct_sampling', False):    # the advice is about the gain
                continue
            if getattr(s, 'clip_ratio_first', None) is not None or getattr(s, 'clip_ratio', 0.) >= OVERLOAD_RATIO:
                continue
            if (getattr(s, 'high_ratio', 0.) or 0.) >= HEADROOM_RATIO:
                n += 1
        if not n:
            return ''
        return ('%d tile(s) with little headroom (over %.0f %% of the samples above %.0f %% of full scale, not '
                'clipped): strong signals there may make products; lower the gain a little if they are not '
                'wanted' % (n, HEADROOM_RATIO * 100., HEADROOM_LEVEL * 100.))

    def _add_headroom_note(self):
        try:
            text = self._headroom_note()
        except Exception:
            logger.exception('headroom note failed')
            return
        if text:
            self.overload_note = (self.overload_note + '; ' if self.overload_note else '') + text
            logger.info('Headroom: %s', text)

    def _note_sensitivity(self):
        """V20: one clear line for the status line: which band lost
        sensitivity and by how much."""
        try:
            self.sensitivity = self.sensitivity_loss()
        except Exception:
            logger.exception('sensitivity estimate failed')
            self.sensitivity = []
        still = [k for k, s in self.sample_sets.items()
                 if s.powers_low is not None and not s.neighbour
                 and getattr(s, 'clip_ratio', 0.) >= OVERLOAD_RATIO]
        parts = []
        for lo, hi, loss, c in self.sensitivity[:4]:
            near = ' (signal %.3f)' % c if c is not None else ''
            parts.append('%.1f-%.1f MHz up to %.0f dB less sensitive%s' % (lo, hi, loss, near))
        if len(self.sensitivity) > 4:
            parts.append('%d more band(s)' % (len(self.sensitivity) - 4))
        worst = max([loss for _, _, loss, _ in self.sensitivity] or [0.])
        note = ''
        if parts:
            note = 'overload next to a strong signal: %s' % ', '.join(parts)
        n_tiles = len([1 for s in self.sample_sets.values() if not s.neighbour])
        if still and n_tiles and len(still) >= EVERYWHERE_SHARE * n_tiles:
            # V20.7.3: no antenna signal clips everywhere at 0 dB gain
            note = (EVERYWHERE_TEXT % (len(still), n_tiles)) + ('; ' + note if note else '')
        elif still:
            note = (note + '; ' if note else '') + \
                '%d tile(s) clipped even at the lowest gain - move the antenna away' % len(still)
        images = getattr(self, 'images', None) or []
        hidden = bool(getattr(self, 'images_hidden', False))
        if images and hidden:
            note = (note + '; ' if note else '') + \
                'images of the strong signal removed at %s MHz (not measurable there)' % \
                ', '.join('%.3f' % p for p, _, _ in images[:4])
        elif images:
            # V20.9: left in the scan and in the files
            note = (note + '; ' if note else '') + \
                'possible images of the strong signal at %s MHz (marked, not removed)' % \
                ', '.join('%.3f' % p for p, _, _ in images[:4])
        # V21.2: products of the dongle found by the second-gain check
        prods = [c for c in (getattr(self, 'peak_checks', None) or []) if c.get('kind') == 'product']
        if prods:
            note = (note + '; ' if note else '') + \
                'products of the dongle (not in the air) at %s MHz (checked with %.0f dB less gain; marked, ' \
                'not removed)' % (and_more(['%.3f' % c['f'] for c in prods], 4), max(c['drop'] for c in prods))
        if getattr(self, 'peak_check_info', ''):
            note = (note + '; ' if note else '') + self.peak_check_info
        if getattr(self, 'peak_check_clipped', 0):
            # V22.15: the dongle clipped there even with less gain: such peaks
            # may be products of the overload, they are in the scan unchecked
            note = (note + '; ' if note else '') + \
                '%d peak(s) next to strong carriers not checked: the dongle clipped there even ' \
                'with %.0f dB less gain (may be products of the overload; turn on "Overload: ' \
                're-measure with less gain" or lower the gain)' % (
                    self.peak_check_clipped, getattr(self, 'peak_check_low_drop', 0.) or 0.)
        if getattr(self, 'peak_check_skipped', 0):
            # V22.8 (audit B5): the check is limited by time, not by tiles
            budget = getattr(self, 'peak_check_budget', None)
            note = (note + '; ' if note else '') + \
                '%d peak(s) next to strong carriers not checked (time limit%s)' % (
                    self.peak_check_skipped, ' %.0f s' % budget if budget else '')
        if getattr(self, 'overlap_marks', None):
            note = (note + '; ' if note else '') + \
                '%d peak(s) seen by one tile only (marked, possible artefact of the dongle)' % len(self.overlap_marks)
        if getattr(self, 'neighbours_skipped', 0):
            note = (note + '; ' if note else '') + \
                '%d tile(s) next to strong carriers not checked' % self.neighbours_skipped
        self.overload_note = note
        self.overload_warn = bool(still) or worst >= LOSS_WARN_DB
        self.unmeasurable = self.unmeasurable_bands(still)
        # V20.2: for the graph (shaded bands, image marks)
        spectrum = getattr(self.scanner, 'spectrum', None)
        if spectrum is not None:
            try:
                spectrum.loss_bands = [{'lo': float(lo), 'hi': float(hi), 'db': float(loss),
                                        'signal': float(c) if c is not None else 0.}
                                       for lo, hi, loss, c in self.sensitivity]
                spectrum.image_marks = [{'f': float(p), 'of': float(c), 'hidden': hidden}
                                        for p, _, c in images]
                # V21.2: products of the dongle (second-gain check)
                spectrum.product_marks = [{'f': float(c['f']), 'delta': float(c['delta'] or 0.),
                                           'drop': float(c['drop'])} for c in prods]
                spectrum.unmeasurable_bands = [{'lo': float(lo), 'hi': float(hi), 'clip': float(r)}
                                               for lo, hi, r in self.unmeasurable]
            except Exception:
                logger.exception('graph marks failed')
        if note:
            (logger.warning if self.overload_warn else logger.info)(
                'Sensitivity: %s (weak signals below that floor are not seen there)', note)

    def unmeasurable_bands(self, keys=None):
        """V20.4: [(lo_mhz, hi_mhz, clip_ratio), ...] - kept bands of the tiles
        that clipped even at the lowest gain (``keys``), joined where they
        touch. The dongle cannot measure there; the scan data is left as it
        is (WWB then keeps away from those frequencies)."""
        if keys is None:
            keys = [k for k, s in self.sample_sets.items()
                    if s.powers_low is not None and not s.neighbour
                    and getattr(s, 'clip_ratio', 0.) >= OVERLOAD_RATIO]
        if not keys:
            return []
        half = self._keep_ratio() * self._sample_rate()       # V22.13 (AUD-20)
        try:
            lo_r, hi_r = [float(v) * 1e6 for v in self.scanner.config.scan_range]
        except Exception:
            lo_r, hi_r = -1e18, 1e18
        groups = []
        for k in sorted(keys):
            r = float(getattr(self.sample_sets[k], 'clip_ratio', 0.) or 0.)
            lo, hi = max(k - half, lo_r), min(k + half, hi_r)
            if hi <= lo:
                continue
            if groups and lo <= groups[-1][1]:
                groups[-1][1] = max(groups[-1][1], hi)
                groups[-1][2] = max(groups[-1][2], r)
            else:
                groups.append([lo, hi, r])
        return [(lo / 1e6, hi / 1e6, r) for lo, hi, r in groups]

    @classmethod
    def _mhz_at(cls, spans, n=6):
        """V22.15: 'a-b, c-d MHz' or 'a-b, ... MHz and N more zone(s)' (the
        log said "... and 3 more MHz")."""
        text = cls._mhz_list(spans[:n], n) + ' MHz'
        if len(spans) > n:
            text += ' and %d more zone(s)' % (len(spans) - n)
        return text

    @staticmethod
    def _mhz_list(spans, n=6):
        """V20.4: 'a-b, c-d, ... and N more' (all zones were cut to 6 before)."""
        text = ', '.join('%.1f-%.1f' % (s[0], s[1]) for s in spans[:n])
        if len(spans) > n:
            text += ' and %d more' % (len(spans) - n)
        return text

    def _report_overload(self):
        def first(s):
            r = getattr(s, 'clip_ratio_first', None)
            return getattr(s, 'clip_ratio', 0.) if r is None else r
        bad = sorted((k, first(s)) for k, s in self.sample_sets.items()
                     if first(s) >= OVERLOAD_RATIO and not self._direct_overload(s))
        if not bad:
            return
        fixed = [k for k, s in self.sample_sets.items() if getattr(s, 'gain_drop', 0.) > 0
                 and not s.neighbour and getattr(s, 'clip_ratio', 0.) < OVERLOAD_RATIO]
        lowered = [s.nominal_drop or s.gain_drop for s in self.sample_sets.values()
                   if getattr(s, 'gain_drop', 0.) > 0 and not s.neighbour]
        nb = len(getattr(self, 'neighbours', None) or [])
        nb_text = ', %d neighbour tile(s) read again too' % nb if nb else ''
        rr = len(getattr(self, 'zone_rereads', None) or [])
        if rr:
            nb_text += ', %d with the gain of the zone' % rr
        still = [k for k, _ in bad if self.sample_sets[k].clip_ratio >= OVERLOAD_RATIO]
        self.overload = self._overload_spans(bad)          # all zones: data and marks stay
        # V23.1: tiles that hold an own line of the dongle (from the floor calibration) are
        # named apart and get no advice about the antenna
        other_bad, own_bad = self._split_own_line_tiles(bad)
        own_keys = {k for k, _ in own_bad}
        if fixed:
            drops = [self.sample_sets[k].nominal_drop or self.sample_sets[k].gain_drop for k in fixed]
            self.remeasured = sorted(fixed)
            where = self._mhz_at(self.overload)
            if not still:
                logger.info('Overload at %s: %d tile(s) measured again with %.0f-%.0f dB less gain%s '
                            '(levels right)', where, len(fixed), min(drops), max(drops), nb_text)
                return
        if own_bad:
            self._say_own_line_zones(own_bad)
            still = [k for k in still if k not in own_keys]
            if not other_bad or (lowered and not still):
                return
            bad = other_bad
        if lowered:
            where = self._mhz_at(self._overload_spans(bad) if own_bad else self.overload)
            bad_at = self._mhz_at(self.unmeasurable_bands(still))
            logger.warning('Overload at %s: %d tile(s) still clipped even with %.0f dB less gain '
                           '(at %s): move the antenna away from the transmitters', where,
                           len(still), max(lowered), bad_at)
            return
        spans = self._overload_spans(bad) if own_bad else self.overload
        logger.warning('Overload (signal too strong for the dongle) at %s, up to %.1f %% of samples '
                       'clipped: lower the gain or move the antenna away from transmitters',
                       self._mhz_at(spans),
                       100. * max(r for _, _, r in spans))

    def _own_lines_mhz(self):
        """V23.1: MHz of the own lines below 31 MHz that the floor calibration of the dongle
        in use knows (cleanup.find_profile); [] without a calibration or for a receiver
        that keeps none: then nothing is told apart."""
        sc = getattr(self, 'scanner', None)
        if sc is None:
            return []
        try:
            from wwb_scanner.scanner import cleanup
            prof, _ = cleanup.find_profile(sc.gain, sc.sample_rate)
            window = getattr(sc, 'window_size', None)
            if not prof and window:
                # V23.2: calibrations are per Window Size; the frequencies of the own lines
                # are the same at every window, so any calibration of this gain will do
                prof, _ = cleanup.find_profile(sc.gain, sc.sample_rate, window=window)
            if not prof:
                return []
            return [float(e[0]) for e in prof.get('hf_lines') or []
                    if float(e[0]) < cleanup.HF_BELOW_MHZ]
        except Exception:
            logger.debug('own lines for the overload report not known', exc_info=True)
            return []

    def _split_own_line_tiles(self, bad):
        """V23.1: ``bad`` [(center_hz, ratio)] -> (tiles without, tiles with an own line of the
        dongle in the kept part of the tile). A real strong signal in the same tile as an own
        line cannot be told from it by one reading: the text says so."""
        lines = self._own_lines_mhz()
        leak = {k for k in self.sample_sets if self.sample_sets[k].lo_leak_kept}   # V23.2
        if not lines and not leak:
            return list(bad), []
        try:
            fs = float(self.scanner.sample_rate)
        except Exception:
            fs = 2.4e6
        half = self._keep_ratio() * fs
        other, own = [], []
        for k, r in bad:
            (own if k in leak or any(abs(m * 1e6 - k) <= half for m in lines) else other).append((k, r))
        return other, own

    def _say_own_line_zones(self, own_bad):
        spans = self._overload_spans(own_bad)
        logger.info('Overload at %s: the own lines of the dongle (known from the calibration) clip '
                    'the input there, up to %.1f %% of samples; this is not caused by the antenna. '
                    'A strong real signal in the same zone cannot be told from them',
                    self._mhz_at(spans), 100. * max(r for _, _, r in spans))

    def _overload_spans(self, bad):
        """[(lo_mhz, hi_mhz, clip_ratio)] of the clipped tiles ``bad``
        [(center_hz, ratio), ...] (sorted), neighbours joined."""
        keys = sorted(self.sample_sets)
        steps = [b - a for a, b in zip(keys, keys[1:]) if b > a]
        step = min(steps) if steps else 1e6
        try:
            fs = float(self.scanner.sample_rate)
        except Exception:
            fs = 2.4e6
        half = self._keep_ratio() * fs                         # V22.13 (AUD-20)
        groups = []
        for k, r in bad:
            if groups and k - groups[-1][1] <= 2.5 * step:
                groups[-1][1] = k
                groups[-1][2] = max(groups[-1][2], r)
            else:
                groups.append([k, k, r])
        # V22.15: cut to the scan range (a scan from 0.5 MHz said "-0.4-1.4")
        try:
            lo_r, hi_r = [float(v) for v in self.scanner.config.scan_range]
        except Exception:
            lo_r, hi_r = -1e9, 1e9
        return [(max((a - half) / 1e6, lo_r), min((b + half) / 1e6, hi_r), r) for a, b, r in groups]

    def _report_rereads(self):
        """A receiver that reads again only one tile at a time (Airspy): the bands where the
        second reading lost sensitivity and the products found by the peak check, added to
        what _report_flagged_overload said."""
        if not (any(s.powers_low is not None for s in self.sample_sets.values())
                or getattr(self, 'peak_checks', None)):
            return
        note, warn = self.overload_note, self.overload_warn
        self._note_sensitivity()
        self.overload_note = '; '.join(t for t in (note, self.overload_note) if t)
        self.overload_warn = warn or self.overload_warn

    def _report_flagged_overload(self):
        """V23: a receiver without the whole second reading: the tiles that clipped are
        counted and named. Those not read again (the switch off, or no lower gain) are
        kept as measured. Whether clipping seen this way is a reliable sign of overload
        is not known for such a receiver."""
        self.sensitivity = []
        self.remeasured = sorted(k for k, s in self.sample_sets.items()
                                 if s.gain_drop > 0 and s.clip_ratio < OVERLOAD_RATIO)
        if self.remeasured:
            drops = [self.sample_sets[k].gain_drop for k in self.remeasured]
            logger.info('Overload: %d tile(s) measured again with %.0f-%.0f dB less gain (gain '
                        'steps of one receiver)', len(drops), min(drops), max(drops))
        bad = sorted((k, s.clip_ratio) for k, s in self.sample_sets.items() if s.overload)
        if not bad:
            return
        self.overload = self._overload_spans(bad)
        # kept with the scan: the verdict and the history read it there, not the status line
        spectrum = getattr(getattr(self, 'scanner', None), 'spectrum', None)
        if spectrum is not None:
            spectrum.overload_bands = [{'lo': float(lo), 'hi': float(hi), 'clip': float(r)}
                                       for lo, hi, r in self.overload]
        self.overload_warn = True
        kept = [k for k, _ in bad if not self.sample_sets[k].gain_drop > 0]
        if not kept:        # all read again and still clipped: _note_sensitivity says it
            return
        self.overload_note = ('%d tile(s) overloaded at %s, kept as measured: lower the gain '
                              'or move the antenna away' % (len(kept), self._mhz_at(self.overload)))
        logger.warning('Overload: %s (up to %.1f %% of samples clipped)', self.overload_note,
                       100. * max(r for _, r in bad))

    @staticmethod
    def _direct_overload(s):
        """A tile read past the tuner, not one clipped by the leak of the oscillator (V23.2)."""
        return getattr(s, 'direct_sampling', False) and not getattr(s, 'lo_leak_kept', False)

    def _report_direct_overload(self):
        """Clipped tiles read in direct sampling: named apart, without advice about the gain."""
        bad = sorted((k, s.clip_ratio) for k, s in self.sample_sets.items()
                     if self._direct_overload(s) and s.clip_ratio >= OVERLOAD_RATIO)
        if not bad:
            return
        spans = self._overload_spans(bad)
        self.overload = self.overload + spans
        spectrum = getattr(getattr(self, 'scanner', None), 'spectrum', None)
        if spectrum is not None:
            spectrum.overload_bands = list(getattr(spectrum, 'overload_bands', None) or []) + [
                {'lo': float(lo), 'hi': float(hi), 'clip': float(r), 'direct': True} for lo, hi, r in spans]
        text = ('%d tile(s) overloaded at %s in direct sampling, kept as measured: the gain setting does not act '
                'there, move the antenna away from the transmitters' % (len(bad), self._mhz_at(spans)))
        self.overload_note = (self.overload_note + '; ' if self.overload_note else '') + text
        self.overload_warn = True
        logger.warning('Overload: %s (up to %.1f %% of samples clipped)', text,
                       100. * max(r for _, r in bad))

    def report_pll(self):
        sc = getattr(self, 'scanner', None)
        rx = receiver_of(sc) if sc is not None else None
        try:
            stats = rx.pll_stats() if rx is not None else None
        except Exception:
            stats = None
        if stats is not None:
            events.console('tuner PLL: locked late %d times, not locked %d times' % stats)
        try:
            i2c = rx.i2c_stats() if rx is not None else None
        except Exception:
            i2c = None
        if i2c is not None:
            # V20.6 / DLL scanner-v5: tuner I2C transfers tried again (and lost)
            events.console('tuner I2C: %d transfer(s) retried, %d failed after retries' % i2c)
    def stop(self):
        if self.scanning.is_set():
            self.scanning.clear()
            self.stopped.wait()
    def cancel(self):
        if self.scanning.is_set():
            self.scanning.clear()
            self.stopped.wait()
    def on_sample_set_processed(self, sample_set):
        with self._insert_lock:
            self.processed_keys.add(sample_set.center_frequency)
            self.reopened_in_row = 0
            self.scanner.on_sample_set_processed(sample_set)
    def _serialize(self):
        return {'sample_sets':
            {k: v._serialize() for k, v in self.sample_sets.items()},
        }
    def _deserialize(self, **kwargs):
        for key, val in kwargs.get('sample_sets', {}).items():
            sample_set = SampleSet.from_json(val, collection=self)
            self.sample_sets[key] = sample_set
