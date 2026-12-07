"""V23.2 (owner's decision 07.12.2026, variant 2): the floor calibration is taken the way
the user scans - with the same "Overload: measure again with less gain" setting.

Before, the calibration was always taken without that re-measurement, and every scan with it
on read the clipped tiles (own lines of the dongle) again with less gain: the floor of those
tiles did not fit the calibration and the floor levelling made humps (27.5-29.3 MHz, 0.5-2.2 MHz).
Calibrations taken before this version have to be taken again."""
import pytest

from wwb_scanner import service
from wwb_scanner.scanner import config as cfgmod


@pytest.mark.parametrize('on', [True, False])
def test_floor_calibration_follows_the_overload_setting(on):
    base = cfgmod.ScanConfig({'sampling': {'auto_gain': on}})
    conf, _ = service.prepare(service.FLOOR_CALIBRATION, base)
    assert bool(conf.sampling.auto_gain) is on
    assert bool(base.sampling.auto_gain) is on                 # the user's settings are not changed


def test_gain_step_calibration_still_reads_without_remeasuring():
    conf, _ = service.prepare(service.GAIN_CALIBRATION, cfgmod.ScanConfig())
    assert not conf.sampling.auto_gain
