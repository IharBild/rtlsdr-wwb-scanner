"""The way of a setting from the window to the scan and of its record to the history: no test noticed when a
setter of the window did nothing (mutation testing, 22.12.2026)."""
import types

import numpy as np
import pytest

pytest.importorskip('PySide6.QtCore')

from wwb_scanner.scan_objects.spectrum import Spectrum      # noqa: E402
from wwb_scanner.scanner import main      # noqa: E402
from wwb_scanner.scanner.config import ScanConfig      # noqa: E402
from wwb_scanner.ui.pyside.scanner import ScanConfigData, ScannerInterface      # noqa: E402
from wwb_scanner.utils import dbstore      # noqa: E402


@pytest.mark.parametrize('field, value, part, key', [
    ('startFreq', 606.5, None, 0),
    ('endFreq', 614.25, None, 1),
    ('samplesPerSweep', 4096, 'sampling', 'samples_per_sweep'),
    ('sweepsPerScan', 33, 'sampling', 'sweeps_per_scan'),
    ('sweepOverlapRatio', 0.5, 'sampling', 'sweep_overlap_ratio'),
    ('windowType', 'flattop', 'sampling', 'window_type'),
    ('windowSize', 192, 'sampling', 'window_size'),
])
def test_a_setting_typed_in_the_window_is_the_one_of_the_scan(field, value, part, key):
    window, changed = ScannerInterface(), []
    window.scanConfig = ScanConfigData()
    window.gain, window.sampleRate = 20.7, 2400.
    window.scanConfig.configUpdate.connect(lambda: changed.append(1))
    setattr(window.scanConfig, field, value)
    conf = window.user_scan_config()
    if part is None:
        assert conf.scan_range[key] == value and conf.scan_range[1 - key] in (470., 536.)
    else:
        assert conf[part][key] == value
    assert changed == [1]                   # the window saves the settings on this signal
    assert conf.device.gain == 20.7 and conf.sampling.sample_rate == 2.4e6      # kHz in the window, Hz in the core


def test_the_scan_is_made_with_the_rate_the_dongle_really_runs_at():
    """The dongle divides its clock and can not give every rate: tiles, windows and the frequency axis
    follow what it reports, not what was asked for."""
    sc = main.Scanner(config=ScanConfig(), history=None)

    class Receiver(object):
        _rate = None
        sample_rate = property(lambda self: self._rate, lambda self, v: setattr(self, '_rate', v + 50000.))
    dev = types.SimpleNamespace()
    sc.sdr_wrapper.sdr, sc.sdr_wrapper._rx = dev, (dev, Receiver())
    step = sc.step_size
    assert sc.sample_rate == 2450000 and sc.window_size == 98        # 98 bins of 25 kHz
    assert step == pytest.approx(0.775)     # 1.225 MHz x 0.65 = 796 kHz, down to a whole bin


def saved(cfg, name):
    sp = Spectrum(name=name)
    sp.scan_config = cfg
    sp.add_sample_set(frequency=np.arange(470., 471., 0.025), dbFS=np.full(40, -90.))
    dbstore.db_store.add_scan(sp)
    return sp


def test_a_scan_of_the_history_knows_its_own_settings(tmp_db_store):
    first = saved(ScanConfig(scan_range=[470., 480.], device={'gain': 7.7}), 'first')
    second = saved(ScanConfig(scan_range=[600., 610.], device={'gain': 40.2}), 'second')
    assert first.scan_config_eid != second.scan_config_eid
    for eid, lo, gain in ((first.eid, 470., 7.7), (second.eid, 600., 40.2)):
        cfg = Spectrum.from_dbstore(eid=eid).scan_config
        assert cfg.scan_range[0] == lo and cfg.device.gain == gain
    # no number and no name: the settings of the last scan
    assert dbstore.db_store.get_scan_config()['scan_range'] == [600., 610.]


def test_settings_used_for_two_scans_are_stored_once(tmp_db_store):
    cfg = ScanConfig(scan_range=[470., 480.])
    one, two = saved(cfg, 'one'), saved(cfg, 'two')
    assert one.eid != two.eid and one.scan_config_eid == two.scan_config_eid
