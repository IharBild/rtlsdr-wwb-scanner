"""V23: the Overlap Ratio of the window follows the profile of the selected
receiver, as long as it is the default of the previous one (a value chosen by
the user is not touched). Today both profiles have 0.65; the test gives the
Airspy another value, as a measurement would."""
import dataclasses

import pytest

pytest.importorskip('wwb_scanner.ui.pyside.qt')

from wwb_scanner.receivers import profile
from wwb_scanner.ui.pyside import scanner as ui_scanner
from wwb_scanner.ui.pyside.qt import QtCore


class Device(QtCore.QObject):
    def __init__(self, driver):
        super().__init__()
        self.driver = driver
        self.device_serial = None


@pytest.fixture
def other_airspy(monkeypatch):
    p = dataclasses.replace(profile.AIRSPY_MINI, tile_step_ratio=0.4)
    monkeypatch.setitem(profile.PROFILES, 'airspy_mini', p)


def window(overlap=0.65):
    si, conf = ui_scanner.ScannerInterface(), ui_scanner.ScanConfigData()
    conf.sweepOverlapRatio = overlap
    rtl, air = Device('rtlsdr'), Device('airspy')
    return si, conf, rtl, air


def test_the_default_follows_the_receiver_and_back(other_airspy):
    si, conf, rtl, air = window()
    si.scanConfig = conf
    si.deviceInfo = rtl
    assert conf.sweepOverlapRatio == 0.65
    si.deviceInfo = air
    assert conf.sweepOverlapRatio == pytest.approx(0.8)
    si.deviceInfo = rtl
    assert conf.sweepOverlapRatio == pytest.approx(0.65)


def test_a_value_of_the_user_is_not_touched(other_airspy):
    si, conf, rtl, air = window(0.5)
    si.scanConfig = conf
    si.deviceInfo = air
    assert conf.sweepOverlapRatio == 0.5
    si.deviceInfo = rtl
    assert conf.sweepOverlapRatio == 0.5


def test_the_receiver_may_be_set_before_the_settings(other_airspy):
    si, conf, rtl, air = window()
    si.deviceInfo = air
    si.scanConfig = conf
    assert conf.sweepOverlapRatio == pytest.approx(0.8)


def test_with_equal_profiles_nothing_changes():
    si, conf, rtl, air = window()
    si.scanConfig = conf
    for device in (air, rtl, air):
        si.deviceInfo = device
        assert conf.sweepOverlapRatio == 0.65
