from wwb_scanner import events, models
import logging
import threading
import time

from wwb_scanner import scan_dll
from wwb_scanner.receivers import gate
from wwb_scanner.scanner import watchdog

logger = logging.getLogger(__name__)

# V22.8 (external audit A1): opening or closing waits at most this long for
# another thread that holds the dongle (one that hangs in a USB call)
LOCK_WAIT_S = 15.

# V22.9 (external audit AUD-04): opening (finding the dongle and opening its
# USB device) gives up after this long instead of waiting for ever
OPEN_TIMEOUT_S = 20.
# a dongle the driver set up wrong (scan_dll.open_fault) is opened this many times in all
OPEN_ATTEMPTS = 3
REOPEN_AFTER_FAULT_S = 0.5

_OPEN_FAULTS = {
    'tuner': 'The tuner of the dongle was not recognised (a USB error while it was opened)',
    'setup': 'A setting of the dongle was not written (a USB error while it was opened): it is not set '
             'up as it should be',
    'crystal': 'The driver set up the RTL-SDR Blog V4 with the wrong tuner crystal (a USB error while it '
               'was opened): every frequency would be wrong',
}

# V22.8 (external audit B3): dongles left open because a USB call on them
# still hangs. Closing frees the handle under that call (memory corruption,
# 0xC0000374 on the PC); pyrtlsdr closes in __del__, so they are kept here.
_ABANDONED = []


def _log_abandoned():
    """V23.2 (audit 04.12.2026): a line of its own, so that the translated message stays as it is."""
    logger.error('%d dongle(s) stay open until the program ends (not closed, see above)', len(_ABANDONED))


def _usb_stuck(dev):
    """Does a USB call on ``dev`` hang? V22.14 (USB-01): only a call on this
    dongle counts - one hanging call anywhere in the process made every
    dongle opened later "hang" too, and it was never closed."""
    from wwb_scanner.scanner.sample_processing import stuck_usb_calls
    try:
        return bool(stuck_usb_calls()) and gate.active(dev) > 0
    except Exception:
        return False

# V22.0: pyrtlsdr (and with it the dongle library) is loaded when a dongle
# is opened, not when the scanner is imported: the core, its tests and the
# file tools work on a computer without the library. Tests put a simulated
# dongle class here.
RtlSdr = None


def rtlsdr_class():
    global RtlSdr
    if RtlSdr is None:
        from rtlsdr import RtlSdr as _RtlSdr
        RtlSdr = _RtlSdr
    return RtlSdr


# V23: the same for the Airspy backend (libairspy is loaded when it is opened)
Airspy = None


def airspy_class():
    global Airspy
    if Airspy is None:
        from wwb_scanner.receivers.airspy import AirspyReceiver
        Airspy = AirspyReceiver
    return Airspy


def _is_open(dev):
    """pyrtlsdr: device_opened; a Receiver (V22.3): is_open."""
    v = getattr(dev, 'device_opened', None)
    return getattr(dev, 'is_open', True) if v is None else v


# libusb: io, timeout, pipe - a transfer that failed once can work on the next try. A setting the dongle
# refuses (a sample rate it can not do) is none of these and is not tried again.
USB_TRANSFER_ERRORS = (-1, -7, -9)


def usb_transfer_failed(exc):
    """``exc`` is a failed transfer, or a call on a handle that pyrtlsdr closed because of one."""
    return isinstance(exc, gate.DongleClosed) or getattr(exc, 'errno', None) in USB_TRANSFER_ERRORS


class _SetUpHangs(IOError):
    """The time limit of the set-up: such a dongle is not opened again."""


def _close_handle(dev_p):
    """rtlsdr_close for a handle no pyrtlsdr object owns."""
    from rtlsdr.librtlsdr import librtlsdr
    librtlsdr.rtlsdr_close(dev_p)


def _construct(cls, kwargs):
    """``cls(**kwargs)`` which does not leave the dongle taken when it raises: pyrtlsdr can fail after
    rtlsdr_open succeeded (test mode, reset of the buffers) and then nobody closes the handle - the
    dongle stayed "busy" until the program was closed."""
    if not isinstance(cls, type):
        return cls(**kwargs)
    sdr = cls.__new__(cls)
    try:
        sdr.__init__(**kwargs)
    except Exception:
        dev_p = sdr.__dict__.get('dev_p')
        # once 'device_opened' was set, pyrtlsdr closes by itself; never close a handle twice
        if dev_p and 'device_opened' not in sdr.__dict__:
            try:
                _close_handle(dev_p)
            except Exception:
                logger.warning('closing the half open dongle failed', exc_info=True)
        raise
    return sdr


class SdrWrapper(object):
    def __init__(self, **kwargs):
        self.sdr = None
        self.scanner = kwargs.get('scanner')
        self.enable_scanner_updates = kwargs.get('enable_scanner_updates', True)
        self.device_open = threading.Event()
        self.device_lock = threading.RLock()
        self._rx = (None, None)       # V22.3: (device, its Receiver)
        self.serial = None            # V22.4: serial number of the open dongle (None: unknown)
        self._twins = 0               # how many dongles reported that number when it was opened
        self.model = None             # V22.15: its model (wwb_scanner/models.py), None: unknown
    def set_sdr_values(self):
        if not self.enable_scanner_updates:
            return
        scanner = self.scanner
        if scanner is None:
            return
        sdr = self.sdr
        if sdr is None:
            return
        for key in ('sample_rate', 'gain', 'freq_correction'):
            self._apply_value(sdr, scanner, key)
        # V22.10: the IF filter follows the sample rate, at most 2.4 MHz
        from wwb_scanner.receivers.rtlsdr import set_if_bandwidth
        set_if_bandwidth(sdr)
    @staticmethod
    def _apply_value(sdr, scanner, key):
        """V23.2 (audit 04.12.2026, 4.2): one setting of the scanner goes to the dongle; what the
        dongle reports back (it rounds) goes back to the scanner.

        * ``gain`` is always written (the dongle's own value is not compared);
        * ``freq_correction`` 0 / None means "leave the dongle as it is";
        * ``gain`` 0 is read back as the real tuner gain, not as 0 (0 asks for the automatic
          gain), so 0 counts as accepted and the scanner keeps its 0."""
        scanner_val = getattr(scanner, key, None)
        if key == 'gain':
            sdr_val = None
        elif key == 'freq_correction' and scanner_val in [0, None]:
            return
        else:
            sdr_val = getattr(sdr, key)
        if sdr_val == scanner_val:
            return
        setattr(sdr, key, scanner_val)
        if key == 'gain' and scanner_val == 0:
            sdr_val = 0.
        else:
            sdr_val = getattr(sdr, key)
        if sdr_val != scanner_val:
            setattr(scanner, key, sdr_val)

    def _lock(self, what):
        if self.device_lock.acquire(timeout=LOCK_WAIT_S):
            return True
        logger.error('%s: the dongle is still busy in another part of the program after %.0f s '
                     '(a USB call hangs)', what, LOCK_WAIT_S)
        return False

    def open_sdr(self):
        """The open dongle (None: not found or busy).

        V22.8 (external audit A1): when setting the dongle up fails (sample
        rate, gain), it is closed again and the error raised. Before, its
        handle stayed open without ``device_open`` and the next open_sdr
        waited for ever under the lock - also the reopen after a USB error
        in a scan. A half set-up dongle left by anything else is closed and
        opened anew, and nothing waits without a time limit."""
        if not self._lock('opening'):
            raise IOError('The dongle is still busy (a USB call hangs). Unplug it, plug it back in '
                          'and start again; if this message comes back, restart the program')
        try:
            if self.sdr is not None:
                if _is_open(self.sdr) and self.device_open.is_set():
                    return self.sdr
                # closed after a USB error, or never set up: not used again
                self._drop_sdr()
            # one USB error while the dongle is set up is not the end of the scan: it is opened
            # once more, as after an error in a tile (deep test 27.12.2026, E-6)
            for attempt in (1, 2):
                watchdog.beat()
                sdr = self._open_sdr_local()
                watchdog.beat()
                if sdr is None:
                    return None
                self.sdr = sdr
                try:
                    self._set_up()
                    break
                except _SetUpHangs:
                    logger.warning('setting up the dongle hangs', exc_info=True)
                    self._drop_sdr()
                    raise
                except Exception as exc:
                    logger.warning('setting up the dongle failed, it is closed again', exc_info=True)
                    self._drop_sdr()
                    if attempt == 2 or not usb_transfer_failed(exc):
                        raise
                    time.sleep(REOPEN_AFTER_FAULT_S)
            self.device_open.set()
            return self.sdr
        finally:
            self.device_lock.release()

    def _set_up(self):
        """Gain table and settings of the dongle just opened. V22.14
        (STAB-01): in a helper thread with a time limit, like the opening - a
        dongle that stopped answering here hung the program and Stop did
        nothing. The calls count for the gate: a dongle with a call that
        hangs is not closed."""
        from wwb_scanner.scanner.sample_processing import run_with_timeout, SdrTimeout
        dev = self.sdr

        def set_up():
            with gate.call(dev):
                # V18.1 (audit 1.1): gain table read here, in the scan thread
                learn = getattr(self.scanner, 'learn_gains', None)
                if learn is not None and self.enable_scanner_updates:
                    learn(dev)
                self.set_sdr_values()
                # scanner-v10: the driver raises nothing for a write of a setting that failed
                if scan_dll.write_failures(dev):
                    exc = IOError('A setting of the dongle was not written (a USB error while it was '
                                  'set up). Unplug the dongle, plug it back in and start again')
                    exc.errno = -1                  # a failed transfer: opened once more
                    raise exc
        try:
            run_with_timeout(set_up, OPEN_TIMEOUT_S)
        except SdrTimeout:
            raise _SetUpHangs('The dongle did not answer within %.0f s while it was set up. Unplug it, '
                          'plug it back in and start again; if this message comes back, restart '
                          'the program' % OPEN_TIMEOUT_S)

    def _drop_sdr(self):
        """Forget the dongle and close it - unless a USB call on it still
        hangs (V22.8, audit B3): then it stays open until the program ends."""
        sdr, self.sdr = self.sdr, None
        self.device_open.clear()
        self._rx = (None, None)
        if sdr is None:
            return
        if _usb_stuck(sdr):
            _ABANDONED.append(sdr)
            logger.error('The dongle is not closed: a USB call on it still hangs (closing it now '
                         'could crash the program). Unplug it and plug it back in.')
            _log_abandoned()
            return
        # V22.9 (external audit P3-01): a call that runs now (a read in the
        # scan thread) ends first; no new one starts while it is closed
        watchdog.beat()
        with gate.quiet(sdr) as ok:
            if not ok:
                _ABANDONED.append(sdr)
                logger.error('The dongle is not closed: a USB call on it did not end in %.0f s '
                             '(closing it now could crash the program). Unplug it and plug it '
                             'back in.', gate.CLOSE_WAIT_S)
                _log_abandoned()
                return
            try:
                sdr.close()
            except Exception:
                logger.exception('closing the dongle failed')
        watchdog.beat()
    def _open_sdr_local(self):
        """V22.9 (external audit AUD-04): in a helper thread with a time
        limit - a dongle that does not answer while it is found or opened
        gives an error instead of a program that waits for ever."""
        from wwb_scanner.scanner.sample_processing import run_with_timeout, SdrTimeout
        try:
            return run_with_timeout(self._open_sdr_now, OPEN_TIMEOUT_S)
        except SdrTimeout:
            raise IOError('The dongle did not answer within %.0f s while it was opened. Unplug it, '
                          'plug it back in and start again; if this message comes back, restart '
                          'the program' % OPEN_TIMEOUT_S)
    def _open_sdr_now(self):
        from wwb_scanner import dongles
        dc = self.scanner.device_config
        serial_number = dc.serial_number
        key = dc.get('profile')             # V23: None for the RTL-SDR
        rtl = dongles.driver_of(key) == 'rtlsdr'
        cls = rtlsdr_class() if rtl else airspy_class()
        # V22.4: which dongle this opens (its calibrations are used); two
        # dongles with one serial number are opened by the chosen index
        serial, kwargs = dongles.resolve(cls, serial_number, dc.get('device_index'))
        twins = dongles.listed_count(cls, serial)
        # a reopen after a USB error: with one of two dongles of one number gone, the other one
        # would take its place without a word (audit 22.12.2026, B-3)
        if self._twins > 1 and serial == self.serial and twins is not None and twins < self._twins:
            logger.warning('One of the %d dongles with serial number %s is gone: the other one is not '
                           'used for this scan', self._twins, serial)
            return None
        self.model = None
        sdr = self._open_checked(cls, kwargs) if rtl else _construct(cls, kwargs)
        # (V23: for another receiver the text of libairspy goes to the user)
        if sdr is not None:
            self._twins = twins or 0
            if not rtl:
                self.serial = serial or getattr(sdr, 'serial', None)
                dongles.use(self.serial, profile=key)
                self._saved_correction(sdr)
                return sdr
            self.serial = serial
            dongles.leave_other()
            try:
                scan_dll.configure(sdr)
            except Exception:
                logger.exception('scan_dll.configure failed')
            # V22.15: calibrations belong to a serial number and a model (read in _open_checked)
            if serial is not None:
                dongles.use(serial, model=self.model.key if self.model else None)
            report_model(self.model)
            self._saved_correction(sdr)
        return sdr
    def _open_checked(self, cls, kwargs):
        """An RTL-SDR the driver set up as it should (None: not found or busy), with ``self.model``."""
        for attempt in range(1, OPEN_ATTEMPTS + 1):
            try:
                sdr = _construct(cls, kwargs)
            except IOError:
                return None
            self.model = scan_dll.identify(sdr)
            fault = scan_dll.open_fault(sdr)
            if fault is None:
                return sdr
            if fault == 'crystal' and attempt > 1 and (self.model is None or self.model.key != models.V4):
                return sdr      # not a Blog V4: 16 MHz is its crystal (the warning of models.py says so)
            logger.warning('%s; the dongle is opened anew (%d of %d)', _OPEN_FAULTS[fault], attempt,
                           OPEN_ATTEMPTS)
            try:
                sdr.close()
            except Exception:
                logger.exception('closing the dongle failed')
            if attempt < OPEN_ATTEMPTS:
                time.sleep(REOPEN_AFTER_FAULT_S)
        self.model = None
        raise IOError('%s. Unplug the dongle, plug it back in and start again' % _OPEN_FAULTS[fault])
    def _saved_correction(self, sdr):
        """The frequency correction measured on 4G/5G cells for this receiver (cell_ppm.py), when
        the settings ask for none: the receiver then shifts what it tunes to (receivers.corrected_hz).
        Without such a measurement nothing changes."""
        from wwb_scanner.scanner import cell_ppm
        if not self.enable_scanner_updates or self.scanner.freq_correction not in (0, None):
            return
        saved = cell_ppm.load()
        if saved is None or not saved['correction']:
            return
        sdr.correction_ppm = saved['correction']
        sdr.correction_measured = saved['measured']
        logging.getLogger('wwb_scanner.status').info(
            'Frequency correction %+.2f ppm of the 4G/5G measurement of %s.'
            % (saved['correction'], saved['measured']))
    @property
    def receiver(self):
        """V22.3: the open dongle as a Receiver (wwb_scanner/receivers)."""
        dev = self.sdr
        if dev is None:
            return None
        cached_dev, rx = getattr(self, '_rx', (None, None))
        if cached_dev is not dev:
            from wwb_scanner.receivers import as_receiver
            rx = as_receiver(dev)
            if getattr(rx, 'serial', None) is None and self.serial is not None:
                try:
                    rx.serial = self.serial
                except AttributeError:
                    pass
            self._rx = (dev, rx)
        return rx
    def close_sdr(self):
        if not self._lock('closing'):
            return          # V22.8: never wait for ever (the opening thread hangs)
        try:
            if self.sdr is not None:
                if not _usb_stuck(self.sdr):
                    report_i2c_at_close(self.sdr)
                self._drop_sdr()
        finally:
            self.device_lock.release()
    def __enter__(self):
        self.open_sdr()
        return self
    def __exit__(self, *args):
        self.close_sdr()


def report_model(model):
    """V22.15: the model in the console, its warnings also in the window."""
    if model is None:
        return
    events.console('dongle model: %s (USB strings "%s" / "%s")'
                   % (model.name, model.manufacturer, model.product))
    for text in models.open_warnings(model):
        logging.getLogger('wwb_scanner.status').warning(text)


def report_i2c_at_close(sdr):
    """V21.4.1: tuner I2C counters (since open) once more just before close.
    The scan prints them after its last tile, but the PC showed
    "r82xx: tuner registers restored" while every scan said "0 retried":
    the retries happened in calibrations, the peak check or other work
    after the report. Printed only when there were any."""
    try:
        i2c = scan_dll.i2c_stats(sdr)
    except Exception:
        return None
    if i2c is not None and (i2c[0] or i2c[1]):
        events.console('tuner I2C before close: %d transfer(s) retried, %d failed after retries '
              '(since the dongle was opened)' % i2c)
    return i2c
