"""V23.2: "Check the frequency scale" (plan 06.12.2026, decision 2: a separate button).

Trap 39: a dongle whose EEPROM names the wrong crystal would put the whole scan on wrong
frequencies. FM stations of Europe stand on a 100 kHz grid (87.5, 87.6 ... 108.0 MHz), so the
centres of the strong ones are an independent ruler: ``analyse`` measures how far they lie from
that grid, ``run_check`` scans 87.5-108 MHz (not saved to the history) and calls it.

What this is not: a ppm correction (the TCXO of the V4 is 1 ppm; 1 ppm is 0.1 kHz at 100 MHz,
far below what a 25 kHz bin can show) and not a start-up check (without an antenna or FM there
would be false alarms). It finds only a gross error, and with too few stations it says
"not checked", never "ok". It changes nothing: neither settings nor data of any scan.

# TODO-HW: the thresholds below were chosen on the simulator; no dongle has measured them.
"""
import logging
from collections import namedtuple

import numpy as np

logger = logging.getLogger(__name__)

FM_RANGE_MHZ = (87.5, 108.0)
GRID_KHZ = 100.             # the FM channel grid of Europe (the US uses odd 200 kHz steps)
FLOOR_PERCENTILE = 20.      # the floor of the band (a crowded FM band lifts the median)
MIN_ABOVE_DB = 20.          # a station: this far above that floor
MIN_STATIONS = 6            # fewer: "not checked"
OK_MEDIAN_KHZ = 15.         # a random scale gives about 25 kHz (half of the half grid)
MAX_WIDTH_MHZ = 0.30        # width at -6 dB; wider is a TV or a data signal, not a station
SEARCH_MHZ = 0.10           # a station is the strongest point within this distance
CENTRE_MHZ = 0.075          # the centre of gravity is taken within this distance of the peak

Result = namedtuple('Result', 'status stations median_abs_offset_khz median_offset_khz text')


def _centres(f, y):
    """Centres of gravity (MHz) of the stations in the band; gaps (NaN) are
    not used and not filled, and a peak next to a gap is not a station."""
    m = (f >= FM_RANGE_MHZ[0] - 0.1) & (f <= FM_RANGE_MHZ[1] + 0.1)
    f, y = f[m], y[m]
    ok = np.isfinite(y)
    if ok.sum() < 20:
        return []
    floor = float(np.percentile(y[ok], FLOOR_PERCENTILE))   # not the median: a full band lifts it
    floor_lin = 10 ** (floor / 10.)
    step = float(np.median(np.diff(f))) if f.size > 1 else 0.025
    reach = max(1, int(round(SEARCH_MHZ / step)))
    centres = []
    for i in range(reach, f.size - reach):
        if not ok[i] or y[i] < floor + MIN_ABOVE_DB:
            continue
        win = y[i - reach:i + reach + 1]
        if not np.isfinite(win).all() or y[i] < np.max(win):
            continue
        # the first of equal points only, so a flat top is one candidate
        if np.any(win[:reach] == y[i]):
            continue
        # width at -6 dB along the points around the peak
        lo = i
        while lo > 0 and np.isfinite(y[lo - 1]) and y[lo - 1] >= y[i] - 6.:
            lo -= 1
        hi = i
        while hi < f.size - 1 and np.isfinite(y[hi + 1]) and y[hi + 1] >= y[i] - 6.:
            hi += 1
        if (f[hi] - f[lo]) + step > MAX_WIDTH_MHZ:
            continue
        near = np.abs(f - f[i]) <= CENTRE_MHZ
        if not np.isfinite(y[near]).all():
            continue
        p = np.clip(10 ** (y[near] / 10.) - floor_lin, 0, None)
        if p.sum() <= 0:
            continue
        centres.append(float(np.sum(f[near] * p) / np.sum(p)))
    return centres


def _offset_khz(centre_mhz):
    k = centre_mhz * 1000. / GRID_KHZ
    return (k - round(k)) * GRID_KHZ


def analyse(freq_mhz, dbfs):
    """Result of the check for a scan: ``freq_mhz`` and ``dbfs`` arrays (NaN
    = not measured). status: 'ok', 'shifted' or 'few' (not checked)."""
    f = np.asarray(freq_mhz, dtype=float)
    y = np.asarray(dbfs, dtype=float)
    offsets = np.array([_offset_khz(c) for c in _centres(f, y)])
    n = int(offsets.size)
    if n < MIN_STATIONS:
        return Result('few', n, float('nan'), float('nan'),
                      'Frequency scale not checked: %d FM station(s) found, at least %d needed '
                      '(antenna on, FM in the air).' % (n, MIN_STATIONS))
    med_abs = float(np.median(np.abs(offsets)))
    med = float(np.median(offsets))
    if med_abs <= OK_MEDIAN_KHZ:
        return Result('ok', n, med_abs, med,
                      'Frequency scale: the centres of %d FM stations lie on the %g kHz grid '
                      '(median distance %.1f kHz).' % (n, GRID_KHZ, med_abs))
    return Result('shifted', n, med_abs, med,
                  'Frequency scale does not match: the centres of %d FM stations are %.0f kHz '
                  '(median) off the %g kHz grid. Check the dongle crystal setting. Scans were not '
                  'changed.' % (n, med_abs, GRID_KHZ))


def check_config(base):
    """The settings of the check scan from the user's settings ``base`` (not changed)."""
    from wwb_scanner.scanner import config as config_mod
    conf = base.copy()
    for meta in ('eid', 'datetime'):
        if meta in conf:
            del conf[meta]
    conf.scan_range = list(FM_RANGE_MHZ)
    conf.scan_ranges = None
    conf.gain_calibration = False
    conf.sampling.auto_gain = False
    conf.sampling.verify_peaks = False
    conf.sampling.band_gain = False
    conf.processing.update(config_mod.raw_processing())
    return conf


def run_check(base, scanner_class=None, on_scanner=None):
    """Scan 87.5-108 MHz in the calling thread (nothing is saved to the history)
    and return ``analyse`` of it; never raises. Only for the RTL-SDR.
    ``on_scanner(scanner)`` is called before the scan starts (the window keeps it to stop it)."""
    try:
        if base.other_profile() is not None:
            return Result('unavailable', 0, float('nan'), float('nan'),
                          'The frequency scale check is only for the RTL-SDR.')
        if scanner_class is None:
            from wwb_scanner.scanner.main import Scanner as scanner_class
        scanner = scanner_class(config=check_config(base), history=None)
        if on_scanner is not None:
            on_scanner(scanner)
        scanner.run_scan()
        if getattr(scanner, 'error', None) is not None:
            return Result('error', 0, float('nan'), float('nan'),
                          'Frequency scale not checked: %s' % (scanner.error,))
        data = scanner.spectrum.sample_data
        return analyse(np.asarray(data.frequency, float), np.asarray(data['dbFS'], float))
    except Exception as exc:
        logger.exception('frequency scale check')
        return Result('error', 0, float('nan'), float('nan'), 'Frequency scale not checked: %s' % exc)
