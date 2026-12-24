"""The window side of wwb_scanner/usb_driver.py: is the driver of the dongle missing, start the
helper, say how it ended. main.qml creates one; the question to the user is asked there."""
import logging
import os

from wwb_scanner.ui.pyside.qt import QtCore, QtQml, Signal, Property, Slot

logger = logging.getLogger('wwb_scanner.usb_driver')
status = logging.getLogger('wwb_scanner.status')


class UsbDriver(QtCore.QObject):
    finished = Signal(bool)              # the dongle has a usable driver now
    _n_needed = Signal()
    _n_busy = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._needed = False
        self._run = None
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self._poll)

    def _g_needed(self): return self._needed
    needed = Property(bool, _g_needed, notify=_n_needed)

    def _g_busy(self): return self._run is not None
    busy = Property(bool, _g_busy, notify=_n_busy)

    @Slot()
    def check(self):
        """A dongle is plugged in without a driver the program can use, and the helper is here."""
        from wwb_scanner import usb_driver
        needed = False
        try:
            if usb_driver.helper_path():
                needed = usb_driver.needs_driver(usb_driver.present_usb_devices())
        except Exception:
            logger.debug('USB devices not listed', exc_info=True)
        if needed != self._needed:
            self._needed = needed
            self._n_needed.emit()

    @Slot()
    def install(self):
        from wwb_scanner import paths, usb_driver
        helper = usb_driver.helper_path()
        if self._run is not None or not helper:
            return
        log = os.path.join(paths.logs_dir(create=True), 'usb_driver.log')
        status.info('Installing the dongle driver: confirm the Windows question about '
                    'administrator rights')
        try:
            self._run = usb_driver.Run(helper, log)
        except Exception:
            logger.debug('the driver helper did not start', exc_info=True)
            self._say(usb_driver.FAILED, log)
            return
        self._n_busy.emit()
        self._timer.start()

    @Slot()
    def _poll(self):
        if self._run is None:
            return
        code = self._run.poll()
        if code is None:
            return
        log, self._run = self._run.log, None
        self._timer.stop()
        self._n_busy.emit()
        self._say(code, log)
        self.check()

    def _say(self, code, log):
        from wwb_scanner import usb_driver as ud
        if code == ud.OK:
            status.info('The WinUSB driver of the dongle is installed. If the program does not '
                        'find the dongle, unplug it and plug it in again.')
        elif code == ud.ALREADY:
            status.info('The dongle already has a driver the program can use')
        elif code == ud.NO_DONGLE:
            logger.warning('The driver was not installed: no RTL-SDR dongle found')
        elif code == ud.CANCELLED:
            logger.warning('The driver was not installed: administrator rights were not given')
        else:
            logger.error('The driver of the dongle was not installed (code %d). Details: %s. The '
                         'WinUSB driver can also be set with Zadig.', code, log)
        self.finished.emit(code in (ud.OK, ud.ALREADY))


def register_qml_types():
    QtQml.qmlRegisterType(UsbDriver, 'GraphUtils', 1, 0, 'UsbDriver')
