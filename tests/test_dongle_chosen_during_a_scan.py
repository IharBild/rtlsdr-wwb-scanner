"""D-3 (deep test of 27.12.2026): a dongle chosen while a scan runs is the one whose calibrations are used
after the scan."""
from wwb_scanner import dongles
from wwb_scanner.ui.pyside import scanner as ui
from wwb_scanner.ui.pyside.device_config import DeviceInfo


def _device(index, serial):
    d = DeviceInfo()
    d.device_index, d.device_serial, d.tuner_type = index, serial, 'R828D'
    return d


def test_the_calibrations_follow_the_dongle_chosen_during_a_scan():
    s = ui.ScannerInterface()
    seen = []
    s.calibrationChanged.connect(lambda: seen.append(dongles.active()))
    s.deviceInfo = _device(0, 'AAAA')
    first = dongles.active()
    s.running = True
    s.deviceInfo = _device(1, 'BBBB')
    assert dongles.active() == first            # the running scan keeps its own
    s.running = False
    assert dongles.active() != first and 'BBBB' in str(dongles.active()) and seen[-1] == dongles.active()
