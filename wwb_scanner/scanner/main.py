# Copyright (c) 2015-2019 Matthew Reid. Changed since 2026-11-01 by IharBild and contributors, see CHANGELOG.md.
# SPDX-License-Identifier: GPL-2.0-only
import threading
import os
import subprocess
import sys
import time

import numpy as np

import logging
logger = logging.getLogger(__name__)

from wwb_scanner.limits import MAX_FREQ_MHZ

# The R828D tuner in the RTL-SDR Blog V4 cannot lock its PLL above this.
MAX_TUNER_FREQ_HZ = int(MAX_FREQ_MHZ * 1000000)

from wwb_scanner.core import JSONMixin
from wwb_scanner import events, models
from wwb_scanner.receivers import as_receiver
events.install_log_bridge()       # V22.1: status records -> events
from wwb_scanner.scanner.sdrwrapper import SdrWrapper, usb_transfer_failed
from wwb_scanner.scanner.config import ScanConfig, tile_samples, window_size_for
from wwb_scanner.scanner.sample_processing import (
    tile_keep,
    other_profile,
    SampleCollection,
    WINDOW_TYPES,
)
from wwb_scanner.scan_objects import Spectrum

def mhz_to_hz(mhz):
    return mhz * 1000000.0
def hz_to_mhz(hz):
    return hz / 1000000.0

def get_freq_resolution(nfft, fs):
    freqs = np.fft.fftfreq(nfft, 1/fs)
    freqs = np.fft.fftshift(freqs)
    r = np.unique(np.diff(np.around(freqs)))
    if r.size != 1:
        # V18.1: float rounding of the FFT bins (e.g. 2.048 MHz / 96), not an
        # error; at ERROR level it would open the error dialog in the window
        logger.debug(f'frequency resolution not unique (rounding): {r}')
        return r.mean()
    return r[0]

def grid_start_hz(start_hz, bin_hz, grid_hz=25000.):
    """V23.5 (expert review DSP-6): ``start_hz`` moved down to the 25 kHz grid when the bins of the scan are
    25 kHz wide (the points lie at tile centre + k x bin; a Start such as 470.010 put every point 10 kHz off the
    grid of WWB, up to -1.4 dB for a narrow carrier). Other bin widths: unchanged."""
    if not bin_hz or abs(bin_hz - grid_hz) / grid_hz > 1e-4:
        return start_hz
    return int(start_hz // int(grid_hz) * int(grid_hz))


def grid_start_of(scanner, start_hz):
    """V23.5 (DSP-6): the first tile centre of ``scanner`` on the 25 kHz grid (see grid_start_hz); the start
    unchanged for an object without settings (test doubles)."""
    try:
        rs = float(scanner.config.sampling.get('sample_rate') or 2.4e6)
        bin_hz = rs / float(scanner.window_size)
    except (AttributeError, TypeError, ValueError, ZeroDivisionError):
        return start_hz
    return grid_start_hz(start_hz, bin_hz)


def tile_step(rs, overlap, nfft, keep):
    """(step of the tile centres in MHz, equal spacing) for these settings. One place
    for the scan and for the window, which must know the step of the next scan to say
    whether a floor calibration fits it."""
    # the exact bin width, also when it is not a whole number of Hz (window 512 at 2.4 MS/s,
    # 2.56 MS/s): the points of all tiles lie on one grid (SampleSet.on_grid)
    resolution = rs / nfft
    keep_ratio, center_gap = keep
    # V23: a gap below 0 says there is no DC spike: no tile has to cover the centre of its
    # neighbour, and the Overlap Ratio is of the whole sample rate, not of half of it
    spike = center_gap >= 0
    step_size = rs / 2. * overlap if spike else rs * overlap
    # Each tile keeps +-KEEP_RATIO*rs around its centre but not +-GAP at
    # the centre (DC spike). The neighbour tile must cover that gap, so
    # the step may not exceed KEEP*rs - GAP (0.9 MHz at 2.4 MS/s);
    # Overlap Ratio 0.8 gave holes next to the tile centres.
    reach = keep_ratio * rs - center_gap if spike else 2 * keep_ratio * rs
    max_step = (reach // resolution) * resolution
    if step_size > max_step:
        logger.warning('Overlap Ratio %s gives holes in the scan; step limited to %.3f MHz',
                       overlap, max_step / 1e6)
        step_size = max_step
    if step_size < resolution:
        # Overlap Ratio 0 gave step 0: the tile list never ended (hang)
        logger.warning('Overlap Ratio %s is too small; step set to %.4f MHz',
                       overlap, resolution / 1e6)
        step_size = resolution
    # whole bins, so that every tile falls on the grid of the first one (audit 22.12.2026, A-1:
    # with "not equal spacing" the overlaps were thrown away instead of averaged)
    step_size = max(1, int(step_size / resolution + 1e-9)) * resolution
    return hz_to_mhz(step_size), True


def _bin_hz(scanner):
    """Width of one point of the scan; 0 without settings (test doubles)."""
    try:
        return float(scanner.sample_rate) / scanner.window_size
    except (AttributeError, TypeError, ValueError, ZeroDivisionError):
        return 0.


def tile_reach_hz(scanner):
    """How far above its centre a tile has points, for a receiver without a DC spike
    (V23: its tiles are further apart than that, so the end of a range can need one
    more tile); None for the others, whose step is always below the reach."""
    p = other_profile(scanner)
    if p is None or p.has_dc_spike:
        return None
    keep = tile_keep(scanner.sampling_config, p)[0]
    return int(keep * scanner.sample_rate
               - get_freq_resolution(scanner.window_size, scanner.sample_rate))


def tile_period(rs, overlap, nfft, keep):
    """The tile step in points of the scan (what a floor calibration is made for)."""
    step_mhz = tile_step(rs, overlap, nfft, keep)[0]
    return int(round(step_mhz * 1e6 / get_freq_resolution(nfft, rs)))

# V22.14 (ORCH-03): how often one scan with a gain per band opens a dongle anew
# after USB errors between the bands (probe, setting the gain)
MAX_SCAN_REOPENS = 3


STEP_FAILED_TEXT = ('A step after the last tile failed: the scan is kept without it (see the log). '
                    'Scan again before you rely on it.')

class ScanFailed(Exception):
    """V22.8: the scan can not give a result; the text says why (for the
    user, without a traceback in the log)."""

class ScanSettingsError(ScanFailed, ValueError):
    """V22.8: settings that can not be scanned (ScanConfig.check)."""

class NoDongle(ScanFailed, AttributeError):
    """V22.9 (external audit P3-15): something that needs the open dongle
    (the step of the tiles needs its real sample rate) without one. An
    AttributeError too, so ``getattr(scanner, ..., default)`` still works."""

class ScannerBase(JSONMixin):
    WINDOW_TYPES = WINDOW_TYPES
    def __init__(self, **kwargs):
        self._running = threading.Event()
        self._stopped = threading.Event()
        self.stop_requested = False     # V21.1: set by request_stop()
        # V22.8 (external audit A6): Stop while the dongle is being opened
        # (~1.6 s on the PC) is kept; the lock makes "check Stop, then run"
        # one step against request_stop()
        self._stop_lock = threading.Lock()
        self._run_begun = False
        self.stopped_early = False      # Stop came before the first tile
        self._current_freq = None
        self._progress = 0.
        self._phase = ''
        # V22.0 (audit 16.11, items 1-2): no settings given -> the tested
        # defaults of scanner/config.py. Before, the settings of the last
        # scan were read from the history database, so the result of a scan
        # depended on what had been scanned before.
        ckwargs = kwargs.get('config')
        if isinstance(ckwargs, ScanConfig):
            self.config = ckwargs
        else:
            self.config = ScanConfig(ckwargs or {})
        # V22.0: where a finished scan is saved. 'default' = the history of
        # the program (utils/dbstore.py); None = not saved (tools, tests).
        self.history = kwargs.get('history', 'default')
        # V22.1: what happens during the scan (wwb_scanner/events.py)
        self.events = kwargs.get('events') or events.bus
        self.device_config = self.config.device
        self.sampling_config = self.config.sampling
        if 'spectrum' in kwargs:
            self.spectrum = Spectrum.from_json(kwargs['spectrum'])
        else:
            self.spectrum = Spectrum()
        self.spectrum.scan_config = self.config
        if not kwargs.get('__from_json__'):
            self.sample_collection = SampleCollection(scanner=self)
    @property
    def current_freq(self):
        return self._current_freq
    @current_freq.setter
    def current_freq(self, value):
        self._current_freq = value
        if value is not None:
            f_min, f_max = self.config.scan_range
            # V18.1 (audit 2.2): a range of one point
            self.progress = (value - f_min) / (f_max - f_min) if f_max > f_min else 0.
        self.on_current_freq(value)
    def on_current_freq(self, value):
        pass
    @property
    def progress(self):
        return self._progress
    @progress.setter
    def progress(self, value):
        if value == self._progress:
            return
        self._progress = value
        self.on_progress(value)
        self.events.emit('progress', value=value)
    def on_progress(self, value):
        pass
    @property
    def phase(self):
        return self._phase
    def set_phase(self, text):
        """V23.1: what the program does after the last tile was read (the
        window showed "0:01 left" for a minute and nobody knew why). '' = the
        scan itself. The watchdog is told too: a new phase is a sign of life."""
        from wwb_scanner.scanner import watchdog
        watchdog.beat()
        if text == self._phase:
            return
        self._phase = text
        self.on_phase(text)
        self.events.emit('phase', text=text)
    def on_phase(self, text):
        pass
    @property
    def segments(self):
        """V18: the ranges of this scan, [(lo, hi)] MHz. Several when
        config.scan_ranges lists them (bands of the chosen systems),
        otherwise the one scan_range."""
        from wwb_scanner import bands
        rs = bands.parse_ranges(self.config.get('scan_ranges'))
        if rs:
            # another receiver has its own lower limit; the RTL-SDR dongle
            # reaches down to 0.5 MHz (the default of scan_segments)
            fn = getattr(self.config, 'other_profile', None)
            other = None if fn is None else fn()
            limit = {} if other is None else {'lo_limit': other.freq_min_hz / 1e6}
            segs, outside = bands.scan_segments(rs, **limit)
            if len(segs) > 1:
                return segs
            if len(segs) == 1:
                return [segs[0]]
        lo, hi = self.config.scan_range
        return [(float(lo), float(hi))]
    @property
    def multi_range(self):
        return len(self.segments) > 1
    def range_text(self):
        segs = self.segments
        if len(segs) == 1:
            return '%.1f-%.1f MHz' % segs[0]
        return '%d ranges (%s MHz)' % (len(segs), ', '.join('%g-%g' % s for s in segs))
    def build_sample_sets(self):
        try:
            segs = self.segments
        except AttributeError:      # a bare object in old tests
            segs = []
        if len(segs) > 1:
            return self._build_multi_range(segs)
        freq,  end_freq = self.config.scan_range
        # V20.8: say what is wrong with the range instead of an empty scan
        # (End below Start) or 'cannot convert float NaN to integer'
        try:
            lo_ok, hi_ok = float(freq), float(end_freq)
        except (TypeError, ValueError):
            lo_ok = hi_ok = float('nan')
        if not (np.isfinite(lo_ok) and np.isfinite(hi_ok)):
            raise ValueError('the scan range must be two numbers in MHz (got %r - %r)' % (freq, end_freq))
        if hi_ok <= lo_ok:
            raise ValueError('End frequency %g MHz must be above Start frequency %g MHz' % (hi_ok, lo_ok))
        sample_collection = self.sample_collection
        # Centre frequencies are counted in whole Hz. Adding a float step
        # again and again (in MHz) piles up rounding errors, and then the
        # same frequency measured by two tiles no longer looks the same.
        step_hz = int(round(mhz_to_hz(self.step_size)))
        if step_hz <= 0:
            raise ValueError('tile step must be above 0 (check Overlap Ratio)')
        freq_hz = g0 = self.grid_origin_hz = grid_start_of(self, int(round(mhz_to_hz(freq))))
        step_exact = mhz_to_hz(self.step_size)      # not always a whole number of Hz
        n = 0
        end_hz = int(round(mhz_to_hz(end_freq)))
        reach = tile_reach_hz(self)
        while freq_hz <= end_hz or (reach is not None and freq_hz - step_hz + reach < end_hz):
            if freq_hz > MAX_TUNER_FREQ_HZ:
                if end_hz > MAX_TUNER_FREQ_HZ:
                    # only when the user asked for more (shown in the window)
                    logger.warning('The dongle reaches only %.0f MHz: scan ends there',
                                   MAX_TUNER_FREQ_HZ / 1e6)
                break
            sample_collection.build_sample_set(float(freq_hz))
            n += 1
            freq_hz = g0 + int(round(n * step_exact))
        if n == 1 and reach is None and end_hz - int(round(mhz_to_hz(freq))) >= _bin_hz(self):
            # audit 22.12.2026, B-1: a range of one tile has the DC gap of that tile at its Start;
            # a neighbour covers it (a range narrower than a bin stays an error)
            other = freq_hz if freq_hz <= MAX_TUNER_FREQ_HZ else g0 - int(round(step_exact))
            sample_collection.build_sample_set(float(other))
    def _build_multi_range(self, segs):
        """V18: tiles for several ranges. All tile centres lie on one grid
        that starts at the first range, so the tile ripple has the same
        phase everywhere (clean scan works as for one range). Tiles in
        the gaps between the ranges are not measured."""
        self.config.scan_range = [segs[0][0], segs[-1][1]]
        step_hz = int(round(mhz_to_hz(self.step_size)))
        if step_hz <= 0:
            raise ValueError('tile step must be above 0 (check Overlap Ratio)')
        g0 = self.grid_origin_hz = grid_start_of(self, int(round(mhz_to_hz(segs[0][0]))))
        step_exact = mhz_to_hz(self.step_size)
        centres = set()
        for lo, hi in segs:
            k0 = (int(round(mhz_to_hz(lo))) - g0) // step_hz
            k1 = (int(round(mhz_to_hz(hi))) - g0) // step_hz
            reach = tile_reach_hz(self)
            if reach is not None and g0 + k1 * step_hz + reach < int(round(mhz_to_hz(hi))):
                k1 += 1
            elif reach is None and k0 == k1:
                k1 += 1                    # audit 22.12.2026, B-1: the neighbour of a single tile
            for k in range(k0, k1 + 1):
                centres.add(g0 + int(round(k * step_exact)))
        for c in sorted(centres):
            if c > MAX_TUNER_FREQ_HZ:
                logger.warning('The dongle reaches only %.0f MHz: scan ends there',
                               MAX_TUNER_FREQ_HZ / 1e6)
                break
            self.sample_collection.build_sample_set(float(c))
        logger.info('scan of %s: %d tiles', self.range_text(), len(centres))
    def _begin_run(self):
        """V22.8: the start of a run. The same Scanner run again starts with
        a clean Stop state (before, ``_stopped`` stayed set for ever)."""
        with self._stop_lock:
            if self._stopped.is_set():
                self._stopped.clear()
                self.stop_requested = False
                self.stopped_early = False
            self._run_begun = True
    def _set_running(self, running):
        """V22.8 (audit A6): ``running.set()`` unless Stop came first (then
        False). One step under the lock, so a Stop in between is not lost."""
        with self._stop_lock:
            if self.stop_requested:
                return False
            running.set()
            return True
    def _stopped_before_start(self):
        logging.getLogger('wwb_scanner.status').info(
            'Scan %s stopped before the first tile: nothing measured', self.range_text())
    def run_scan(self):
        """Never raises: an error ends the scan (what was measured is kept),
        so the window does not stay in the "running" state."""
        self._begin_run()
        running = self._running
        self.error = None
        self.step_failed = False        # a step after the last tile (SampleCollection._after_tiles)
        try:
            self._check_ranges()
            self._run_scan(running)
            if self.step_failed:        # last, so that "Scan done" does not replace it
                logging.getLogger('wwb_scanner.status').warning(STEP_FAILED_TEXT)
        except Exception as exc:
            self.error = exc
            # shown in the window (status line + dialog) and in the log file
            logger.error('Scan failed: %s', exc, exc_info=not isinstance(exc, ScanFailed))
            events.console('!!! Scan failed: %r' % (exc,))
        finally:
            running.clear()
            self.sample_collection.stopped.set()
            self._stopped.set()
    def _check_ranges(self):
        """V22.8 (external audit B7): the core checks the limits of the dongle
        itself (the window and the service do it too); other problems of the
        range are named by build_sample_sets as before."""
        why = (self.config.unavailable() or self.config.out_of_range() or
               self.config.settings_problem())
        if why:
            raise ScanSettingsError(why)
        for text in self.config.warnings():     # V22.9 (external audit P3-14)
            logging.getLogger('wwb_scanner.status').warning(text)
    def _nothing_measured(self, coll):
        """V22.8 (external audit B7): a scan without a single measured point
        is an error, not a finished scan (it was saved as one)."""
        why = getattr(coll, 'abort_reason', '') or ''
        if why:
            return ScanFailed('The scan measured nothing: %s' % why)
        if getattr(coll, 'aborted', False):
            return ScanFailed('The scan measured nothing: the dongle stopped answering. Unplug it, '
                              'plug it back in and start again')
        return ScanFailed('The scan measured nothing: no tile gave data (tuner not locked or USB '
                          'errors, see the log). Unplug the dongle, plug it back in and start again')
    def _run_scan(self, running):
        t_start = time.monotonic()
        self.build_sample_sets()
        self.events.emit('scan_started', name=self.spectrum.name, ranges=[list(s) for s in self.segments],
                         tiles=len(self.sample_collection.sample_sets))
        if not self._set_running(running):
            self._stopped_before_start()
            return
        self.sample_collection.scan_all_freqs()
        self.sample_collection.stopped.wait()
        # V21.1 (audit B5): a scan ended by Stop is finished like any other
        # (cropped to the range, cleaned, saved to the history) - it was left
        # as a raw piece that reached beyond the range and could be exported.
        stopped_by_user = bool(self.stop_requested)
        if stopped_by_user and (self.config.get('gain_calibration') or
                                not self.spectrum.sample_data.size):
            logging.getLogger('wwb_scanner.status').info(
                'Scan %s stopped%s', self.range_text(),
                '' if self.spectrum.sample_data.size else ' before the first tile: nothing measured')
            return
        if not self.spectrum.sample_data.size:
            raise self._nothing_measured(self.sample_collection)
        if running.is_set() or stopped_by_user:
            t0 = time.monotonic()
            events.console('scan finished, cropping...')
            self.crop_spectrum()
            # V22.14 (AUD23-09): End 500.001 above Start 500 gave a "finished"
            # scan of 0 points - the check above ran before the cropping
            if not self.spectrum.sample_data.size:
                coll = self.sample_collection
                if stopped_by_user:
                    logging.getLogger('wwb_scanner.status').info(
                        'Scan %s stopped: nothing measured inside the range', self.range_text())
                    return
                if getattr(coll, 'aborted', False) or getattr(coll, 'missing_tiles', None):
                    raise self._nothing_measured(coll)
                raise ScanFailed('The scan has no point inside %s MHz: the range is narrower than '
                                 'the spacing of the points. Make it wider.'
                                 % ', '.join('%g-%g' % s for s in self.segments))
            clean_note = ''
            try:
                clean_note = self.apply_cleanup()
            except Exception:
                logger.exception('clean scan failed, the scan is kept as measured')
            if self.history is not None:
                events.console('cropped in %.1f s, saving...' % (time.monotonic() - t0))
                self.save_to_dbstore()
                # V22.14 (audit rel-04): "saved" only when it was saved
                events.console('%s, total %.1f s' % (
                    'saved' if self.history_error is None else 'not saved', time.monotonic() - t0))
            what = self.range_text()
            coll = self.sample_collection
            if stopped_by_user and not getattr(coll, 'aborted', False):
                done = len(getattr(coll, 'processed_keys', ()))
                total = len(coll.sample_sets)
                sd = self.spectrum.sample_data
                logging.getLogger('wwb_scanner.status').info(
                    'Scan %s stopped after %.0f s at %.1f MHz (%d of %d tiles), measured part kept%s',
                    what, time.monotonic() - t_start,
                    float(np.max(sd['frequency'])) if sd.size else 0., done, total, clean_note)
            elif getattr(coll, 'aborted', False):
                # V22.8: the reason when the scan knows it (the gain did not come back)
                reason = getattr(coll, 'abort_reason', '') or 'dongle error'
                logging.getLogger('wwb_scanner.status').warning(
                    'Scan %s stopped after %.0f s (%s), measured part kept',
                    what, time.monotonic() - t_start, reason)
            elif getattr(coll, 'missing_tiles', None):
                # V22.8 (external audit B7): a gap in the scan is a warning
                # (it was an info line): WWB shows a straight line there
                logging.getLogger('wwb_scanner.status').warning(
                    'Scan %s done in %.0f s, %d tile(s) without data: the scan has a gap at %s MHz%s',
                    what, time.monotonic() - t_start, len(coll.missing_tiles),
                    ', '.join('%.1f' % (k / 1e6) for k in sorted(coll.missing_tiles)[:4]) +
                    (' ...' if len(coll.missing_tiles) > 4 else ''),
                    self._model_note()[0] + self._reopen_note(coll))
            else:
                # V20: a band that lost sensitivity next to a strong signal is
                # named in the last message (it stays in the status line)
                note = getattr(coll, 'overload_note', '')
                st = logging.getLogger('wwb_scanner.status')
                limit, warn = self._model_note()
                warn = warn or bool(note and getattr(coll, 'overload_warn', False))
                (st.warning if warn else st.info)(
                    'Scan %s done in %.0f s%s%s%s', what, time.monotonic() - t_start, clean_note,
                    ('; ' + note) if note else '', limit + self._reopen_note(coll))
    @staticmethod
    def _reopen_note(coll):
        """17.12.2026: the dongle that was opened again after a USB error is named in the
        status line, so a cable or a port that drops is noticed before it ends a scan."""
        n = getattr(coll, 'reopened', 0)
        return '; USB reopened %d time(s)' % n if isinstance(n, int) and n else ''
    def _model_note(self):
        """V22.15: (note for the last line of the scan, it is a warning)."""
        model = getattr(getattr(self, 'sdr_wrapper', None), 'model', None)
        text = models.result_note(model, self.segments)
        return text, bool(text)
    def request_stop(self, before_run=False):
        """V21.1 (audit B4): ask the scan to end and return at once. The scan
        thread finishes the tile it is reading (a hanging USB read: up to
        READ_TIMEOUT), then crops, cleans and saves what was measured.
        Returns False when no scan is running.
        V22.8 (external audit A6): a Stop while the scan is starting (the
        dongle is being opened, ~1.6 s on the PC) is kept, and the scan ends
        before its first tile; before, it was lost and the whole range was
        scanned.
        ``before_run`` (C-8): a pass of Max hold whose run has not begun keeps the request too."""
        with self._stop_lock:
            if before_run and not self._run_begun:
                self.stop_requested = True
                self.stopped_early = True
                return True
            if self._running.is_set():
                self.stop_requested = True
                self._running.clear()
                self.sample_collection.scanning.clear()     # as cancel(), without waiting
                return True
            if self._run_begun and not self._stopped.is_set():
                self.sample_collection.scanning.clear()
                # V22.14 (audit rel-03): a second Stop of a running scan also
                # comes here, and it is not a Stop during the start
                if not self.stop_requested:
                    self.stop_requested = True
                    self.stopped_early = True
                    logger.info('Stop while the scan is starting: it ends before the first tile')
                return True
            return False
    def stop_scan(self):
        """Stop and wait until the scan thread is done (scripts, tests)."""
        if not self.request_stop():
            # not started yet or already finished: nothing to wait for
            # (waiting here used to hang forever before the first scan)
            return
        self._stopped.wait()
    def apply_cleanup(self):
        """V17 clean scan (tile ripple, own spurs, floor shape). The values as
        measured are kept in spectrum.raw_dbFS (saved with the scan).
        Returns a short note for the status line."""
        spectrum = self.spectrum
        try:
            from wwb_scanner.scan_objects.peak import intermittent_note
            note = intermittent_note(spectrum)          # V23.5 (DSP-2): only the log, nothing changes
            if note:
                logger.info(note)
        except (ValueError, TypeError, AttributeError):
            logger.exception('peak per tile: note not made')
        if getattr(spectrum, 'image_originals', None) is not None:
            # V22.14 (audit RF-01): hidden images stay in the values as measured,
            # also when no cleaning follows
            with spectrum.data_update_lock:
                sd = spectrum.sample_data
                spectrum.raw_dbFS = measured_levels(
                    spectrum, np.asarray(sd['frequency'], dtype=np.float64),
                    np.asarray(sd['dbFS'], dtype=np.float64))
        pc = self.config.processing
        want_r = bool(pc.get('clean_ripple'))
        want_s = bool(pc.get('clean_spurs'))
        want_f = bool(pc.get('clean_floor'))
        other = other_profile(self)
        if other is not None and not other.has_rtl_artifacts:
            # V23: tile ripple, own spurs and their lines are those of the RTL-SDR
            want_r = want_s = False
        own = self._own_lines(other)
        # V23: the switch for own spurs also hides the receiver's own lines
        hide = other is not None and bool(other.own_line_grid_mhz) and bool(pc.get('clean_spurs'))
        if not (want_r or want_s or want_f or hide):
            if own:
                spectrum.cleanup_info = {'own_lines': own}
            return own_lines_note(own)
        from wwb_scanner.scanner import cleanup
        spectrum = self.spectrum
        sd = spectrum.sample_data
        if sd.size < 50:
            return ''
        f = np.asarray(sd['frequency'], dtype=np.float64)
        y = np.asarray(sd['dbFS'], dtype=np.float64)
        bin_mhz = float(np.median(np.diff(f)))
        period = self.step_size / bin_mhz if bin_mhz > 0 else 0
        if abs(period - round(period)) > 0.01:
            want_r = False
        period = int(round(period))
        profile, why = None, ''
        spur_profile = None
        if want_f or hide:
            profile, why = cleanup.find_profile(self.gain, self.sample_rate, period, self.window_size)
        elif want_s:
            # V20.9: how strong the own spurs are without antenna (hiding limit)
            spur_profile = cleanup.find_profile(self.gain, self.sample_rate, period, self.window_size)[0]
        default = None
        if abs(self.sample_rate - cleanup.DEFAULT_RIPPLE_FS) < 1 and \
                abs(self.step_size * 1e6 - cleanup.DEFAULT_RIPPLE_STEP_HZ) < 1:
            default = cleanup.DEFAULT_RIPPLE_DB
        start = float(self.config.scan_range[0])
        self.set_phase('Cleaning the scan...')
        y_in, hidden, excess = y, [], {}
        if hide and profile is not None:
            y_in, hidden, own = cleanup.hide_own_lines(
                f, y, own, profile.get('meta', {}).get('own_lines_cal'),
                other.own_line_fixed_grid_mhz, excess)
            # 17.12.2026: a line louder than it was in the calibration is pickup of the antenna
            own = [e + [excess[e[0]]] if e[0] in excess else e for e in own]
        yc, info = cleanup.clean(f, y_in, start, period, profile=profile, ripple=want_r,
                                 spurs=want_s, flatten=want_f, default_ripple=default,
                                 spur_profile=spur_profile)
        serial = getattr(getattr(self, 'sdr_wrapper', None), 'serial', None)
        if serial is not None:
            info['dongle'] = serial         # V22.4: whose calibrations were used
        model = getattr(getattr(self, 'sdr_wrapper', None), 'model', None)
        if model is not None:
            info['dongle_model'] = model.key    # V22.15
            warnings = models.scan_warnings(model, self.segments)
            if warnings:
                info['model_warnings'] = warnings
        if (info.get('hf') or {}).get('unknown'):
            # V22.14: the gain without a calibration from 0.5 MHz
            info['hf']['no_calibration'] = [round(float(self.gain), 1)]
        if profile is not None:
            info['calibration'] = profile.get('meta', {}).get('created')
            if profile.get('leaks'):
                # V20.9: outside signals found in the calibration, left out of the floor shape
                info['calibration_leaks'] = profile['leaks']
        if why and want_f:
            info['floor_skipped'] = why
        if hide and profile is None:
            # V23.6: the receiver's own lines are hidden only with a floor calibration - say so
            info['own_lines_not_hidden'] = why or 'no floor calibration'
        if own:
            info['own_lines'] = own
        if hidden:
            info['own_lines_hidden'] = hidden
        if pc.get('export_spurs_raw', True) is not False and (
                info.get('spurs_removed') or info.get('own_lines_hidden') or info.get('comb') or
                (info.get('hf') or {}).get('hidden')):
            # V23.5 (DSP-1, decision of 17.12.2026): the files for WWB / WSM keep what the screen hides
            try:
                yu, _ = cleanup.clean(f, y, start, period, profile=profile, ripple=want_r, spurs=False,
                                      flatten=want_f, default_ripple=default, spur_profile=spur_profile)
                up = np.flatnonzero(np.asarray(yu) - np.asarray(yc) > 0.05)
                if up.size:
                    info['unhidden'] = [[round(float(f[i]), 4), round(float(yu[i]), 1)] for i in up[:50000]]
            except (ValueError, TypeError, IndexError):
                logger.exception('hidden spurs for the export files: not made')
        with spectrum.data_update_lock:
            spectrum.raw_dbFS = measured_levels(spectrum, f, y)
            spectrum.cleanup_info = info
            sd.data['dbFS'] = yc
            sd.data['magnitude'] = cleanup.from_db(yc)
        spectrum.set_data_updated()
        parts = []
        if info.get('spurs'):
            parts.append('%d own spurs hidden' % len(info.get('spurs_removed') or []))
            kept = info.get('spurs_kept') or []
            if kept:
                # V20.9: too strong for an own spur - may be a transmitter
                parts.append('kept on the spur grid: %s MHz' % ', '.join(
                    '%.3f (+%.0f dB)' % (k[0], k[1]) for k in kept[:4]) +
                    (' and %d more' % (len(kept) - 4) if len(kept) > 4 else ''))
            parts += hf_note_parts(info)
            parts += comb_note_parts(info)
            parts += skipped_note_parts(info)
        if info.get('ripple'):
            parts.append('tile ripple')
        if info.get('flatten'):
            parts.append('floor levelled')
        if hidden:
            parts.append('%d own lines hidden' % len(hidden))
        note = ' (clean: %s)' % ', '.join(parts) if parts else ''
        if why and want_f:
            note += '; floor not levelled: %s' % why
        if info.get('own_lines_not_hidden'):
            note += '; own lines of the receiver not hidden (no floor calibration)'
        logger.info('clean scan: %s', info)
        return note + own_lines_note(own)
    def _own_lines(self, other):
        """Lines on the receiver's own grid in the measured scan (before cleaning)."""
        sd = self.spectrum.sample_data
        if other is None or not other.own_line_grid_mhz or sd.size < 50:
            return []
        from wwb_scanner.scanner import cleanup
        return cleanup.own_grid_lines(np.asarray(sd['frequency'], dtype=np.float64),
                                      np.asarray(sd['dbFS'], dtype=np.float64),
                                      other.own_line_grid_mhz)
    def crop_spectrum(self):
        # tiles reach about 1.2 MHz beyond the requested range
        f_min, f_max = self.config.scan_range
        self.spectrum.crop(f_min, f_max)
        segs = self.segments
        if len(segs) > 1:
            # V18: nothing between the ranges (tile edges reach into the gaps)
            self.spectrum.keep_ranges(segs)
    def save_to_dbstore(self):
        """The eid of the saved scan; None when it is not saved. V22.9
        (external audit P3-03): a history that can not be written (locked by
        another program, the file held by an antivirus) is a warning - the
        scan stays in the window and can be exported."""
        if self.history is None:
            return None
        self.history_error = None
        try:
            return self.spectrum.save_to_dbstore(None if self.history == 'default' else self.history)
        except Exception as exc:
            self.history_error = exc
            logger.debug('saving to the history failed', exc_info=True)
            logging.getLogger('wwb_scanner.status').warning(
                'The scan is not saved to the history (%s). It stays in the window: export it '
                'if you need it', exc)
            return None
    def _serialize(self):
        d = dict(
            config=self.config._serialize(),
            spectrum=self.spectrum._serialize(),
            sample_collection=self.sample_collection._serialize(),
        )
        return d
    def _deserialize(self, **kwargs):
        data = kwargs.get('sample_collection')
        self.sample_collection = SampleCollection.from_json(data, scanner=self)

def measured_levels(spectrum, f, y):
    """``y`` (levels at ``f`` MHz) with the values as measured at the points
    where images of strong carriers were hidden (spectrum.image_originals)."""
    out = np.array(y, dtype=np.float64)
    orig = getattr(spectrum, 'image_originals', None)
    if orig is None or out.size == 0:
        return out
    fo, yo = orig
    f = np.asarray(f, dtype=np.float64)
    i = np.clip(np.searchsorted(f, fo - 1e-7), 0, f.size - 1)
    hit = np.abs(f[i] - fo) < 1e-6
    out[i[hit]] = yo[hit]
    return out


_CAFFEINATE = '/usr/bin/caffeinate'
_caffeinate_process = {'p': None}
_caffeinate_lock = threading.Lock()


def _caffeinate(on):
    """macOS: no idle sleep while a scan runs. ``-w`` ends the helper together with this
    process, so a crash never leaves a Mac that does not go to sleep."""
    with _caffeinate_lock:
        p = _caffeinate_process['p']
        try:
            if on:
                if p is None or p.poll() is not None:
                    _caffeinate_process['p'] = subprocess.Popen(
                        [_CAFFEINATE, '-i', '-w', str(os.getpid())], stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
            _caffeinate_process['p'] = None
            if p is not None and p.poll() is None:
                p.terminate()
                p.wait(2)
            return True
        except (OSError, subprocess.SubprocessError):
            logger.warning('keep_awake: caffeinate did not work, the Mac may go to sleep during the scan',
                           exc_info=True)
            return False


def keep_awake(on):
    """V20.5.2: Windows must not go to sleep during a scan. On the user's
    laptop two unattended QA runs had one tile "waiting" 458 s and 212 s
    with no USB timeout firing - what a sleeping computer looks like (the
    process is frozen, the clock goes on); after waking the USB failed.
    SetThreadExecutionState works per thread: call it in the scan thread.
    macOS (17.12.2026): the same through Apple's caffeinate, see _caffeinate.
    Does nothing on other systems."""
    if sys.platform == 'darwin':
        return _caffeinate(on)
    if sys.platform != 'win32':
        return False
    try:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        flags = ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0)
        func = ctypes.windll.kernel32.SetThreadExecutionState
        func.argtypes = [ctypes.c_uint32]           # V22.14 (CODE-04): a DWORD
        func.restype = ctypes.c_uint32
        return bool(func(flags))
    except Exception:
        logger.exception('keep_awake')
        return False


# K-4: tiles beside a band border, read to find the noise floor of each gain (MHz from the border; TODO-HW)
STEP_FLOOR_OFFSETS_MHZ = (-6., -3., 3., 6.)


class Scanner(ScannerBase):
    '''
        params:
            scan_range: (list) frequency range to scan (in MHz)
            step_size:  increment (in MHz) to return scan values
    '''
    def __init__(self, **kwargs):
        super(Scanner, self).__init__(**kwargs)
        self.sdr_wrapper = SdrWrapper(scanner=self)
        self._reopens = 0               # V22.14: _usable_receiver
        # V18.1 (audit 1.1): the gain used to be rounded to the dongle's
        # gain table here, which opened the dongle in the window thread
        # (no timeout: a stuck USB froze the window). Now the table is
        # read when the scan opens the dongle (SdrWrapper.open_sdr).
    @property
    def sdr(self):
        """The RtlSdr object of the open dongle (or None)."""
        return self.sdr_wrapper.sdr
    @property
    def receiver(self):
        """V22.3: the open receiver (wwb_scanner/receivers), or None. The
        scanner core talks to the dongle only through it."""
        return self.sdr_wrapper.receiver
    @property
    def sample_rate(self):
        return self.sampling_config.get('sample_rate')
    @sample_rate.setter
    def sample_rate(self, value):
        self.sampling_config.sample_rate = value
    @property
    def freq_correction(self):
        return self.device_config.get('freq_correction')
    @freq_correction.setter
    def freq_correction(self, value):
        self.device_config.freq_correction = value
    @property
    def sweeps_per_scan(self):
        return self.sampling_config.sweeps_per_scan
    @sweeps_per_scan.setter
    def sweeps_per_scan(self, value):
        self.sampling_config.sweeps_per_scan = value
    @property
    def samples_per_sweep(self):
        return self.sampling_config.samples_per_sweep
    @samples_per_sweep.setter
    def samples_per_sweep(self, value):
        self.sampling_config.samples_per_sweep = value
    def tile_shape(self):
        """V23: (rows, samples per row) of one tile. RTL-SDR: the settings;
        another receiver: one row of config.tile_samples."""
        if other_profile(self) is None:
            return self.sweeps_per_scan, self.samples_per_sweep
        return 1, tile_samples(self.sampling_config)
    @property
    def step_size(self):
        c = self.sampling_config
        overlap = c.sweep_overlap_ratio
        # V22.9 (external audit P3-15): computed again when the settings it
        # comes from change (before, the first value stayed for ever)
        keep = tile_keep(c, other_profile(self))
        key = (c.sample_rate, overlap, self.window_size, keep)
        step_size = getattr(self, '_step_size', None)
        if step_size is not None and getattr(self, '_step_key', None) == key:
            return step_size
        rx = self.receiver
        if rx is None:
            raise NoDongle('the dongle is not open: the step of the tiles needs its sample rate')
        self._equal_spacing = None
        try:
            rx.sample_rate = c.sample_rate
            rs = int(round(rx.sample_rate))
        except IOError as exc:
            if not usb_transfer_failed(exc):
                raise
            # one USB error here ended the scan before its first tile (E-6): once more, newly opened
            logger.warning('the sample rate could not be set, the dongle is opened anew', exc_info=True)
            self.sdr_wrapper.open_sdr()
            rx = self.receiver
            if rx is None:
                raise
            rx.sample_rate = c.sample_rate
            rs = int(round(rx.sample_rate))

        self.sample_rate = rs
        nfft = self.window_size
        step_size, self._equal_spacing = tile_step(rs, overlap, nfft, keep)
        self._step_size = step_size
        # the key of the settings as they are now (the dongle's real rate is in them)
        self._step_key = (c.sample_rate, overlap, self.window_size, keep)
        logger.info(f'step_size: {step_size!r}, equal_spacing: {self._equal_spacing}')
        return step_size
    @property
    def equal_spacing(self):
        r = getattr(self, '_equal_spacing', None)
        if r is not None:
            return r
        _ = self.step_size
        return self._equal_spacing
    @property
    def window_size(self):
        """The FFT window used for this scan. V22.10: the window size of the
        settings is for 2.4 MS/s; at another rate it follows the rate, so a
        point stays 25 kHz wide (config.effective_window)."""
        c = self.config
        w = c.sampling.get('window_size')
        rs = c.sampling.get('sample_rate') or 2.4e6
        if not w:
            # not set: 25 kHz bins, like the UI default (None used to stop the scan)
            return window_size_for(rs)
        from wwb_scanner.scanner.config import effective_window
        follows = c.sampling.get('window_follows_rate')
        return effective_window(w, rs, True if follows is None else bool(follows))
    @window_size.setter
    def window_size(self, value):
        if value == self.sampling_config.get('window_size'):
            return
        self.sampling_config.window_size = value
    @property
    def gain(self):
        return self.device_config.get('gain')
    @gain.setter
    def gain(self, value):
        # V18.1: round only with a gain table already read from the dongle;
        # never open the dongle from here
        if value is not None and getattr(self, '_gains', None):
            value = self.get_nearest_gain(value)
        self.device_config.gain = value
    def learn_gains(self, sdr):
        """V18.1: read the gain table of an open dongle and round the gain."""
        try:
            gains = [float(g) for g in as_receiver(sdr).gains()]
        except Exception:
            return
        if gains:
            self._gains = gains
            if self.gain is not None:
                self.gain = self.gain
    @property
    def gains(self):
        gains = getattr(self, '_gains', None)
        if gains is None:
            gains = self._gains = self.get_gains()
        return gains
    def get_gains(self):
        """The gain table of the dongle.
        V22.8 (external audit B2): the settings of the dongle are switched
        on again whatever happens (an error left them off for every later
        open), and a dongle the scan has open is only asked, never closed
        here (``with`` closed it in the middle of a scan)."""
        wrapper = self.sdr_wrapper
        if wrapper.sdr is not None:
            rx = self.receiver
            return None if rx is None else [float(g) for g in rx.gains()]
        wrapper.enable_scanner_updates = False
        try:
            with wrapper:
                rx = self.receiver
                gains = None if rx is None else [float(g) for g in rx.gains()]
        finally:
            wrapper.enable_scanner_updates = True
        return gains
    def get_nearest_gain(self, gain):
        gains = self.gains
        if gains is None:
            return gain
        npgains = np.array(gains)
        return gains[np.abs(npgains - gain).argmin()]
    def run_scan(self):
        # V18.1 (audit 1.2): a USB call of an earlier scan never returned.
        # Opening the dongle again would only hang another thread.
        from wwb_scanner.scanner.sample_processing import stuck_usb_calls
        from wwb_scanner.scanner import watchdog
        self._begin_run()
        self._refused = False
        self._open_error = None
        self._reopens = 0
        if stuck_usb_calls():
            self._refused = True
            return super(Scanner, self).run_scan()
        keep_awake(True)
        # V22.8 (external audit A7): a scan that stops moving leaves the
        # stacks of all threads in the log (from opening to closing the dongle)
        dog = watchdog.Watchdog('scan').start()
        try:
            try:
                # V22.8: not when Stop came already or the range is wrong
                # (the base class says why, audit B7); V22.9: nor with a gain,
                # sample rate or correction the dongle can not take (a gain
                # that was not a number became 0 dB when the dongle was set up);
                # V22.14: nor with any other unusable sampling setting
                if not self.stop_requested and not self.config.out_of_range() and \
                        not self.config.settings_problem():
                    try:
                        self.sdr_wrapper.open_sdr()
                    except Exception as exc:
                        # V22.8 (audit A1): the set-up failed; the dongle is closed
                        self._open_error = exc
                    if self.sdr is None and self._open_error is None and not self.stop_requested:
                        self._wait_for_dongle()
                super(Scanner, self).run_scan()
            finally:
                try:
                    self.sdr_wrapper.close_sdr()
                except Exception:
                    logger.exception('closing the dongle failed')
        finally:
            self.set_phase('')
            dog.stop()
            keep_awake(False)
    def _wait_for_dongle(self):
        """V20.4: just after a USB error the dongle is "not found or busy"
        for a few seconds. Try again for up to REOPEN_WAIT_S before failing.
        V22.8: Stop ends the waiting."""
        from wwb_scanner.scanner import sample_processing as sp
        events.console('dongle not found or busy, waiting up to %.0f s...' % sp.REOPEN_WAIT_S)
        deadline = time.monotonic() + sp.REOPEN_WAIT_S
        while self.sdr is None and time.monotonic() < deadline and not self.stop_requested:
            time.sleep(sp.REOPEN_PAUSE_S)
            try:
                self.sdr_wrapper.open_sdr()
            except Exception as exc:
                logger.warning('opening the dongle failed: %s', exc)
                self._open_error = exc
                break
        if self.sdr is not None:
            events.console('dongle found')
    def _run_scan(self, running):
        if getattr(self, '_refused', False):
            raise IOError('The dongle stopped answering in the last scan. Unplug it, plug it back '
                          'in and start again; if this message comes back, restart the program')
        if self.stop_requested:
            self._stopped_before_start()          # V22.8 (audit A6)
            return
        if self.sdr is None:
            if self._open_error is not None:
                raise ScanFailed('The dongle could not be set up (%s). Check Device Settings '
                                 '(sample rate), unplug the dongle, plug it back in and start '
                                 'again' % (self._open_error,))
            raise IOError('RTL-SDR dongle not found or busy (unplug/replug it, '
                          'close other SDR programs)')
        self.spectrum.receiver_info = self.receiver_info()
        # the measured frequency correction the scan is made with (history, session)
        ppm = getattr(self.sdr, 'correction_ppm', 0.)
        if ppm:
            self.spectrum.ppm_marks = [dict(ppm=ppm,
                                            measured=getattr(self.sdr, 'correction_measured', ''))]
        # V22.15: what this model can not measure well in this range
        self._warn_model()
        # V22.7: own gain per band (gain_plan.py): a short probe first
        self.gain_plan = None
        if self._band_gain_wanted():
            if not self._set_running(running):  # Stop works during the probe
                self._stopped_before_start()
                return
            st = logging.getLogger('wwb_scanner.status')
            st.info('Choosing the gain of every band (short probe)...')
            try:
                self.gain_plan = self.make_gain_plan()
            except Exception:
                logger.exception('gain plan failed: one gain for the whole scan')
            # V22.9 (external audit AUD-05): a USB error in the probe closed
            # the dongle - opened anew before the scan uses it
            if not self.stop_requested and self._usable_receiver() is None:
                raise ScanFailed('the dongle stopped answering during the gain probe and could not be '
                                 'opened again: nothing measured. Unplug the dongle, plug it back in '
                                 'and start again')
            if self.stop_requested:
                st.info('Scan %s stopped during the gain probe: nothing measured', self.range_text())
                return
            if self.gain_plan is None or not self.gain_plan.banded:
                # V22.8 (audit B2): one gain for the whole scan - it must be the
                # gain of the scan again, whatever the probe left set
                from wwb_scanner.scanner.sample_processing import set_gain_back
                rx = self.receiver
                if getattr(rx, 'is_open', True) and \
                        not set_gain_back(None, rx, float(self.gain), 'the gain probe', stop=False):
                    raise ScanFailed('the gain could not be set back to %s dB after the gain probe: '
                                     'nothing measured. Unplug the dongle, plug it back in and start '
                                     'again' % self.gain)
        if self.gain_plan is not None and self.gain_plan.banded:
            if self.gain_plan.unmeasured:       # V22.14 (MATH-04)
                logging.getLogger('wwb_scanner.status').info(
                    'Gain per band: %s', self.gain_plan.unmeasured_text())
            self._run_banded(running, self.gain_plan)
        else:
            if self.gain_plan is not None:
                logging.getLogger('wwb_scanner.status').info(
                    'Own gain per band: one gain for the whole scan (%s)',
                    self.gain_plan.note or 'no band is quiet enough for more gain')
            super(Scanner, self)._run_scan(running)
        if self.config.get('gain_calibration') and running.is_set():
            # V20.5: the survey is done, the dongle is still open
            from wwb_scanner.scanner import gain_cal
            ok, text = gain_cal.calibrate(self, running)
            self.gain_cal_result = (ok, text)
            (logging.getLogger('wwb_scanner.status').info if ok else
             logging.getLogger('wwb_scanner.status').warning)(text)
    def _warn_model(self):
        model = getattr(self.sdr_wrapper, 'model', None)
        for text in models.scan_warnings(model, self.segments):
            logging.getLogger('wwb_scanner.status').warning(text)
    # ------------------------------------------------ V22.7: gain per band
    def receiver_info(self):
        """V23: what a saved scan says about the receiver it was made with."""
        from wwb_scanner.receivers.profile import RTL_SDR
        p = other_profile(self) or RTL_SDR
        return dict(device_key=p.key, sample_rate=float(self.sample_rate), bits=p.bits,
                    gain=float(self.gain))
    def _band_gain_wanted(self):
        from wwb_scanner.scanner.sample_processing import can_remeasure
        # V23.2 (audit 04.12.2026, 4.8): only a missing or odd setting means "no"; it is said in
        # the log. Any other error is a bug and must not switch the gain per band off silently.
        try:
            return (bool(self.sampling_config.get('band_gain')) and
                    not self.config.get('gain_calibration') and can_remeasure(self))
        except (AttributeError, KeyError, TypeError) as exc:
            logger.warning('gain per band: the setting could not be read (%s: %s), it stays off',
                           type(exc).__name__, exc)
            return False
    def make_gain_plan(self):
        """Probe the bands of this scan with the open dongle (gain_plan.py)."""
        from wwb_scanner.scanner import gain_plan, gain_cal, cleanup
        from wwb_scanner.scanner.sample_processing import reads_past_tuner
        sr = self.sample_rate
        def floor_calibrated(g):
            return cleanup.find_profile(g, sr, window=self.window_size)[0] is not None
        # only gains that can be levelled, when the floor is levelled
        has_floor = floor_calibrated if self.config.processing.get('clean_floor') else None

        def drop(g_hi, g_lo, f_hz):
            return gain_cal.real_drop(g_hi, g_lo, f_hz, sample_rate=sr)

        def known(g_hi, g_lo, f_hz):
            return gain_cal.step_known(g_hi, g_lo, f_hz, sample_rate=sr)
        rx = self.receiver
        try:
            g0 = float(rx.gain)
        except Exception:
            g0 = float(self.gain)
        return gain_plan.make_plan(rx, self.segments, g0, self.gains, sr, has_floor=has_floor,
                                   drop=drop, should_stop=lambda: bool(self.stop_requested),
                                   known=known,
                                   gain_acts=lambda mhz: not reads_past_tuner(self, mhz * 1e6))
    def _usable_receiver(self):
        """V22.9: the receiver, opened anew when a USB error closed it (None:
        the dongle can not be opened again)."""
        rx = self.receiver
        if rx is not None and getattr(rx, 'is_open', True):
            return rx
        from wwb_scanner.scanner.sample_processing import stuck_usb_calls
        wrapper = getattr(self, 'sdr_wrapper', None)
        if wrapper is None or stuck_usb_calls() or self.stop_requested:
            return None
        # V22.14 (ORCH-03): a dongle that dies again and again was opened anew
        # for every band, without an end
        if self._reopens >= MAX_SCAN_REOPENS:
            logger.error('the dongle was opened again %d times in this scan: not once more',
                         self._reopens)
            return None
        self._reopens += 1
        try:
            if wrapper.open_sdr() is None:
                return None
        except Exception:
            logger.warning('opening the dongle again failed', exc_info=True)
            return None
        events.console('dongle opened again after a USB error')
        return self.receiver
    def _band_gain_set(self, gain, ranges):
        """V22.9 (external audit AUD-02): set the gain of a group of bands on
        the receiver of now. When that fails, the dongle is opened anew once
        and the gain set again; when it still fails, the bands are "not
        measured" and the scan goes on with the next group."""
        from wwb_scanner.scanner.sample_processing import run_with_timeout, TUNE_TIMEOUT
        for attempt in (0, 1):
            rx = self._usable_receiver()
            if rx is None:
                break
            try:
                run_with_timeout(setattr, TUNE_TIMEOUT, rx, 'gain', gain)
                return True
            except Exception:
                logger.warning('setting the gain %.1f dB for %s failed', gain, ranges, exc_info=True)
                if attempt == 0 and getattr(rx, 'is_open', True):
                    # an error that left the dongle open: closed and opened anew
                    try:
                        self.sdr_wrapper.close_sdr()
                    except Exception:
                        logger.exception('closing the dongle after the error failed')
        self.bands_not_measured.extend([list(r) for r in ranges])
        return False
    def _run_banded(self, running, plan):
        """V22.7: every group of bands of one gain is scanned as a scan of its
        own (tiles, Overload, peak check, clean scan with the calibration of
        that gain), then the levels are brought to the gain of the scan and
        the bands are put together into this scan's spectrum."""
        from wwb_scanner.scanner import gain_plan, gain_cal
        t_start = time.monotonic() - plan.seconds
        st = logging.getLogger('wwb_scanner.status')
        main = self.spectrum
        conf = self.config
        g0 = plan.ref_gain
        sr = self.sample_rate

        def drop(g_hi, g_lo, f_hz):
            return gain_cal.real_drop(g_hi, g_lo, f_hz, sample_rate=sr)
        saved = (list(conf.scan_range), conf.get('scan_ranges'))
        groups = sorted(plan.groups(), key=lambda gr: gr[1][0][0])
        step = float(self.step_size) or 1.
        total = sum(int((hi - lo) / step) + 1 for _, rs in groups for lo, hi in rs)
        self._banded = {'total': max(total, 1), 'done': 0}
        self.events.emit('scan_started', name=main.name, ranges=[list(x) for x in self.segments],
                         tiles=total)
        st.info('Gain per band: %s (probe %.0f s)', plan.text(), plan.seconds)
        parts, infos, colls = [], [], []
        timing = None
        self.bands_not_measured = []
        # K-4 stage 2: the real gain step at the borders of touching bands (off by default)
        step_bands, step_offsets = self._band_step_check(plan, drop)
        try:
            for gain, ranges in groups:
                if self.stop_requested:
                    break
                # V22.9 (external audit AUD-02 / P3-02): the receiver of now -
                # after a USB error in the band before, the dongle was opened
                # anew and the old one is closed
                if not self._band_gain_set(gain, ranges):
                    continue
                self.device_config.gain = gain
                conf.scan_range = [ranges[0][0], ranges[-1][1]]
                conf.scan_ranges = [list(r) for r in ranges] if len(ranges) > 1 else None
                band = Spectrum(name=main.name, step_size=main.step_size)
                self.spectrum = band
                self.sample_collection = SampleCollection(scanner=self)
                # V22.9 (external audit AUD-19): one time report for all bands
                if timing is None:
                    timing = getattr(self.sample_collection, 'timing', None)
                elif hasattr(self.sample_collection, 'timing'):
                    self.sample_collection.timing = timing
                self.build_sample_sets()
                rise, not_stitched = self._floor_rise(gain, g0)
                self._live = (main, gain, g0, drop, rise)
                if not self._set_running(running):     # V22.8: one step with Stop
                    break
                self.sample_collection.scan_all_freqs()
                self.sample_collection.stopped.wait()
                self._live = None
                colls.append(self.sample_collection)
                self._banded['done'] += len(self.sample_collection.sample_sets)
                if not band.sample_data.size:
                    continue
                self.crop_spectrum()
                try:
                    self.apply_cleanup()
                except Exception:
                    logger.exception('clean scan of %s failed, the band is kept as measured', ranges)
                sd = band.sample_data
                f = np.asarray(sd['frequency'], dtype=np.float64)
                y = np.asarray(sd['dbFS'], dtype=np.float64)
                raw = getattr(band, 'raw_dbFS', None)
                raw = y.copy() if raw is None or np.size(raw) != y.size else np.asarray(raw, dtype=np.float64)
                sh = gain_plan.level_shift(f, gain, g0, drop)
                step_off = gain_plan.offsets_at(f, step_bands, step_offsets)
                sh = sh + step_off
                # V23.2 (decision of the owner, 07.12.2026): the floor of a
                # raised band is stitched to the floor of the scan gain - the
                # shown and exported levels go down by the rise of the dongle's
                # floor only, not by the whole gain step; the raw values keep
                # the true levels
                stitch = np.zeros(f.size) if rise is None else sh - rise
                # the weights go along (AUD-21): the level shift leaves them
                parts.append((f, y - sh + stitch, raw - sh,
                              np.array(sd._get_counts(), dtype=np.float64)))
                info = dict(getattr(band, 'cleanup_info', None) or {})
                info.update(ranges=[list(r) for r in ranges], gain=gain,
                            level_shift_db=[round(float(sh.min()), 2), round(float(sh.max()), 2)],
                            floor_stitch_db=(None if rise is None else
                                             [round(float(stitch.min()), 2), round(float(stitch.max()), 2)]))
                if not_stitched:
                    info['floor_not_stitched'] = not_stitched
                if step_off.size and np.any(step_off):
                    info['step_check_offset_db'] = round(float(step_off[np.argmax(np.abs(step_off))]), 2)
                infos.append(info)
                self._put_bands(main, parts)
        finally:
            self._live = None
            self.spectrum = main
            conf.scan_range, conf.scan_ranges = saved
            self.device_config.gain = g0
            from wwb_scanner.scanner.sample_processing import set_gain_back
            rx = self.receiver
            if rx is not None and getattr(rx, 'is_open', True):
                set_gain_back(None, rx, g0, 'the scan of the bands', stop=False)
        self._merge_band_collections(colls)
        for lo, hi in self.bands_not_measured:
            st.warning('Gain per band: %.3f-%.3f MHz not measured (dongle error)', lo, hi)
        stopped_by_user = bool(self.stop_requested)
        if not parts:
            if not stopped_by_user:
                # V22.8 (external audit B7): nothing measured is an error
                raise self._nothing_measured(colls[-1] if colls else self.sample_collection)
            st.info('Scan %s stopped before the first tile: nothing measured', self.range_text())
            return
        info = self._put_bands(main, parts, infos, plan)
        if self.history is not None:
            self.save_to_dbstore()
        coll = self.sample_collection
        what = self.range_text()
        note = ' (gain per band: %s%s%s)' % (plan.text(), stitch_note(infos), self._clean_note(info))
        if stopped_by_user:
            st.info('Scan %s stopped after %.0f s, measured part kept%s', what, time.monotonic() - t_start, note)
        elif getattr(coll, 'aborted', False):
            st.info('Scan %s stopped after %.0f s (dongle error), measured part kept', what,
                    time.monotonic() - t_start)
        else:
            over = getattr(coll, 'overload_note', '')
            limit, warn = self._model_note()
            warn = warn or bool(over and getattr(coll, 'overload_warn', False))
            (st.warning if warn else st.info)(
                'Scan %s done in %.0f s%s%s%s', what, time.monotonic() - t_start, note,
                ('; ' + over) if over else '', limit)
    def _band_step_check(self, plan, drop):
        """K-4 stage 2: where two bands of different gain touch, read one tile at the border at both gains
        and compare the step with the calibration table. ``sampling.band_gain_step_check``: 'off' (default:
        nothing is read), 'log' (measured and logged), 'on' (the levels of the bands are corrected when the
        measurement differs from the table by gain_plan.THRESHOLD_DB or more).
        Returns ``(bands, offsets)``: [(lo, hi, gain)] sorted and one offset (dB, added to the level shift)
        per band. A failure here never stops the scan: the table is used."""
        from wwb_scanner.scanner import gain_plan, gain_cal
        bands = sorted((b.lo, b.hi, b.gain) for b in plan.bands)
        zeros = [0.] * len(bands)
        try:
            mode = str(self.sampling_config.get('band_gain_step_check') or 'off').lower()
        except Exception:
            mode = 'off'
        if mode not in ('log', 'on'):
            return bands, zeros
        st = logging.getLogger('wwb_scanner.status')
        g0 = plan.ref_gain
        measured, table = {}, {}
        try:
            for i in range(len(bands) - 1):
                (lo_a, hi_a, ga), (lo_b, hi_b, gb) = bands[i], bands[i + 1]
                if abs(hi_a - lo_b) > 1e-6 or abs(ga - gb) < 0.05 or self.stop_requested:
                    continue
                rx = self._usable_receiver()
                if rx is None:
                    break
                passes = gain_cal.sweep(rx, hi_a * 1e6, [ga, gb], float(self.sample_rate), passes=2)
                # The floor of each gain: the quietest of the border tile and of tiles beside it. A signal wider
                # than the tile (a 7.8 MHz TV multiplex) fills the border tile, whose own floor is then the signal
                # (found 21.12.2026 on the owner's PC: no bin stood over it, every border stayed "not measured").
                fl_a = min(float(np.percentile(gain_cal.to_db(r[0][1]), 20)) for r in passes)
                fl_b = min(float(np.percentile(gain_cal.to_db(r[1][1]), 20)) for r in passes)
                for off in STEP_FLOOR_OFFSETS_MHZ:
                    if self.stop_requested:
                        break
                    side = gain_cal.sweep(rx, (hi_a + off) * 1e6, [ga, gb], float(self.sample_rate), passes=1)[0]
                    fl_a = min(fl_a, float(np.percentile(gain_cal.to_db(side[0][1]), 20)))
                    fl_b = min(fl_b, float(np.percentile(gain_cal.to_db(side[1][1]), 20)))
                steps, bins = [], []
                for rows in passes:
                    la, lb = gain_cal.to_db(rows[0][1]), gain_cal.to_db(rows[1][1])
                    stp, n = gain_cal.overlap_step(la, lb, fl_a, fl_b, rows[0][2], rows[1][2])
                    steps.append(stp)
                    bins.append(n)
                # a signal that changed between the passes (LTE, GSM traffic) gives different steps
                ok = all(np.isfinite(steps)) and abs(steps[0] - steps[1]) <= gain_cal.PASS_AGREE_DB
                measured[i] = (float(np.mean(steps)) if ok else float('nan'), min(bins))
                table[i] = float(gain_plan.level_shift([hi_a], gb, g0, drop)[0] -
                                 gain_plan.level_shift([hi_a], ga, g0, drop)[0])
        except Exception:
            logger.warning('measuring the gain step at the band borders failed, the table is used', exc_info=True)
            return bands, zeros
        offsets, notes = gain_plan.boundary_offsets(bands, g0, measured, table)
        if mode == 'log':
            offsets = zeros
        for n in notes:
            ga, gb = n['gains']
            head = 'Gain step at %.3f MHz (%.1f -> %.1f dB)' % (n['border_mhz'], ga, gb)
            if not np.isfinite(n['step']):
                st.info('%s: not measured (%d usable bins: no steady signal at the border), table %.1f dB used',
                        head, n['bins'], n['table'])
            else:
                st.info('%s: measured %.1f dB (%d bins), table %.1f dB, %s', head, n['step'], n['bins'],
                        n['table'], ('corrected by %+.1f dB' % n['delta']) if (n['corrected'] and mode == 'on')
                        else 'not corrected' + (' (log only)' if mode == 'log' and n['corrected'] else ''))
        return bands, offsets

    def _floor_rise(self, gain, g0):
        """V23.2: (dB the dongle's own floor rises from ``g0`` to ``gain``,
        '') from the floor calibrations of both gains, or (None, why) when
        one of them is missing."""
        if abs(gain - g0) < 0.05:
            return 0., ''
        from wwb_scanner.scanner import cleanup
        refs = []
        for g in (gain, g0):
            prof, why = cleanup.find_profile(g, self.sample_rate, window=self.window_size)
            if prof is None or prof.get('floor_ref_db') is None:
                return None, 'no floor calibration for gain %.1f dB (%s)' % (g, why or 'no floor level')
            refs.append(float(prof['floor_ref_db']))
        return refs[0] - refs[1], ''
    def _put_bands(self, main, parts, infos=None, plan=None):
        """The finished bands into the scan's spectrum (levels at the gain of
        the scan). With ``infos``: also the raw values and what the clean
        scan did (cleanup_info, with the gain of every band)."""
        from wwb_scanner.scan_objects.samplearray import SampleArray
        f = np.concatenate([p[0] for p in parts])
        y = np.concatenate([p[1] for p in parts])
        raw = np.concatenate([p[2] for p in parts])
        counts = np.concatenate([p[3] for p in parts])
        order = np.argsort(f, kind='stable')
        f, y, raw, counts = f[order], y[order], raw[order], counts[order]
        keep = np.concatenate([[True], np.diff(f) > 1e-9])     # a band edge measured twice
        f, y, raw, counts = f[keep], y[keep], raw[keep], counts[keep]
        info = None
        if infos is not None:
            info = merge_band_infos(infos, plan)
            serial = getattr(getattr(self, 'sdr_wrapper', None), 'serial', None)
            if serial is not None:
                info['dongle'] = serial
        points = SampleArray.create(frequency=f, dbFS=y)
        if not points.set_counts(counts):
            logger.warning('gain per band: the weights of the points were not kept '
                           '(%d weights, %d points)', counts.size, points.size)
        with main.data_update_lock:
            main.sample_data = points
            if info is not None:
                main.raw_dbFS = raw
                main.cleanup_info = info
        main.set_data_updated()
        return info
    def _merge_band_collections(self, colls):
        """ScanResult and the window read the tile collection: the last one
        gets the tiles and notes of all bands."""
        if not colls:
            return
        last = colls[-1]
        sets, done = {}, set()
        notes, missing, images, checks = [], [], [], []
        warn = False
        for c in colls:
            sets.update(c.sample_sets)
            done |= set(getattr(c, 'processed_keys', ()) or ())
            n = getattr(c, 'overload_note', '')
            if n:
                notes.append(n)
            warn = warn or bool(getattr(c, 'overload_warn', False))
            missing += list(getattr(c, 'missing_tiles', []) or [])
            images += list(getattr(c, 'images', []) or [])
            checks += list(getattr(c, 'peak_checks', []) or [])
        last.sample_sets = sets
        last.processed_keys = done
        last.overload_note = '; '.join(notes)
        last.overload_warn = warn
        last.missing_tiles = missing
        last.images = images
        last.peak_checks = checks
        self.sample_collection = last
    @staticmethod
    def _clean_note(info):
        parts = []
        if info.get('spurs'):
            parts.append('%d own spurs hidden' % len(info.get('spurs_removed') or []))
            parts += hf_note_parts(info)
            parts += comb_note_parts(info)
            parts += skipped_note_parts(info)
        if info.get('ripple'):
            parts.append('tile ripple')
        if info.get('flatten'):
            parts.append('floor levelled')
        note = '; clean: %s' % ', '.join(parts) if parts else ''
        if info.get('floor_skipped'):
            note += '; floor not levelled: %s' % info['floor_skipped']
        return note
    def _tile_kwargs(self, sample_set):
        weight = 1.0
        bw = getattr(sample_set, 'bin_weight', None)
        if bw is not None and np.size(bw) == np.size(sample_set.powers):
            # V20: bins that only know the low-gain floor count where no
            # other tile has a real measurement
            weight = np.asarray(bw, dtype=np.float64)
        elif getattr(sample_set, 'gain_drop', 0.) > 0:
            # V17: only a low-gain reading (V20 merges both readings: weight 1)
            from wwb_scanner.scanner.sample_processing import REMEASURED_WEIGHT
            weight = REMEASURED_WEIGHT
        return dict(
            frequency=sample_set.frequencies,
            magnitude=sample_set.powers,
            center_frequency=sample_set.center_frequency,
            force_lower_freq=bool(self.equal_spacing),
            weight=weight,
        )
    def on_sample_set_processed(self, sample_set):
        kw = self._tile_kwargs(sample_set)
        self.spectrum.add_sample_set(**kw)
        live = getattr(self, '_live', None)
        if live is not None:
            # V22.7: the band being scanned also shows in the scan's spectrum
            # (at the gain of the scan) while it is measured
            main, g, g0, drop, rise = live
            try:
                # V23.2: as the finished band - floor stitched when it can be
                sh = drop(g, g0, sample_set.center_frequency) if rise is None else rise
                kw2 = dict(kw)
                kw2['magnitude'] = np.asarray(kw['magnitude']) * (10. ** (-sh / 10.))
                main.add_sample_set(**kw2)
            except Exception:
                logger.exception('live view of the band')
        self.events.emit('tile', center_mhz=sample_set.center_frequency / 1e6,
                         points=int(np.size(kw['frequency'])))
        banded = getattr(self, '_banded', None)
        coll = self.sample_collection
        if banded is not None and live is not None:
            self.progress = min(1., (banded['done'] + len(getattr(coll, 'processed_keys', ()) or ()))
                                / float(banded['total']))
        else:
            self.progress = coll.calc_progress()
    def rebuild_spectrum(self):
        """V20: some tiles changed after they were added (read again next to
        a strong carrier): the spectrum is built again from all tiles."""
        coll = self.sample_collection
        done = coll.processed_keys
        tiles = [self._tile_kwargs(coll.sample_sets[k]) for k in sorted(coll.sample_sets)
                 if k in done and coll.sample_sets[k].powers is not None]
        t0 = time.monotonic()
        self.spectrum.rebuild(tiles)
        logger.info('spectrum rebuilt from %d tiles in %.2f s', len(tiles), time.monotonic() - t0)

def stitch_note(infos):
    """V23.2: the raised bands whose floor was stitched to the scan gain
    (their levels read that much higher), and those that could not be."""
    done, missed = [], []
    for i in infos or ():
        lo, hi = i['ranges'][0][0], i['ranges'][-1][1]
        st = i.get('floor_stitch_db')
        if st is not None and max(abs(st[0]), abs(st[1])) >= 0.05:
            val = '%+.1f' % st[0] if abs(st[1] - st[0]) < 0.1 else '%+.1f...%+.1f' % (st[0], st[1])
            done.append('%g-%g %s dB' % (lo, hi, val))
        elif i.get('floor_not_stitched'):
            missed.append('%g-%g: %s' % (lo, hi, i['floor_not_stitched']))
    out = ''
    if done:
        out += '; floor stitched to the scan gain (levels there read higher): %s' % ', '.join(done)
    if missed:
        out += '; floor not stitched: %s' % '; '.join(missed)
    return out


def own_lines_note(lines):
    """For the status line: lines on the receiver's own grid, left in the scan."""
    if not lines:
        return ''
    return '; %d line(s) on the receiver\'s own grid kept, see the marks' % len(lines)


def hf_note_parts(info):
    """V22.14: the own lines below 31 MHz in the status line of a scan."""
    hf = info.get('hf') if isinstance(info, dict) else None
    if not hf:
        return []
    out = []
    hidden, kept = hf.get('hidden') or [], hf.get('kept') or []
    if hidden:
        out.append('%d own line(s) below 31 MHz hidden' % len(hidden))
    if kept:
        out.append('kept below 31 MHz: %s MHz' % ', '.join(
            '%.3f (+%.0f dB)' % (k[0], k[1]) for k in kept[:4]) +
            (' and %d more' % (len(kept) - 4) if len(kept) > 4 else ''))
    gains = sorted(set(hf.get('no_calibration') or []))
    if gains:
        out.append('own lines below 31 MHz NOT hidden at %s dB (calibrate the dongle at this gain)' %
                   ', '.join('%.1f' % g for g in gains))
    return out


def skipped_note_parts(info):
    """V23.2: said in the status line when the own spurs and the comb could not be looked for."""
    step = info.get('spurs_skipped') if isinstance(info, dict) else None
    if not step:
        return []
    return ['own spurs and comb not hidden: points of %g kHz are too wide (35 kHz and finer are handled)'
            % round(float(step) * 1000., 3)]


def comb_note_parts(info):
    """V22.10: the comb of the kit in the status line of a scan."""
    comb = info.get('comb') if isinstance(info, dict) else None
    if not comb:
        return []
    out = []
    hidden, kept = comb.get('hidden') or [], comb.get('kept') or []
    if hidden:
        out.append('%d line(s) of the %.3f MHz comb of the own kit hidden' % (
            len(hidden), comb.get('f0_mhz', 4.16)))
    if kept:
        out.append('kept on the comb: %s MHz' % ', '.join(
            '%.3f (+%.0f dB)' % (k[0], k[1]) for k in kept[:4]) +
            (' and %d more' % (len(kept) - 4) if len(kept) > 4 else ''))
    return out


def merge_band_infos(infos, plan=None):
    """V22.7: one cleanup_info for a scan of several bands (one per gain)."""
    out = {'bands': infos}
    if plan is not None:
        out['gain_plan'] = plan.as_list()
        out['ref_gain'] = plan.ref_gain
        out['gain_probe_s'] = round(plan.seconds, 1)
    for key in ('spurs_removed', 'spurs_kept', 'calibration_leaks'):
        vals = []
        for i in infos:
            vals += list(i.get(key) or [])
        if vals:
            out[key] = vals
    combs = [i['comb'] for i in infos if i.get('comb')]
    if combs:       # V22.10
        out['comb'] = {'f0_mhz': combs[0].get('f0_mhz'),
                       'hidden': [x for c in combs for x in c.get('hidden') or []],
                       'kept': [x for c in combs for x in c.get('kept') or []]}
    hfs = [i['hf'] for i in infos if i.get('hf')]
    if hfs:         # V22.14
        out['hf'] = {key: [x for h in hfs for x in h.get(key) or []]
                     for key in ('hidden', 'kept', 'no_calibration')}
    out['spurs'] = any(i.get('spurs') for i in infos)
    out['ripple'] = any(i.get('ripple') for i in infos)
    out['flatten'] = bool(infos) and all(i.get('flatten') for i in infos)
    cals = [i.get('calibration') for i in infos if i.get('calibration')]
    if cals:
        out['calibration'] = cals[0]
    skipped = ['%s: %s' % ('-'.join('%g' % v for v in i['ranges'][0]), i['floor_skipped'])
               for i in infos if i.get('floor_skipped')]
    if skipped:
        out['floor_skipped'] = '; '.join(skipped)
    return out


def scan_and_save(filename=None, frequency_format=None, **kwargs):
    """Scan and write the result to a file (.csv, .sdb2, .sdb3 or .npz);
    not saved in the history unless history= is given."""
    if not filename:
        raise ValueError('scan_and_save: give a file name (.csv, .sdb2, .sdb3 or .npz)')
    kwargs.setdefault('history', None)
    scanner = Scanner(**kwargs)
    scanner.run_scan()
    scanner.spectrum.export_to_file(filename=filename, frequency_format=frequency_format)
    return scanner
