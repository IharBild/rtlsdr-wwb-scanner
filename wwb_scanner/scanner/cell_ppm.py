"""Frequency correction of the dongle measured on 4G LTE and 5G NR cells (what
"kalibrate-rtl" does with GSM). The signal processing is scanner/cell_dsp.py.

``run`` tunes through the downlink carriers of Europe below 1.7 GHz (LTE bands 20 and 8, the SS
block raster of NR band n28), takes 0.25 s on each and keeps the cells that show both their
synchronisation signals. Two or more cells that agree give the correction; it is saved for this
receiver (``freq_correction.json`` in its calibration folder). The same for the RTL-SDR and the
Airspy Mini: when the receiver is opened, ``SdrWrapper`` gives it the saved value and it shifts
every frequency it tunes to (receivers.corrected_hz; librtlsdr's own correction is not used). The
sample rate is not corrected. The Airspy records at 3 MS/s, resampled here to 1.92 MS/s.

Limits: the crystal error must be below 50 ppm (half the 100 kHz carrier raster; more is read as
another, wrong value). The tuner steps in about 0.2 kHz, so a correction is not followed more
finely than that.

# TODO-HW: run once on an RTL-SDR Blog V4 (25.12.2026, +0.22 ppm from 6 cells). The capture length, the
# search range and MAX_SPREAD_PPM were chosen on synthetic signals and public recordings; no dongle with
# a large error and no correction other than 0 has been tried.
# TODO-HW: run once on an Airspy Mini (25.12.2026, -4.34 ppm from 5 cells); the shifted tuning has not
# been tried on a device.
"""
import datetime
import io
import json
import logging
import math
import os
from collections import namedtuple

import numpy as np

from wwb_scanner import paths
from wwb_scanner.receivers import SamplesDropped
from wwb_scanner.scanner import cell_dsp
from wwb_scanner.utils import atomic

logger = logging.getLogger(__name__)

FILE_NAME = 'freq_correction.json'
MAX_PPM = 50.                   # above this the carrier raster is ambiguous
CAPTURE_S = 0.25                # read on every carrier
SETTLE = 16384                  # samples thrown away after the retune
MAX_SPREAD_PPM = 0.5            # of the cells that agree
# PSS z of a cell that has a vote. Owner's V4 and Airspy Mini, 25-27.12.2026: false detections
# 15 to 20 (they read -5 to -13 ppm off), real cells used for the result 76 to 351 and some real
# ones also 16 to 18.
STRONG_PSS_Z = 30.
PER_RAT = 3                     # cells of one technology are enough
CLIP = 0.99                     # a sample this close to full scale is clipped
CLIP_PART = 0.001
AIRSPY = 'airspy_mini'          # profile key
AIRSPY_RATE = 3000000           # Hz, its lowest rate

Candidate = namedtuple('Candidate', 'rat tune_hz max_shift_hz')
Found = namedtuple('Found', 'rat mhz ppm stderr_ppm pci sss_score pss_z')
Result = namedtuple('Result', 'status ppm correction cells text')

STOPPED_TEXT = 'Measurement of the frequency error stopped.'
NOT_SUPPORTED_TEXT = 'This receiver can not be measured; only the RTL-SDR and the Airspy Mini.'


def _lte(mhz):
    hz = mhz * 1e6
    return Candidate('lte', hz, MAX_PPM * 1e-6 * hz + 200e3)


def _nr(n):
    """One tuning for the three SS block positions N x 1200 kHz + 50, 150 and 250 kHz."""
    hz = n * 1.2e6 + 150e3
    return Candidate('nr', hz, MAX_PPM * 1e-6 * hz + 100e3)


# band 20 (791-821 MHz) every 2.5 MHz, band n28 (758-788 MHz), band 8 (925-960 MHz) every 2.5 MHz;
# strongest first. A carrier centre off these grids is found when it is within 0.2 MHz.
CANDIDATES = tuple([_lte(791.0 + 2.5 * k) for k in range(1, 12)]
                   + [_nr(n) for n in range(632, 657)]
                   + [_lte(925.0 + 2.5 * k) for k in range(1, 14)])


def combine(found):
    """(status, ppm, cells used). Only cells with PSS z >= STRONG_PSS_Z have a vote: 'ok' is a
    group within MAX_SPREAD_PPM of two or more cells that holds more than half of the strong ones
    (a weak cell inside it counts as confirmation); 'one': a single strong cell; 'weak': only weak
    cells; 'disagree'; 'none'."""
    if not found:
        return 'none', float('nan'), []
    strong = [f for f in found if f.pss_z >= STRONG_PSS_Z]
    if not strong:
        return 'weak', float('nan'), list(found)
    ordered = sorted(found, key=lambda f: f.ppm)
    best, votes = [], (0, 0)
    for i, low in enumerate(ordered):
        group = [f for f in ordered[i:] if f.ppm - low.ppm <= MAX_SPREAD_PPM]
        here = (sum(f.pss_z >= STRONG_PSS_Z for f in group), len(group))
        if here > votes:
            best, votes = group, here
    if len(best) >= 2 and 2 * votes[0] > len(strong):
        return 'ok', float(np.median([f.ppm for f in best])), best
    if len(strong) == 1:
        return 'one', strong[0].ppm, strong
    return 'disagree', float('nan'), list(found)


# ------------------------------------------------------------------ storage

def file_path(create=False):
    """In the folder of the active dongle (dongles.py)."""
    return os.path.join(paths.calibration_dir(create), FILE_NAME)


def load():
    """The saved measurement of the active dongle (dict), or None."""
    try:
        with io.open(file_path(), encoding='utf-8') as fh:
            data = json.load(fh)
        ppm = float(data['ppm'])
        if not math.isfinite(ppm) or abs(ppm) > MAX_PPM:
            return None
        data['correction'] = round(ppm, 2)
        data['measured'] = str(data.get('measured', ''))
        return data
    except (IOError, OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def save(ppm, cells, path=None):
    """``path``: the file of the receiver that was measured (default: of the active one)."""
    if path is None:
        path = file_path(create=True)
    else:
        os.makedirs(os.path.dirname(path), exist_ok=True)
    data = dict(version=1, ppm=round(float(ppm), 3), correction=round(float(ppm), 2),
                measured=datetime.date.today().isoformat(),
                cells=[dict(rat=c.rat, mhz=c.mhz, ppm=round(c.ppm, 3), pci=c.pci) for c in cells])
    tmp = path + '.tmp'
    with io.open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(data, fh, indent=1)
        fh.flush()
        os.fsync(fh.fileno())
    atomic.commit(tmp, path)
    return path


def clear():
    """Forget the correction of the active dongle. True when there was one."""
    try:
        os.remove(file_path())
        return True
    except OSError:
        return False


# ------------------------------------------------------------------ measuring

def measure_capture(iq, candidate, applied_ppm=0.):
    """``Found`` of the cell in one capture tuned as ``candidate`` says, or None. ``applied_ppm``:
    the correction the dongle had while it recorded; ``Found.ppm`` is the whole error."""
    cell = cell_dsp.find_cell(iq, candidate.rat, candidate.tune_hz, candidate.max_shift_hz)
    if cell is None:
        return None
    rest = cell_dsp.error_ppm(candidate.rat, candidate.tune_hz, cell.offset_hz)
    carrier = cell_dsp.carrier_of(candidate.rat, candidate.tune_hz + cell.offset_hz)
    return Found(candidate.rat, round(carrier / 1e6, 3), applied_ppm + rest,
                 cell.stderr_hz / candidate.tune_hz * 1e6, cell.pci, cell.sss_score, cell.pss_z)


def _result(found):
    status, ppm, cells = combine(found)
    listed = ', '.join('%.2f' % f.ppm for f in sorted(found, key=lambda f: f.ppm))
    if status == 'none':
        return Result(status, ppm, None, cells,
                      'Frequency error not measured: no 4G/5G cell found (antenna on, near a window helps).')
    if status == 'weak':
        return Result(status, ppm, None, cells,
                      'Frequency error not measured: only weak 4G/5G cells found, nothing saved (antenna '
                      'on, near a window helps).')
    if status == 'disagree':
        return Result(status, ppm, None, cells,
                      'Frequency error not measured: the cells do not agree (%s ppm). Let the dongle warm up '
                      'and measure again.' % listed)
    if status == 'one':
        return Result(status, ppm, None, cells,
                      'Frequency error %+.2f ppm from one cell only: not saved, two are needed.' % ppm)
    # D-1: what load() would not take is not saved and not said to be saved
    if abs(ppm) > MAX_PPM:
        return Result('large', ppm, None, cells,
                      'Frequency error %+.2f ppm: more than the %d ppm that can be corrected, nothing saved.'
                      % (ppm, MAX_PPM))
    spread = max(f.ppm for f in cells) - min(f.ppm for f in cells)
    correction = round(ppm, 2)
    return Result(status, ppm, correction, cells,
                  'Frequency error %+.2f ppm from %d cells (spread %.2f ppm). Saved for this receiver: '
                  'correction %+.2f ppm.' % (ppm, len(cells), spread, correction))


def _checked(result, correction):
    """The result of a measurement made with ``correction`` on: what is left of the error."""
    if result.status not in ('ok', 'one'):
        return result
    verdict = 'the shift works' if abs(result.ppm) <= MAX_SPREAD_PPM else 'NOT as expected'
    cells = '1 cell' if len(result.cells) == 1 else '%d cells' % len(result.cells)
    return result._replace(correction=None, text=(
        'Check with the saved correction %+.2f ppm on: %+.2f ppm left (%s): %s.'
        % (correction, result.ppm, cells, verdict)))


def _read(rx, size):
    """``size`` samples of the tuned carrier, or None when samples were lost twice (Airspy)."""
    from wwb_scanner.scanner.sample_processing import run_with_timeout, READ_TIMEOUT
    for _attempt in (1, 2):
        try:
            run_with_timeout(rx.read, READ_TIMEOUT, SETTLE)
            return np.asarray(run_with_timeout(rx.read, READ_TIMEOUT, size))
        except SamplesDropped as exc:
            logger.warning('%s', exc)
    return None


def run(base, scanner_class=None, should_stop=None, on_progress=None, candidates=CANDIDATES,
        store=True, on_capture=None, check=False):
    """Measure with the receiver of the settings ``base`` (not changed) in the calling thread and
    save an 'ok' result (``store``). Never raises. ``on_progress(text)`` before
    every carrier, ``on_capture(candidate, iq)`` with its samples at 1.92 MS/s.

    ``check``: measure with the saved correction on. The result is the error that is left
    (about 0 when the shift works); nothing is saved."""
    from wwb_scanner.scanner.sample_processing import run_with_timeout, dead_buffer, TUNE_TIMEOUT
    stopped = lambda: should_stop is not None and should_stop()
    try:
        if scanner_class is None:
            from wwb_scanner.scanner.main import Scanner as scanner_class
        profile = base.device.get('profile')
        if profile not in (None, 'rtlsdr', AIRSPY):
            return Result('unsupported', float('nan'), None, [], NOT_SUPPORTED_TEXT)
        conf = base.copy()
        conf.sampling.auto_gain = False
        airspy = profile == AIRSPY
        rate = AIRSPY_RATE if airspy else int(cell_dsp.FS)
        conf.sampling.sample_rate = float(rate)
        scanner = scanner_class(config=conf, history=None)
        wrapper = scanner.sdr_wrapper
        found, clipped, read_ok, saved = [], 0, 0, None
        try:
            wrapper.open_sdr()
            rx = wrapper.receiver
            if rx is None:
                return Result('error', float('nan'), None, [],
                              'Frequency error not measured: %s' % 'no dongle')
            if rx.profile is None:
                return Result('unsupported', float('nan'), None, [], NOT_SUPPORTED_TEXT)
            if check:
                saved = load()
                if saved is None or not saved['correction']:
                    return Result('nothing', float('nan'), None, [],
                                  'Nothing to check: there is no saved correction of this receiver.')
            # D-2: this receiver's folder, also when another one is chosen in the window meanwhile
            target = file_path()
            # measured without the saved correction; a check measures with it
            wrapper.sdr.correction_ppm = saved['correction'] if check else 0.
            applied = 0. if airspy else float(scanner.freq_correction or 0.)   # of the settings
            clip = rx.profile.clip_level if airspy else CLIP
            size = int(CAPTURE_S * cell_dsp.FS) // 1024 * 1024
            common = math.gcd(rate, int(cell_dsp.FS))
            raw_size = -(-size // (int(cell_dsp.FS) // common)) * (rate // common)     # at ``rate``
            todo = [c for c in candidates
                    if rx.profile.freq_min_hz <= c.tune_hz <= rx.profile.freq_max_hz]
            per_rat = {}
            for k, cand in enumerate(todo):
                if stopped():
                    return Result('stopped', float('nan'), None, [], STOPPED_TEXT)
                if per_rat.get(cand.rat, 0) >= PER_RAT:
                    continue
                if on_progress is not None:
                    on_progress('Measuring the frequency error on 4G/5G cells (%d of %d, %.1f MHz)...'
                                % (k + 1, len(todo), cand.tune_hz / 1e6))
                run_with_timeout(rx.tune, TUNE_TIMEOUT, cand.tune_hz)
                iq = _read(rx, raw_size)
                if iq is None or dead_buffer(iq):
                    continue
                read_ok += 1
                part = np.mean(np.maximum(np.abs(iq.real), np.abs(iq.imag)) >= clip)
                clipped += int(part > CLIP_PART)
                if rate != int(cell_dsp.FS):
                    iq = cell_dsp.resample(iq, rate)[:size]
                if on_capture is not None:
                    on_capture(cand, iq)
                one = measure_capture(iq, cand, applied)
                if one is not None:
                    logger.info('cell %s %.3f MHz (PCI %d): %+.3f ppm (+-%.3f), SSS %.2f, PSS z %.0f',
                                one.rat.upper(), one.mhz, one.pci, one.ppm, one.stderr_ppm,
                                one.sss_score, one.pss_z)
                    found.append(one)
                    per_rat[one.rat] = per_rat.get(one.rat, 0) + 1
        finally:
            wrapper.close_sdr()
        if clipped:
            logger.warning('%d carrier(s) clipped during the measurement: lower the gain', clipped)
        if not read_ok:
            return Result('error', float('nan'), None, [],
                          'Frequency error not measured: %s' % 'no signal from the dongle')
        result = _result(found)
        if check:
            return _checked(result, saved['correction'])
        if result.status == 'ok' and store:
            save(result.ppm, result.cells, target)
        return result
    except Exception as exc:
        logger.exception('frequency error measurement')
        return Result('error', float('nan'), None, [], 'Frequency error not measured: %s' % exc)
