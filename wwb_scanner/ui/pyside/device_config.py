import enum
from wwb_scanner import models, scan_dll
# V22.0: pyrtlsdr is loaded when the device list is first read, not on import
RtlSdr = None


def _rtlsdr():
    global RtlSdr
    if RtlSdr is None:
        from rtlsdr import RtlSdr as _RtlSdr
        RtlSdr = _RtlSdr
    return RtlSdr


def airspy_serials():
    """V23: serial numbers of the connected Airspy receivers; [] without libairspy."""
    from wwb_scanner.receivers import airspy
    return airspy.available_serial_numbers()


# 21.12.2026 (ARCH-7): the list of receivers is read in the window thread (when the Receiver window opens, on
# "refresh", at Start). A driver call that never returns froze the window for good; every call of the listing
# has this time limit now. TODO-HW: the time of a real listing is not measured (a working one takes well under
# a second); the scan uses 20 s for opening a dongle (sdrwrapper.OPEN_TIMEOUT_S), a window must not wait that long.
LIST_TIMEOUT_S = 10.


def _limited(func, *args):
    """``func(*args)`` in a helper thread with the limit LIST_TIMEOUT_S; SdrTimeout when it does not return."""
    from wwb_scanner.scanner.sample_processing import run_with_timeout
    return run_with_timeout(func, LIST_TIMEOUT_S, *args)


# V23: keys of the Airspy receivers in the device list, after the RTL-SDR dongles
AIRSPY_KEY = 1000

from wwb_scanner.ui.pyside.qt import QtQml, Signal, Property, Slot
import logging
logger = logging.getLogger(__name__)

from wwb_scanner.ui.pyside.utils import GenericQObject

# def get_devices():
#     serials = RtlSdr.get_device_serial_addresses()


class TUNER_TYPE(enum.Enum):
    UNKNOWN     = 0
    E4000       = 1
    FC0012      = 2
    FC0013      = 3
    FC2580      = 4
    R820T       = 5
    R828D       = 6


class DeviceInfo(GenericQObject):
    _n_text = Signal()
    _n_device_index = Signal()
    _n_device_serial = Signal()
    _n_tuner_type = Signal()
    _n_gains = Signal()
    _n_driver = Signal()
    _n_sample_rates = Signal()
    _n_model = Signal()
    def __init__(self, *args):
        self._device_index = None
        self._device_serial = None
        self._tuner_type = None
        self._gains = []
        self._driver = 'rtlsdr'      # V23: or 'airspy'
        self._sample_rates = []      # kHz; empty: typed by the user (RTL-SDR)
        self._model = None
        super().__init__(*args)

    def _g_text(self): return str(self)
    text = Property(str, _g_text, notify=_n_text)

    def _g_device_index(self): return self._device_index
    def _s_device_index(self, value): self._generic_setter('_device_index', value)
    device_index = Property(int, _g_device_index, _s_device_index, notify=_n_device_index)

    def _g_device_serial(self): return self._device_serial
    def _s_device_serial(self, value): self._generic_setter('_device_serial', value)
    device_serial = Property(str, _g_device_serial, _s_device_serial, notify=_n_device_serial)

    def _g_tuner_type(self): return self._tuner_type
    def _s_tuner_type(self, value): self._generic_setter('_tuner_type', value)
    tuner_type = Property(str, _g_tuner_type, _s_tuner_type, notify=_n_tuner_type)

    def _g_gains(self): return self._gains
    def _s_gains(self, value): self._generic_setter('_gains', value)
    gains = Property('QVariantList', _g_gains, _s_gains, notify=_n_gains)

    def _g_driver(self): return self._driver
    def _s_driver(self, value): self._generic_setter('_driver', value)
    driver = Property(str, _g_driver, _s_driver, notify=_n_driver)

    def _g_sample_rates(self): return self._sample_rates
    def _s_sample_rates(self, value): self._generic_setter('_sample_rates', value)
    sample_rates = Property('QVariantList', _g_sample_rates, _s_sample_rates,
                            notify=_n_sample_rates)

    # V22.15: model key (wwb_scanner/models.py), '' when not known
    def _g_model(self): return self._model or ''
    def _s_model(self, value): self._generic_setter('_model', value)
    model = Property(str, _g_model, _s_model, notify=_n_model)

    @staticmethod
    def _read_device(sdr):
        """Only the driver calls: no Qt property is touched, so this may run in a helper thread."""
        tuner_type = sdr.get_tuner_type()
        gains = [g / 10 for g in sdr.gain_values]
        return TUNER_TYPE(tuner_type).name, gains, scan_dll.identify(sdr)

    def _get_info_from_device(self, sdr):
        self._apply_device(self._read_device(sdr))

    def _apply_device(self, info):
        """The entry of the list is set in the window thread (the signals of its properties go to QML)."""
        tuner_name, gains, found = info
        self.tuner_type = tuner_name
        self.gains = gains
        if found is not None:
            self.model = found.key
            logger.info('dongle %s: %s (USB strings "%s" / "%s")', self.device_index,
                        found.name, found.manufacturer, found.product)
            for text in models.open_warnings(found):
                logging.getLogger('wwb_scanner.status').warning(text)
        self._n_text.emit()
    def get_info_from_device_index(self, device_index):
        self.device_index = device_index
        if self.device_serial is None:
            self.device_serial = _limited(_rtlsdr().get_device_serial_addresses)[device_index]

        def read():
            sdr = _rtlsdr()(device_index)
            try:                   # V18.1 (audit 1.6): always closed
                return self._read_device(sdr)
            finally:
                sdr.close()
        self._apply_device(_limited(read))      # 21.12.2026: read with a time limit, applied here
    def get_info_from_device_serial(self, device_serial):
        self.device_serial = device_serial
        if self.device_index is None:
            self.device_index = _rtlsdr().get_device_index_by_serial(device_serial)
        sdr = _rtlsdr()(device_serial=device_serial)
        try:
            self._get_info_from_device(sdr)
        finally:
            sdr.close()
    def __repr__(self):
        return f'<{self.__class__}: {self}>'
    def __str__(self):
        name = models.SHORT_NAMES.get(self._model, self.tuner_type)
        return f'{name} - {self.device_index} ({self.device_serial})'

class DeviceInfoList(GenericQObject):
    _n_devices = Signal()
    update_devices = Signal()
    def __init__(self, *args):
        self._devices = {}
        self._devices_by_index = {}
        self._devices_by_serial = {}
        super().__init__(*args)
        self.update_devices.connect(self._on_update_devices)

    def _g_devices(self):
        d = self._devices
        return [d[key] for key in sorted(d.keys())]
    def _s_devices(self, value):
        changed = False
        for i, val in enumerate(value):
            if self._devices.get(i) != val:
                changed = True
                self._devices[i] = val
        if changed:
            self._n_devices.emit()
    devices = Property('QVariantList', _g_devices, _s_devices, notify=_n_devices)


    @Slot(str, str)
    def note_switch(self, old, new):
        """The chosen receiver is no longer connected: say which one is used."""
        logging.getLogger('wwb_scanner.status').warning(
            '%s is not connected: %s is chosen now.', old, new)

    def _on_update_devices(self):
        """V23: the RTL-SDR dongles, then the Airspy receivers; a list that
        fails does not hide the other one."""
        self._update_rtl()
        self._update_airspy()

    def _update_airspy(self):
        try:
            serials = list(_limited(airspy_serials))
        except Exception as exc:
            logger.warning('Could not list the Airspy receivers: %s', exc)
            return
        found = {AIRSPY_KEY + i: s for i, s in enumerate(serials)}
        gone = [k for k, d in self._devices.items()
                if k >= AIRSPY_KEY and found.get(k) != d.device_serial]
        for k in gone:
            self._devices.pop(k)
        added = [k for k in sorted(found) if k not in self._devices]
        for k in added:
            self._devices[k] = self.airspy_info(k - AIRSPY_KEY, found[k])
        if gone or added:
            self._n_devices.emit()

    def airspy_info(self, device_index, device_serial):
        """The list entry of an Airspy: from its profile, the device is not opened."""
        from wwb_scanner.receivers.profile import AIRSPY_MINI as p
        device = DeviceInfo()
        device.driver = 'airspy'
        device.device_index = device_index
        device.device_serial = device_serial
        device.tuner_type = p.name
        device.gains = [float(g) for g in range(int(p.gain_min), int(p.gain_max) + 1)]
        device.sample_rates = [r / 1e3 for r in p.sample_rates]
        return device

    def _update_rtl(self):
        """V18.1 (audit 1.6): a dongle pulled out during the update, or busy in
        another program, is skipped with a message; dongles no longer
        plugged in leave the list."""
        logger.debug('update_devices')     # V22.9 (audit AUD-28): was print
        from wwb_scanner.scanner.sample_processing import SdrTimeout
        try:
            device_serials = list(_limited(_rtlsdr().get_device_serial_addresses))
        except Exception as exc:
            logger.warning('Could not list the RTL-SDR dongles: %s', exc)
            return
        logger.debug('dongles: %r', device_serials)
        try:
            # V22.4: two dongles with one serial number share calibrations
            from wwb_scanner import dongles
            dongles.warn_duplicates(device_serials)
        except Exception:
            logger.exception('serial numbers')
        gone = [i for i, d in self._devices.items() if i < AIRSPY_KEY and
                (i >= len(device_serials) or d.device_serial != device_serials[i])]
        for i in gone:
            self._devices.pop(i, None)
            self._devices_by_index.pop(i, None)
        if gone:
            self._n_devices.emit()
        for i, device_serial in enumerate(device_serials):
            if i in self._devices:
                continue
            try:
                device = self.add_device(i, device_serial)
            except SdrTimeout:
                self._devices_by_index.pop(i, None)
                logger.warning('Dongle %d (%s) did not answer within %.0f s: unplug it, plug it back in '
                               'and refresh the list', i, device_serial, LIST_TIMEOUT_S)
                continue
            except Exception as exc:
                self._devices_by_index.pop(i, None)
                logger.warning('Dongle %d (%s) can not be opened - pulled out, or busy in another '
                               'program: %s', i, device_serial, exc)
                continue
            logger.debug('added %s', device)

    def add_device(self, device_index, device_serial):
        if device_index in self._devices:      # V22.9 (audit P3-20): was an assert
            raise ValueError('dongle %r is listed twice' % (device_index,))
        device = DeviceInfo()
        device.device_index = device_index
        device.device_serial = device_serial
        self._devices_by_index[device_index] = device
        device.get_info_from_device_index(device_index)
        self._devices[device_index] = device
        self._n_devices.emit()
        return device

def register_qml_types():
    QtQml.qmlRegisterType(DeviceInfo, 'DeviceConfig', 1, 0, 'DeviceInfo')
    QtQml.qmlRegisterType(DeviceInfoList, 'DeviceConfig', 1, 0, 'DeviceInfoList')
