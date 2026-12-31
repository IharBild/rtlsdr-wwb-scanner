# Copyright (c) 2019 Matthew Reid. Changed since 2026-11-01 by IharBild and contributors, see CHANGELOG.md.
# SPDX-License-Identifier: GPL-2.0-only
from wwb_scanner.ui.pyside.qt import QtCore, QtQml, Signal, Property, Slot
import logging
import threading
import types
import time
import weakref
logger = logging.getLogger(__name__)

from wwb_scanner.scanner import config
from wwb_scanner.scanner import Scanner
from wwb_scanner.scanner.main import get_freq_resolution

from wwb_scanner.ui.pyside.utils import GenericQObject, QObjectThread

# V20.8: settings of a fresh installation = the configuration the fork is
# tested with. Why these numbers:
#   2400 kHz / window 96 = one point per 25 kHz, the frequency grid of WWB;
#   overlap 0.65 -> tile step 1200 kHz x 0.65 = 780, rounded down to the grid
#     = 775 kHz (neighbouring tiles overlap, the filter edges are dropped);
#   2048 x 40 samples per tile (34 ms of signal);
#   gain 33.8 dB: at 0 dB the dongle is 30-37 dB less sensitive in 470-700 MHz
#     (default_gain_profile.json). "Suggest gain" picks the step for a range.
# The same values stand in qml/ScanConfig.qml and qml/DeviceConfigPopup.qml.
# V22.0: taken from the core (scanner/config.py TESTED), the one place of these values
FACTORY = dict(sampleRate=config.TESTED['sample_rate'] / 1e3, gain=config.TESTED['gain'],
               windowSize=config.TESTED['window_size'],
               samplesPerSweep=config.TESTED['samples_per_sweep'],
               sweepsPerScan=config.TESTED['sweeps_per_scan'],
               sweepOverlapRatio=config.TESTED['sweep_overlap_ratio'])
# what a fresh installation had up to V20.7.3 (replaced once, only when all six
# values are still exactly these - see main.qml)
FACTORY_OLD = dict(sampleRate=2048., gain=0., windowSize=128, samplesPerSweep=8192,
                   sweepsPerScan=20, sweepOverlapRatio=0.5)


def _profile_key(device_info):
    """V23: the receiver profile of a device of the list; None: RTL-SDR."""
    return 'airspy_mini' if getattr(device_info, 'driver', None) == 'airspy' else None


class ScanConfigData(GenericQObject):
    _n_startFreq = Signal()
    _n_endFreq = Signal()
    _n_samplesPerSweep = Signal()
    _n_sweepsPerScan = Signal()
    _n_sweepOverlapRatio = Signal()
    _n_windowType = Signal()
    _n_windowSize = Signal()
    _n_cleanRipple = Signal()
    _n_cleanSpurs = Signal()
    _n_cleanImages = Signal()
    _n_markOverlaps = Signal()
    _n_cleanFloor = Signal()
    _n_autoGain = Signal()
    _n_verifyPeaks = Signal()
    _n_bandGain = Signal()
    _n_scanRanges = Signal()
    configUpdate = Signal()
    def __init__(self, *args):
        self._startFreq = 470.
        self._endFreq = 536.
        # V20.8: the settings every test and every measurement of this fork
        # was made with (see FACTORY above); before: 8192 x 20, 0.5, 128
        self._samplesPerSweep = FACTORY['samplesPerSweep']
        self._sweepsPerScan = FACTORY['sweepsPerScan']
        self._sweepOverlapRatio = FACTORY['sweepOverlapRatio']
        self._windowType = config.TESTED['window_type']
        self._windowSize = FACTORY['windowSize']
        # V21.0: Smoothing and Scaling are gone (audit A4): both changed the
        # levels after the scan was saved, so the graph and the exported
        # files differed from the history. Their saved settings are ignored.
        # V22.0: the switches come from the core (scanner/config.py TESTED)
        self._cleanRipple = config.TESTED['clean_ripple']
        self._cleanSpurs = config.TESTED['clean_spurs']
        self._cleanImages = config.TESTED['clean_images']   # V20.9: marked, not hidden
        self._markOverlaps = False          # V23.2: peaks that one tile only shows are marked (off)
        self._cleanFloor = config.TESTED['clean_floor']
        self._autoGain = config.TESTED['auto_gain']
        self._verifyPeaks = config.TESTED['verify_peaks']   # V21.2: second-gain check
        self._bandGain = config.TESTED['band_gain']         # V22.7: own gain per band
        self._scanRanges = ''
        self._receiver = None               # V23: profile key, None: RTL-SDR
        super().__init__(*args)

    def use_receiver(self, key):
        """V23: the Overlap Ratio follows the profile of the selected receiver
        while it is the default of the previous one; a value chosen by the user
        stays."""
        from wwb_scanner.receivers.profile import get_profile
        old = 2 * get_profile(self._receiver).tile_step_ratio
        new = 2 * get_profile(key).tile_step_ratio
        self._receiver = key
        if abs(new - old) > 1e-9 and abs(float(self.sweepOverlapRatio) - old) < 1e-9:
            self.sweepOverlapRatio = new

    def _generic_property_changed(self, attr, old_value, new_value):
        self.configUpdate.emit()

    def _g_startFreq(self): return self._startFreq
    def _s_startFreq(self, value): self._generic_setter('_startFreq', value)
    startFreq = Property(float, _g_startFreq, _s_startFreq, notify=_n_startFreq)

    def _g_endFreq(self): return self._endFreq
    def _s_endFreq(self, value): self._generic_setter('_endFreq', value)
    endFreq = Property(float, _g_endFreq, _s_endFreq, notify=_n_endFreq)

    def _g_samplesPerSweep(self): return self._samplesPerSweep
    def _s_samplesPerSweep(self, value): self._generic_setter('_samplesPerSweep', value)
    samplesPerSweep = Property(int, _g_samplesPerSweep, _s_samplesPerSweep, notify=_n_samplesPerSweep)

    def _g_sweepsPerScan(self): return self._sweepsPerScan
    def _s_sweepsPerScan(self, value): self._generic_setter('_sweepsPerScan', value)
    sweepsPerScan = Property(int, _g_sweepsPerScan, _s_sweepsPerScan, notify=_n_sweepsPerScan)

    def _g_sweepOverlapRatio(self): return self._sweepOverlapRatio
    def _s_sweepOverlapRatio(self, value): self._generic_setter('_sweepOverlapRatio', value)
    sweepOverlapRatio = Property(float, _g_sweepOverlapRatio, _s_sweepOverlapRatio, notify=_n_sweepOverlapRatio)

    def _g_windowType(self): return self._windowType
    def _s_windowType(self, value): self._generic_setter('_windowType', value)
    windowType = Property(str, _g_windowType, _s_windowType, notify=_n_windowType)

    def _g_windowSize(self): return self._windowSize
    def _s_windowSize(self, value): self._generic_setter('_windowSize', value)
    windowSize = Property(int, _g_windowSize, _s_windowSize, notify=_n_windowSize)

    def _g_cleanRipple(self): return self._cleanRipple
    def _s_cleanRipple(self, value): self._generic_setter('_cleanRipple', value)
    cleanRipple = Property(bool, _g_cleanRipple, _s_cleanRipple, notify=_n_cleanRipple)

    def _g_cleanSpurs(self): return self._cleanSpurs
    def _s_cleanSpurs(self, value): self._generic_setter('_cleanSpurs', value)
    cleanSpurs = Property(bool, _g_cleanSpurs, _s_cleanSpurs, notify=_n_cleanSpurs)

    def _g_cleanImages(self): return self._cleanImages
    def _s_cleanImages(self, value): self._generic_setter('_cleanImages', value)
    cleanImages = Property(bool, _g_cleanImages, _s_cleanImages, notify=_n_cleanImages)

    def _g_markOverlaps(self): return self._markOverlaps
    def _s_markOverlaps(self, value): self._generic_setter('_markOverlaps', value)
    markOverlaps = Property(bool, _g_markOverlaps, _s_markOverlaps, notify=_n_markOverlaps)

    def _g_cleanFloor(self): return self._cleanFloor
    def _s_cleanFloor(self, value): self._generic_setter('_cleanFloor', value)
    cleanFloor = Property(bool, _g_cleanFloor, _s_cleanFloor, notify=_n_cleanFloor)

    def _g_autoGain(self): return self._autoGain
    def _s_autoGain(self, value): self._generic_setter('_autoGain', value)
    autoGain = Property(bool, _g_autoGain, _s_autoGain, notify=_n_autoGain)

    def _g_verifyPeaks(self): return self._verifyPeaks
    def _s_verifyPeaks(self, value): self._generic_setter('_verifyPeaks', value)
    verifyPeaks = Property(bool, _g_verifyPeaks, _s_verifyPeaks, notify=_n_verifyPeaks)

    def _g_bandGain(self): return self._bandGain
    def _s_bandGain(self, value): self._generic_setter('_bandGain', value)
    bandGain = Property(bool, _g_bandGain, _s_bandGain, notify=_n_bandGain)

    # V18: several ranges as JSON '[[470, 534], [823, 832]]'; '' = one range
    def _g_scanRanges(self): return self._scanRanges
    def _s_scanRanges(self, value): self._generic_setter('_scanRanges', value or '')
    scanRanges = Property(str, _g_scanRanges, _s_scanRanges, notify=_n_scanRanges)

CAL_OLD_DAYS = 30
READY_POLL_S = 0.1
# V22.8 (external audit A5): closing the window during a scan stops it and
# waits this long for the scan thread (the tile being read, then the measured
# part is cropped, cleaned and saved, and the dongle closed)
QUIT_WAIT_S = 15.

_INTERFACES = weakref.WeakSet()     # every ScannerInterface (QML makes them)


def shutdown_all(timeout=QUIT_WAIT_S):
    """V22.8 (audit A5): stop every running scan and wait for its threads.
    True when no thread of a scan is left running."""
    deadline = time.monotonic() + timeout
    ok = True
    for si in list(_INTERFACES):
        try:
            ok = si.shutdown(max(0., deadline - time.monotonic())) and ok
        except Exception:
            logger.exception('stopping the scan at exit')
            ok = False
    return ok


def _wait_scanner_ready(scanner):
    """V20.8: wait until the scan runs OR has ended. A scan that fails before
    it starts (dongle missing or busy) never sets _running; waiting for that
    alone left a thread behind for ever and the program crashed on exit."""
    while not scanner._running.wait(READY_POLL_S):
        if scanner._stopped.is_set():
            return False
    return True
STEPS_WARN_DB = 6.     # a table this far off nominal: an anchor was probably compressed


def _short_date(text):
    """'2026-11-10 18:18:05' -> '10.11 18:18'"""
    t = str(text or '')
    if len(t) >= 16 and t[4] == '-' and t[7] == '-':
        return '%s.%s %s' % (t[8:10], t[5:7], t[11:16])
    return t[:16] or '?'


def _age_days(text):
    import datetime
    try:
        t = datetime.datetime.strptime(str(text)[:19], '%Y-%m-%d %H:%M:%S')
    except (TypeError, ValueError):
        return None
    return (datetime.datetime.now() - t).days


def _floor_info(cleanup, gain, sample_rate, window=None, period=None):
    if gain is None:
        return {'floorState': 'none', 'floorText': 'gain unknown', 'floorTip': ''}
    prof, why = cleanup.find_profile(gain, sample_rate, period, window)
    if prof is None and 'tile step' in why:
        return {'floorState': 'warn', 'floorText': 'made with another tile step - calibrate again',
                'floorTip': 'The calibration was made with another Overlap Ratio: the floor is not levelled. '
                            'Calibrate again with the settings you scan with.'}
    if prof is None and 'broken' in why:
        return {'floorState': 'warn', 'floorText': 'broken - calibrate again without antenna', 'floorTip': why}
    if prof is None:
        return {'floorState': 'none',
                'floorText': 'none for %s - the floor is not levelled' % cleanup.receiver_profile().gain_text(gain),
                'floorTip': 'No calibration for this gain (%s). Spurs and ripple are still removed; '
                            'the floor is levelled only with a calibration made at the same gain.' % why}
    m = prof.get('meta', {})
    created = m.get('created')
    rtl = cleanup.receiver_profile(m.get('device_key', 'rtlsdr')).has_rtl_artifacts
    # another receiver: what sticks out without antenna are its own lines
    ext = (prof.get('external') or []) if rtl else []
    parts = [_short_date(created), cleanup.receiver_profile().gain_text(m.get('gain', gain))]
    state = 'ok'
    if rtl:
        parts.append('%d spurs' % len(prof.get('spurs', [])))
    elif 'own_lines_cal' in m:
        parts.append('%d own lines' % len(m['own_lines_cal']))
    else:
        parts.append('own lines not stored - calibrate again')
        state = 'warn'
    age = _age_days(created)
    if ext:
        parts.append('%d outside' % len(ext))
        state = 'warn'
    if age is not None and age > CAL_OLD_DAYS:
        parts.append('%d days old' % age)
        state = 'warn'
    tip = cleanup.status_text(gain, sample_rate, window)
    if ext:
        tip += ' Outside signals mean the antenna was not fully off: calibrate again without antenna.'
    return {'floorState': state, 'floorText': ' \u00b7 '.join(parts), 'floorTip': tip}


def _steps_info(gain_cal, sample_rate):
    table = gain_cal.load_table(sample_rate)
    if table is None:
        return {'stepsState': 'none', 'stepsText': 'none - Overload uses the nominal steps',
                'stepsTip': gain_cal.status_text(sample_rate)}
    worst = table.get('worst') or {}
    err = float(worst.get('err', 0.) or 0.)
    parts = [_short_date(table.get('date')), '%d/%d steps' % (table.get('measured', 0), table.get('total', 0))]
    state = 'ok'
    if abs(err) > STEPS_WARN_DB:
        parts.append('%+.1f dB at %.0f MHz - calibrate again' % (err, worst.get('f_mhz', 0.)))
        state = 'warn'
    else:
        parts.append('\u00b1%.1f dB of nominal' % abs(err))
    tip = gain_cal.status_text(sample_rate)
    if state == 'warn':
        tip += (' So large a difference usually means a strong signal was compressed during the '
                'calibration; since V20.6.1 such readings are not used - run the calibration again.')
    return {'stepsState': state, 'stepsText': ' \u00b7 '.join(parts), 'stepsTip': tip}


def _ppm_info():
    """The saved frequency correction of the active receiver (scanner/cell_ppm.py)."""
    from wwb_scanner.scanner import cell_ppm
    saved = cell_ppm.load()
    if saved is None:
        return {'ppmState': 'none', 'ppmText': 'not measured - frequencies are not corrected'}
    day = saved['measured']
    if len(day) == 10 and day[4] == day[7] == '-':
        day = '%s.%s.%s' % (day[8:], day[5:7], day[:4])
    return {'ppmState': 'ok', 'ppmText': ' \u00b7 '.join(p for p in (day, '%+.2f ppm' % saved['correction']) if p)}


MAX_PASSES = 20


class ScannerInterface(GenericQObject):
    _n_running = Signal()
    _n_scanConfig = Signal()
    _n_deviceInfo = Signal()
    _n_gain = Signal()
    _n_sampleRate = Signal()
    _n_spectrum = Signal()
    _n_progress = Signal()
    _n_phase = Signal()
    _n_scannerInitialized = Signal()
    _n_calibrating = Signal()
    _n_scaleCheck = Signal()            # V23.2
    _n_recheck = Signal()               # V23.6: the narrow check
    _n_passes = Signal()
    _n_passNow = Signal()
    scaleCheckChanged = Signal()        # V23.2: for the buttons of the settings window
    scannerRunState = Signal(bool)
    calibrationChanged = Signal()
    def __init__(self, *args):
        self._running = False
        self._scanConfig = None
        self._deviceInfo = None
        self._gain = None
        self._sampleRate = None
        self._spectrum = None
        self._scannerInitialized = False
        self._progress = -1
        self._phase = ''
        self._calibrating = False
        self._gain_calibrating = False      # V20.5
        self._scale_checking = False        # V23.2: the FM check of the frequency scale
        self._scale_text = ''
        self._scale_kind = ''        # whose text it is: 'fm' or 'ppm'
        self._scale_thread = None
        self._scale_scanner = None
        self._rechecking = False            # V23.6: the narrow re-read of candidates
        self._recheck_text = ''
        self._recheck_rows = []
        self._recheck_thread = None
        self._recheck_stop = threading.Event()
        self._watching = False              # V23.6: View > Watch frequencies (uses the thread of the check)
        self._watch_text = ''
        self._watch_rows = []
        self._watch_round = 0.0
        self._passes = 1                    # max hold: scans in a row
        self._passNow = 0                  # 0: not in a scan of several passes
        self._stop_passes = False
        super().__init__(*args)
        self.scanner = None
        self.scan_thread = None
        self.scan_init_thread = None
        self.last_result = None          # V22.1: service.ScanResult of the last scan
        _INTERFACES.add(self)            # V22.8: found at exit (shutdown_all)

    def shutdown(self, timeout=QUIT_WAIT_S):
        """V22.8 (external audit A5): the program is closing. A running scan
        is stopped and its threads are waited for (up to ``timeout`` s), so
        no Qt thread is destroyed while it runs (that ended the program
        with 0xC0000409) and the dongle is closed by the scan as always.
        The main event loop has ended by now: the threads are ended here,
        not through the signals of the window. True when none is left."""
        self._stop_passes = True
        scanner = self.scanner
        threads = [t for t in (self.scan_thread, self.scan_init_thread) if t is not None]
        check = self._scale_thread
        if check is not None and check.is_alive():          # V23.2: the FM check scan
            if self._scale_scanner is not None:
                self._scale_scanner.request_stop()
            check.join(timeout)
            if check.is_alive():
                logger.error('the frequency scale check did not end within %.1f s of closing the window', timeout)
                return False
        recheck = self._recheck_thread
        if recheck is not None and recheck.is_alive():      # V23.6: the narrow check
            self._recheck_stop.set()
            recheck.join(timeout)
            if recheck.is_alive():
                logger.error('the narrow check did not end within %.1f s of closing the window', timeout)
                return False
        if scanner is None and not threads:
            return True
        if scanner is not None and scanner.request_stop():
            logger.info('the window is closing during a scan: stopping the scan')
        deadline = time.monotonic() + timeout
        ok = True
        for t in threads:
            qt_thread = getattr(t, '_thread', None)
            if qt_thread is None:
                continue
            # quit() is thread safe: the thread's event loop ends after the
            # work it is doing (the scan) has returned
            qt_thread.quit()
            left_ms = int(max(0., deadline - time.monotonic()) * 1000)
            if not qt_thread.wait(left_ms):
                ok = False
        if not ok:
            logger.error('the scan did not end within %.1f s of closing the window '
                         '(a USB call hangs?)', timeout)
        return ok

    @property
    def startFreq(self): return self.scanConfig.startFreq

    @property
    def endFreq(self): return self.scanConfig.endFreq

    def _g_running(self): return self._running
    def _s_running(self, value):
        if value == self._running:
            return
        self._running = value
        if not value and getattr(self, '_dongle_waits', False) and self._deviceInfo is not None:
            self._dongle_waits = False
            self._use_dongle(self._deviceInfo)      # a dongle chosen while the scan ran (D-3)
        self._n_running.emit()
        self.scannerRunState.emit(value)
    running = Property(bool, _g_running, _s_running, notify='_n_running')

    def _g_scannerInitialized(self): return self._scannerInitialized
    def _s_scannerInitialized(self, value): self._generic_setter('_scannerInitialized', value)
    scannerInitialized = Property(bool, _g_scannerInitialized, _s_scannerInitialized, notify=_n_scannerInitialized)

    def _g_scanConfig(self): return self._scanConfig
    def _s_scanConfig(self, value):
        self._generic_setter('_scanConfig', value)
        self._follow_receiver()

    def _follow_receiver(self):
        if self._scanConfig is not None and self._deviceInfo is not None:
            self._scanConfig.use_receiver(_profile_key(self._deviceInfo))
    scanConfig = Property(ScanConfigData, _g_scanConfig, _s_scanConfig, notify=_n_scanConfig)

    def _g_deviceInfo(self): return self._deviceInfo
    def _s_deviceInfo(self, value):
        changed = value is not self._deviceInfo
        self._generic_setter('_deviceInfo', value)
        if changed:
            self._follow_receiver()
        if changed and value is not None:
            self._dongle_waits = self.running       # the running scan keeps its own calibrations
            if not self.running:
                self._use_dongle(value)

    def _use_dongle(self, value):
        # V22.4: the calibrations shown and used are those of this dongle
        serial = getattr(value, 'device_serial', None)
        if serial is None:
            return
        try:
            from wwb_scanner import dongles
            dongles.use(serial, getattr(value, 'tuner_type', None),
                        getattr(value, 'model', None) or None,
                        profile=_profile_key(value))
        except Exception:
            logger.exception('dongle %r', serial)
        self.calibrationChanged.emit()
    deviceInfo = Property(QtCore.QObject, _g_deviceInfo, _s_deviceInfo, notify=_n_deviceInfo)

    def _g_gain(self): return self._gain
    def _s_gain(self, value): self._generic_setter('_gain', value)
    gain = Property(float, _g_gain, _s_gain, notify=_n_gain)

    def _g_sampleRate(self): return self._sampleRate
    def _s_sampleRate(self, value): self._generic_setter('_sampleRate', value)
    sampleRate = Property(float, _g_sampleRate, _s_sampleRate, notify=_n_sampleRate)

    def _g_spectrum(self): return self._spectrum
    def _s_spectrum(self, value): self._generic_setter('_spectrum', value)
    spectrum = Property(object, _g_spectrum, _s_spectrum, notify=_n_spectrum)

    def _g_progress(self): return self._progress
    def _s_progress(self, value): self._generic_setter('_progress', value)
    progress = Property(float, _g_progress, _s_progress, notify=_n_progress)
    # V23.1: what the program does after the last tile (shown instead of the time left)
    def _g_phase(self): return self._phase
    def _s_phase(self, value): self._generic_setter('_phase', value)
    phase = Property(str, _g_phase, _s_phase, notify=_n_phase)

    def _g_calibrating(self): return self._calibrating
    def _s_calibrating(self, value): self._generic_setter('_calibrating', value)
    calibrating = Property(bool, _g_calibrating, _s_calibrating, notify=_n_calibrating)

    def _g_passes(self): return self._passes
    def _s_passes(self, value):
        self._generic_setter('_passes', min(MAX_PASSES, max(1, int(value))))
    passes = Property(int, _g_passes, _s_passes, notify=_n_passes)
    def _g_passNow(self): return self._passNow
    def _s_passNow(self, value): self._generic_setter('_passNow', value)
    passNow = Property(int, _g_passNow, _s_passNow, notify=_n_passNow)

    def passes_of_next_scan(self):
        """Max hold is for ordinary scans: calibrations are one pass."""
        from wwb_scanner import service
        return self.passes if self.kind() == service.SCAN else 1

    def kind(self):
        """V22.1: kind of the next scan (wwb_scanner/service.py)."""
        from wwb_scanner import service
        if self._gain_calibrating:
            return service.GAIN_CALIBRATION
        if self.calibrating:
            return service.FLOOR_CALIBRATION
        return service.SCAN

    def start_problem(self):
        """V20.8: why the scan can not start, as a text for the window, or ''.
        V22.1: the rules are in the core (service.start_problem); here only
        what the window itself must have ready."""
        from wwb_scanner import service
        if self.deviceInfo is None:
            return service.NO_DONGLE_TEXT
        if self.scanConfig is None:
            return 'The scan settings are not ready yet.'
        try:
            base = self.user_scan_config()
        except (TypeError, ValueError):
            return 'The sample rate is not set: enter it in Device Settings (for example 2400).'
        return service.start_problem(base, self.kind())

    def _begin(self, calibrating=False, gain_calibrating=False):
        """V20.8: every scan starts here. If it can not start, the reason is
        shown and nothing is left behind - above all not the calibration flags:
        'Calibrate' pressed without a dongle used to turn the NEXT ordinary
        Start into a calibration scan."""
        if self.running or self._scale_checking or self._rechecking:     # V23.2: the dongle is in use
            if self._rechecking:            # V23.6: say why Start does nothing
                logging.getLogger('wwb_scanner.status').info(      # not the banner: nothing is broken
                    'The dongle is busy: stop the narrow check or the watch first.')
            return False
        self.calibrating = bool(calibrating)
        self._gain_calibrating = bool(gain_calibrating)
        started = False
        try:
            why = self.start_problem()
            if why:
                logging.getLogger('wwb_scanner.ui').error(why)
            else:
                self._start()
                started = True
        except Exception as exc:
            logging.getLogger('wwb_scanner.ui').error('The scan did not start: %s', exc, exc_info=True)
        finally:
            if not started:
                self.calibrating = False
                self._gain_calibrating = False
                self.scan_thread = None
                self.scanner = None
                self.progress = -1
                self.running = False
        return started

    def user_scan_config(self):
        """V22.1: the user's settings from the window, as a core ScanConfig."""
        conf = config.ScanConfig()
        conf.scan_range = [self.startFreq, self.endFreq]
        conf.device.serial_number = self.deviceInfo.device_serial if self.deviceInfo is not None else None
        # V22.4: opens the chosen one of two dongles with the same serial number
        idx = getattr(self.deviceInfo, 'device_index', None) if self.deviceInfo is not None else None
        conf.device.device_index = int(idx) if isinstance(idx, (int, float)) and idx >= 0 else None
        key = _profile_key(self.deviceInfo)     # V23: None for the RTL-SDR
        if key is not None:
            conf.device.profile = key
        conf.device.gain = self.gain
        conf.sampling.sample_rate = float(self.sampleRate) * 1e3
        sc = self.scanConfig
        conf.sampling.samples_per_sweep = sc.samplesPerSweep
        conf.sampling.sweeps_per_scan = sc.sweepsPerScan
        conf.sampling.sweep_overlap_ratio = sc.sweepOverlapRatio
        conf.sampling.window_size = sc.windowSize
        conf.sampling.window_type = sc.windowType
        conf.sampling.auto_gain = bool(getattr(sc, 'autoGain', False))
        conf.sampling.verify_peaks = bool(getattr(sc, 'verifyPeaks', False))
        conf.sampling.band_gain = bool(getattr(sc, 'bandGain', False))     # V22.7
        conf.processing.clean_ripple = bool(getattr(sc, 'cleanRipple', False))
        conf.processing.clean_spurs = bool(getattr(sc, 'cleanSpurs', False))
        conf.processing.clean_images = bool(getattr(sc, 'cleanImages', False))
        conf.processing.mark_overlaps = bool(getattr(sc, 'markOverlaps', False))    # V23.2
        conf.processing.clean_floor = bool(getattr(sc, 'cleanFloor', False))
        segs = self.scan_segments()
        if len(segs) > 1:
            conf.scan_ranges = [list(s) for s in segs]
            conf.scan_range = [segs[0][0], segs[-1][1]]
        return conf

    def build_scan_config(self):
        """Settings of the next scan (V22.1: the rules of the calibration
        scans are in the core, service.prepare)."""
        from wwb_scanner import service
        return service.prepare(self.kind(), self.user_scan_config())[0]

    def scan_segments(self):
        """V18: [(lo, hi)] of the next scan (several when Bands chose them)."""
        from wwb_scanner import bands
        rs = bands.parse_ranges(getattr(self.scanConfig, 'scanRanges', ''))
        segs = bands.scan_segments(rs)[0] if rs else []
        return segs if len(segs) > 1 else []

    def _tile_period(self):
        """Tile step, in points, of the next scan; None when it can not be told."""
        from wwb_scanner.scanner.main import tile_period
        from wwb_scanner.scanner.sample_processing import tile_keep
        try:
            if _profile_key(self.deviceInfo) is not None:
                return None             # another receiver has its own tiles
            return tile_period(int(round(float(self.sampleRate) * 1e3)), self.scanConfig.sweepOverlapRatio,
                               self._effective_window(), tile_keep(None))
        except Exception:
            logger.debug('tile step of the scan not known', exc_info=True)
            return None

    def _effective_window(self):
        """V23.2: the Window Size the scan will use (the floor calibration is per window)."""
        from wwb_scanner.scanner import config as scan_config
        try:
            w = self.scanConfig.windowSize
            if not w:
                return None
            return scan_config.effective_window(w, (self.sampleRate or 0) * 1e3)
        except Exception:
            logger.debug('window of the scan not known', exc_info=True)
            return None

    @Slot(result=str)
    def calibrationStatus(self):
        """One line about the dongle calibration for the current gain."""
        from wwb_scanner.scanner import cleanup, gain_cal
        try:
            text = cleanup.status_text(self.gain, (self.sampleRate or 0) * 1e3, self._effective_window())
        except Exception as exc:
            text = 'calibration: %s' % exc
        try:
            text += '\n' + gain_cal.status_text((self.sampleRate or 0) * 1e3)    # V20.5
        except Exception as exc:
            text += '\ngain steps: %s' % exc
        return text

    @Slot(result='QVariantMap')
    def calibrationInfo(self):
        """V20.7: the two calibrations for the Scan settings, short:
        {floor,steps}{State: ok|warn|none, Text, Tip}."""
        from wwb_scanner.scanner import cleanup, gain_cal
        from wwb_scanner import dongles, models
        sr = (self.sampleRate or 0) * 1e3
        out = {}
        try:
            # V22.4: whose calibrations these are
            other = dongles.active_other()      # V23: for example an Airspy
            serial = dongles.active() if other is None else other[1]
            if other is not None:
                from wwb_scanner.receivers.profile import get_profile
                parts = (get_profile(other[0]).name, serial or '(no serial number)')
                name, text = '%s %s' % parts, 'Calibrations of the %s %s' % parts
            else:
                # V22.15: the model of the RTL-SDR after its serial number
                model = models.SHORT_NAMES.get(dongles.active_model())
                parts = (serial or '(no serial number)', ', %s' % model if model else '')
                name, text = '%s%s' % parts, 'Calibrations of the dongle %s%s' % parts
            if serial is None:
                text = name = 'No dongle seen yet'
            out.update(dongleText=text, dongleName=name)       # name: next to the title of the block
        except Exception as exc:
            out['dongleText'] = out['dongleName'] = 'dongle: %s' % exc
        try:
            out.update(_floor_info(cleanup, self.gain, sr, self._effective_window(), self._tile_period()))
        except Exception as exc:
            out.update(floorState='warn', floorText='can not be read: %s' % exc, floorTip='')
        try:
            if _profile_key(self.deviceInfo) is not None:
                # the Airspy has no gain step calibration: its steps are a built-in table
                out.update(stepsState='none', stepsText='built-in table - no calibration for the Airspy',
                           stepsTip='')
            else:
                out.update(_steps_info(gain_cal, sr))
        except Exception as exc:
            out.update(stepsState='warn', stepsText='can not be read: %s' % exc, stepsTip='')
        try:
            out.update(_ppm_info())
        except Exception as exc:
            out.update(ppmState='warn', ppmText='can not be read: %s' % exc)
        # V23.1: the window shows these texts in its language
        from wwb_scanner.ui.pyside import i18n
        return {k: (i18n.translate_message(v) if isinstance(v, str) else v) for k, v in out.items()}

    @Slot(float, str, result=str)
    def gainText(self, gain, driver):
        """V23: a gain with its unit; ``driver``: of the chosen device."""
        from wwb_scanner.receivers.profile import get_profile
        from wwb_scanner.ui.pyside import i18n
        return i18n.with_units(i18n.translate_message(
            get_profile('airspy_mini' if driver == 'airspy' else None).gain_text(gain)))

    @Slot(bool, result='QVariantList')
    def suggestGain(self, auto_gain):
        """V20.6: [gain or -1, text] for the next scan from the gain profile."""
        from wwb_scanner.scanner import gain_profile
        from wwb_scanner.ui.pyside import i18n
        try:
            ranges = self.scan_segments() or [(self.startFreq, self.endFreq)]
            ranges = [(float(lo), float(hi)) for lo, hi in ranges]
            if _profile_key(self.deviceInfo) is not None:
                # V23: another receiver has its own profile, in its own gain values
                g, text = gain_profile.suggest_airspy(ranges)
                return [-1. if g is None else float(g), i18n.translate_message(text)]
            gains = list(getattr(self.deviceInfo, 'gains', None) or []) or None
            g, text = gain_profile.suggest(ranges, bool(auto_gain), gains)
        except Exception as exc:
            logger.exception('suggestGain')
            return [-1., 'Suggest gain: %s' % exc]
        return [-1. if g is None else float(g), i18n.translate_message(text)]

    @Slot()
    def calibrateGains(self):
        """V20.5: measure the real gain steps on signals of the air (antenna on)."""
        self._begin(gain_calibrating=True)

    def _g_scaleChecking(self): return self._scale_checking
    scaleChecking = Property(bool, _g_scaleChecking, notify=_n_scaleCheck)
    def _g_scaleCheckText(self): return self._scale_text
    scaleCheckText = Property(str, _g_scaleCheckText, notify=_n_scaleCheck)
    def _g_scaleCheckKind(self): return self._scale_kind
    scaleCheckKind = Property(str, _g_scaleCheckKind, notify=_n_scaleCheck)

    @Slot()
    def checkFrequencyScale(self):
        """V23.2: scan the FM band (87.5-108 MHz, not saved) and say whether the
        stations lie on the 100 kHz grid (wwb_scanner/scanner/fm_scale.py).
        Changes no setting and no scan; not while a scan runs."""
        from wwb_scanner.ui.pyside import i18n
        if self.running or self._scale_checking or self._rechecking:
            return
        self._scale_kind = 'fm'
        why = self.start_problem()
        if why:
            logging.getLogger('wwb_scanner.ui').error(why)
            self._set_scale_text(i18n.translate_message(why), False)
            return
        try:
            base = self.user_scan_config()
        except (TypeError, ValueError) as exc:
            self._set_scale_text(i18n.translate_message('Frequency scale not checked: %s' % exc), False)
            return
        self._set_scale_text(i18n.translate_message('Checking the frequency scale (FM 87.5-108 MHz)...'), True)
        def work():
            from wwb_scanner.scanner import fm_scale
            result = fm_scale.run_check(base, on_scanner=lambda sc: setattr(self, '_scale_scanner', sc))
            self._scale_scanner = None
            logging.getLogger('wwb_scanner.status').info('%s', result.text)
            self._set_scale_text(i18n.translate_message(result.text), False)
        self._scale_thread = threading.Thread(target=work, name='fm-scale-check', daemon=True)
        self._scale_thread.start()

    @Slot()
    def measureFrequencyError(self):
        """Measure the ppm error of the dongle on 4G/5G cells (scanner/cell_ppm.py) and save the
        correction for this dongle. Shares the busy flag, the text line and the thread of the
        frequency scale check, so neither a scan nor the other check runs meanwhile."""
        from wwb_scanner.ui.pyside import i18n
        if self.running or self._scale_checking or self._rechecking:
            return
        self._scale_kind = 'ppm'
        why = self.start_problem()
        if why:
            logging.getLogger('wwb_scanner.ui').error(why)
            self._set_scale_text(i18n.translate_message(why), False)
            return
        try:
            base = self.user_scan_config()
        except (TypeError, ValueError) as exc:
            self._set_scale_text(i18n.translate_message('Frequency error not measured: %s' % exc), False)
            return
        stop = threading.Event()
        self._scale_scanner = types.SimpleNamespace(request_stop=stop.set)     # for shutdown()
        self._set_scale_text('', True)

        def work():
            from wwb_scanner.scanner import cell_ppm
            result = cell_ppm.run(base, should_stop=stop.is_set,
                                  on_progress=lambda t: self._set_scale_text(i18n.translate_message(t), True))
            self._scale_scanner = None
            logging.getLogger('wwb_scanner.status').info('%s', result.text)
            self._set_scale_text(i18n.translate_message(result.text), False)
        self._scale_thread = threading.Thread(target=work, name='cell-ppm', daemon=True)
        self._scale_thread.start()

    def _set_scale_text(self, text, checking):
        self._scale_text = text
        self._scale_checking = bool(checking)
        self._n_scaleCheck.emit()
        self.scaleCheckChanged.emit()

    def _g_recheckRunning(self): return self._rechecking
    recheckRunning = Property(bool, _g_recheckRunning, notify=_n_recheck)
    def _g_recheckText(self): return self._recheck_text
    recheckText = Property(str, _g_recheckText, notify=_n_recheck)
    def _g_recheckRows(self): return self._recheck_rows
    recheckRows = Property('QVariantList', _g_recheckRows, notify=_n_recheck)
    def _g_watchRunning(self): return self._watching
    watchRunning = Property(bool, _g_watchRunning, notify=_n_recheck)
    def _g_watchText(self): return self._watch_text
    watchText = Property(str, _g_watchText, notify=_n_recheck)
    def _g_watchRows(self): return self._watch_rows
    watchRows = Property('QVariantList', _g_watchRows, notify=_n_recheck)
    def _g_watchRound(self): return self._watch_round
    watchRound = Property(float, _g_watchRound, notify=_n_recheck)     # seconds of the last round

    @Slot('QVariantList')
    def narrowCheck(self, cands):
        """V23.6: read the frequencies ``cands`` ([{f, why}], graph.narrow_candidates) again with narrow bins
        (scanner/recheck.py). Changes no setting and no scan; not while a scan or another check runs."""
        from wwb_scanner.ui.pyside import i18n
        if self.running or self._scale_checking or self._rechecking:
            return
        cands = [dict(f=float(c['f']), why=str(c['why'])) for c in cands or []]
        why = self.start_problem()
        base = None
        if why:
            logging.getLogger('wwb_scanner.ui').error(why)
        else:
            try:
                base = self.user_scan_config()
            except (TypeError, ValueError) as exc:
                why = 'Narrow check failed: %s' % exc
        if why:
            self._set_recheck(i18n.translate_message(why), False, [])
            return
        self._recheck_stop.clear()
        self._set_recheck(i18n.translate_message('Reading %d frequencies again (narrow bins)...' % len(cands)),
                          True, [])

        def work():
            from wwb_scanner.scanner import recheck
            result = recheck.run(base, cands, should_stop=self._recheck_stop.is_set)
            logging.getLogger('wwb_scanner.status').info('%s', result.text)
            for row in result.rows:
                logger.info('narrow check: %s', row)
            self._set_recheck(i18n.translate_message(result.text), False, result.rows)
        self._recheck_thread = threading.Thread(target=work, name='narrow-check', daemon=True)
        self._recheck_thread.start()

    @Slot()
    def stopNarrowCheck(self):
        if not self._watching:
            self._recheck_stop.set()

    @Slot('QVariantList')
    def watchFrequencies(self, cands):
        """V23.6: listen to ``cands`` (ScanAids.watchList) round after round until ``stopWatch``
        (scanner/recheck.py). Changes no setting and no scan; not while a scan or a check runs."""
        from wwb_scanner.ui.pyside import i18n
        if self.running or self._scale_checking or self._rechecking:
            return
        cands = [dict(f=float(c['f']), name=str(c.get('name') or ''), why=str(c['why']),
                      raised=bool(c.get('raised'))) for c in cands or []]
        why = self.start_problem()
        base = None
        if why:
            logging.getLogger('wwb_scanner.ui').error(why)
        else:
            try:
                base = self.user_scan_config()
            except (TypeError, ValueError) as exc:
                why = 'Watch failed: %s' % exc
        if why:
            self._set_watch(i18n.translate_message(why), False, [])
            return
        self._recheck_stop.clear()
        self._watch_round = 0.0
        self._set_watch(i18n.translate_message('Watching %d frequencies...' % len(cands)), True, [])

        def work():
            from wwb_scanner.scanner import recheck
            busy = {}

            def on_pass(rows, passes, seconds):
                for row in rows:                # the log keeps when a frequency was taken and freed
                    if row['busy'] != busy.get(row['f'], False):
                        busy[row['f']] = row['busy']
                        logger.info('watch: %s MHz %s %s (round %d)', row['f'], row['name'],
                                    'signal' if row['busy'] else 'quiet', passes)
                self._watch_round = seconds
                self._set_watch(self._watch_text, True, rows)
            result = recheck.watch(base, cands, should_stop=self._recheck_stop.is_set, on_pass=on_pass)
            logging.getLogger('wwb_scanner.status').info('%s', result.text)
            self._set_watch(i18n.translate_message(result.text), False, result.rows or self._watch_rows)
        self._recheck_thread = threading.Thread(target=work, name='watch', daemon=True)
        self._recheck_thread.start()

    @Slot()
    def stopWatch(self):
        if self._watching:
            self._recheck_stop.set()

    def _set_watch(self, text, running, rows):
        self._watch_text = text
        self._watching = self._rechecking = bool(running)
        self._watch_rows = [dict(r) for r in rows]
        self._n_recheck.emit()

    def _set_recheck(self, text, running, rows):
        self._recheck_text = text
        self._rechecking = bool(running)
        self._recheck_rows = list(rows)
        self._n_recheck.emit()

    @Slot()
    def calibrate(self):
        """Scan 0.5-1766 MHz WITHOUT antenna and save the dongle profile."""
        self._begin(calibrating=True)

    @Slot(result='QVariantMap')
    def factorySettings(self):
        """V20.8: {'now': FACTORY, 'old': FACTORY_OLD} for the one-time
        replacement of untouched old settings (main.qml)."""
        return {'now': dict(FACTORY), 'old': dict(FACTORY_OLD)}

    @Slot(result='QVariantMap')
    def testedSettings(self):
        """V23.1: the sweep and window values the program was tested with
        (config.TESTED), for "Reset to tested values" in Scan settings."""
        t = config.TESTED
        return dict(samplesPerSweep=t['samples_per_sweep'], sweepsPerScan=t['sweeps_per_scan'],
                    sweepOverlapRatio=t['sweep_overlap_ratio'], windowType=t['window_type'],
                    windowSize=t['window_size'])

    @Slot(result='QVariantMap')
    def scanProfiles(self):
        """V23.6 (UX-16): {'fast': values, 'standard': values, 'precise': values} for the profile buttons, the values
        under the names of testedSettings() (without the window type, which a profile leaves alone)."""
        return {name: dict(samplesPerSweep=v['samples_per_sweep'], sweepsPerScan=v['sweeps_per_scan'],
                           sweepOverlapRatio=v['sweep_overlap_ratio'], windowSize=v['window_size'])
                for name, v in config.PROFILES.items()}

    @Slot(str)
    def statusNote(self, text):
        """V20.8: a line for the status bar and the log from QML."""
        logging.getLogger('wwb_scanner.status').info('%s', text)

    @Slot(int, float, result=float)
    def getFreqResolution(self, nfft, fs):
        # V22.10: the window follows the sample rate (config.effective_window)
        from wwb_scanner.scanner.config import effective_window
        n = effective_window(nfft, fs * 1e3)
        if not 1 <= n <= 1 << 20:
            # only from a damaged settings file (the fields have limits): it asked for 9 GB of memory
            return fs * 1e3 / n / 1e6 if n > 0 else 0.
        return get_freq_resolution(n, fs*1e3) / 1e6

    @Slot()
    def start(self):
        self._begin()

    @Slot()
    def stop(self):
        if not self.running:
            return
        self._stop()

    def _start(self):
        from wwb_scanner import service
        self.scannerInitialized = False
        kind = self.kind()
        conf = self.build_scan_config()
        name = service.prepare(kind, self.user_scan_config())[1]
        passes = self.passes_of_next_scan()
        self._stop_passes = False
        first_conf = conf.copy()
        if passes == 1:
            self.scanner = Scanner(config=conf)
        else:               # the history gets the passes together, not each one
            self.scanner = Scanner(config=conf, history=None)
        self.spectrum = self.scanner.spectrum
        self.spectrum.name = name
        self.progress = 0.
        self.phase = ''
        self.running = True
        scanner = self.scanner
        serial = getattr(self.deviceInfo, 'device_serial', None)
        # V22.1: the scan is run and finished by the core (service.run: a
        # floor calibration is saved there); this thread only carries it
        self.last_result = None
        done = [0]
        def attach(sc):
            thread = self.scan_thread
            sc.on_progress = lambda v: thread._on_scanner_progress((done[0] + v) / passes)
            sc.on_phase = thread._on_scanner_phase
        def new_scanner():          # pass 2, 3 ... (in the scan thread)
            sc = Scanner(config=first_conf.copy(), history=None)
            sc.spectrum.name = name
            done[0] += 1
            attach(sc)
            self.scanner = sc
            if self._stop_passes:   # Stop came while it was made
                sc.request_stop(before_run=True)
            self.scan_thread.passStarted.emit(done[0] + 1)
            return sc
        def work():
            if passes == 1:
                self.last_result = service.run(scanner, kind, serial)
            else:
                self.last_result = service.run_passes(
                    scanner, passes, 'max_hold', new_scanner, lambda: self._stop_passes)
        self.scan_thread = ScanThread(target=work)
        attach(self.scanner)
        self.scan_thread.passStarted.connect(self.on_pass_started)
        self.passNow = 1 if passes > 1 else 0
        self.scan_thread.scannerPhase.connect(self.on_scanner_phase)
        self.scan_thread.complete.connect(self.on_scanner_finished)
        self.scan_thread.scannerProgress.connect(self.on_scanner_progress)
        # V20.8: also ends when the scan never starts (see _wait_scanner_ready)
        self.scan_init_thread = QObjectThread(target=lambda: _wait_scanner_ready(scanner))
        self.scan_init_thread.complete.connect(self.on_scanner_ready)
        self.scan_thread.start()
        self.scan_init_thread.start()

    def _stop(self):
        # V21.1 (audit B4): only asks. Waiting here for the scan thread froze
        # the window for as long as a USB read hung (11 s measured, up to 40 s);
        # the end of the scan arrives through on_scanner_finished as always.
        self._stop_passes = True
        if self.scanner is not None:
            if self.scanner.request_stop(before_run=True):
                logging.getLogger('wwb_scanner.status').info('Stopping the scan...')

    @Slot(int)
    def on_pass_started(self, number):
        self.phase = ''
        self.passNow = number

    @Slot()
    def on_scanner_progress(self, value):
        self.progress = value

    @Slot(str)
    def on_scanner_phase(self, text):
        from wwb_scanner.ui.pyside import i18n
        self.phase = i18n.translate_message(text)

    @Slot()
    def on_scanner_finished(self):
        # V18.1: whatever fails after the scan, the window leaves "scanning"
        try:
            if self.scan_thread is not None:
                self.scan_thread.stop()
            logger.info('scan_thread stopped')
            if self.calibrating:
                self._finish_calibration()
            elif self._gain_calibrating:
                self.calibrationChanged.emit()      # V20.5: status set by the scanner
            # V21.0: no smoothing / scaling of the finished scan any more
        except Exception as exc:
            logging.getLogger('wwb_scanner.ui').error('After the scan: %s', exc, exc_info=True)
        finally:
            self.calibrating = False
            self._gain_calibrating = False
            self.scan_thread = None
            self.scanner = None
            self.passNow = 0
            self.running = False
            # V20.8: last, and never in the way of leaving the "scanning" state
            try:
                ScannerInterface._stop_init_thread(self)
            except Exception:
                logger.exception('scan_init_thread')

    def _stop_init_thread(self):
        """V20.8: the scan is over, so the waiting thread ends within
        READY_POLL_S; no thread may outlive its scan."""
        t = getattr(self, 'scan_init_thread', None)
        self.scan_init_thread = None
        if t is None:
            return
        try:
            t.stop()
        except Exception:
            logger.exception('scan_init_thread.stop')

    def _finish_calibration(self):
        """V22.1: the calibration was saved by the core when the scan ended
        (service.run -> service.finish_floor_calibration); the window only
        shows its new state."""
        self.calibrationChanged.emit()

    @Slot()
    def on_scanner_ready(self):
        self.scannerInitialized = True
        self._stop_init_thread()        # V20.8: may already be stopped by the end of the scan


class ScanThread(QObjectThread):
    scannerProgress = Signal(float)
    scannerPhase = Signal(str)
    passStarted = Signal(int)
    def _on_scanner_progress(self, value):
        self.scannerProgress.emit(value)
    def _on_scanner_phase(self, text):
        self.scannerPhase.emit(text)

def register_qml_types():
    QtQml.qmlRegisterType(ScanConfigData, 'ScanTools', 1, 0, 'ScanConfigData')
    QtQml.qmlRegisterType(ScannerInterface, 'ScanTools', 1, 0, 'ScannerInterface')
