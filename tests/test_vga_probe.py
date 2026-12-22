"""Owner 22.12.2026: LNA / mixer / VGA set separately with the trial DLL
scanner-v9 - the binding in scan_dll and the measurement tools/vga_probe.py."""
import ctypes
import importlib.util
import os

import numpy as np
import pytest

import sim
from wwb_scanner import scan_dll

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _tool():
    spec = importlib.util.spec_from_file_location('vga_probe', os.path.join(ROOT, 'tools', 'vga_probe.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class _Sdr(object):
    dev_p = ctypes.c_void_p(1234)
    device_opened = True


class _V9Lib(object):
    def __init__(self):
        self.codes = [13, 12, 8]

        def set_ext(dev, lna, mix, vga):
            if not 0 <= lna <= 15:
                return -22
            self.codes = [lna, mix, self.codes[2] if vga < 0 else vga]
            return 0

        def get_ext(dev, lna, mix, vga):
            for ref, value in zip((lna, mix, vga), self.codes):
                ref._obj.value = value
            return 0
        self.rtlsdr_set_tuner_gain_ext = set_ext
        self.rtlsdr_get_tuner_gain_ext = get_ext


def test_binding_with_the_v9_library(monkeypatch):
    lib = _V9Lib()
    monkeypatch.setitem(scan_dll._cache, 'lib', lib)
    assert scan_dll.get_gain_ext(_Sdr()) == (13, 12, 8)
    assert scan_dll.set_gain_ext(_Sdr(), 9, 8, 11) is True
    assert scan_dll.get_gain_ext(_Sdr()) == (9, 8, 11)
    assert scan_dll.set_gain_ext(_Sdr(), 16, 8, 11) is False


@pytest.mark.parametrize('lib', [None, object()])
def test_without_the_v9_library_there_is_no_such_control(monkeypatch, lib):
    monkeypatch.setitem(scan_dll._cache, 'lib', lib)
    assert scan_dll.get_gain_ext(_Sdr()) is None
    assert scan_dll.set_gain_ext(_Sdr(), 9, 8, 11) is None


class FakeTuner(object):
    """The v9 control on the simulated dongle: the VGA adds to its gain."""
    def __init__(self, tool):
        self.tool = tool
        self.log = []
        self.step = None

    def get(self, sdr):
        self.step = sdr.gain
        return (10, 9, 8)

    def set(self, sdr, lna, mix, vga):
        self.log.append((lna, mix, vga, self.step))
        sdr._gain = self.step + self.tool.VGA_DB[vga] - self.tool.VGA_DB[8]
        return True


def test_combinations_keep_the_total_gain_and_move_it_to_the_vga():
    tool = _tool()
    sdr = sim.FakeRtlSdr(air=sim.Air(), gain_affects=True)
    combos = tool.combinations([g / 10. for g in sdr.get_gains()], 33.8, [9, 11])
    assert combos[0] == (33.8, 8)
    for step, vga in combos[1:]:
        assert step < 33.8
        assert abs(step + tool.VGA_DB[vga] - tool.VGA_DB[8] - 33.8) <= 2.0


def test_measurement_leaves_the_gain_as_the_scanner_sets_it():
    tool = _tool()
    air = sim.Air(noise=0.003).tone(601.6e6, 0.1)
    sdr = sim.FakeRtlSdr(air=air, gain_affects=True)
    sdr.sample_rate = tool.FS
    tuner = FakeTuner(tool)
    rows = tool.measure(sdr, [602.0], 33.8, [11], 2, tuner)
    assert sdr.gain == 33.8                                  # set_tuner_gain: VGA code 8 again
    assert {v for _, _, v, _ in tuner.log} == {8, 11}
    assert [(r['fc_mhz'], r['vga']) for r in rows] == [(602.0, 8), (602.0, 11)]
    base, moved = rows
    assert base['peaks'] >= 1 and moved['d_snr_db'] is not None
    assert abs(moved['d_snr_db']) < 3.0                      # the simulator adds no noise of its own


def test_compare_counts_peaks_that_appear_and_disappear():
    tool = _tool()
    f = np.arange(-400, 400) * 2343.75
    base = np.full(f.size, -100.0)
    other = np.full(f.size, -100.0)
    base[[100, 300]] = -60.0            # 100: a signal, 300: a product of the strong one
    other[[100, 500]] = [-59.0, -70.0]
    res = tool.compare(base, other)
    assert res['gone'] == 1 and res['new'] == 1
    assert res['d_snr_db'] == pytest.approx(1.0)
    assert res['d_level_db'] == pytest.approx(1.0)


def test_the_skirt_of_a_strong_signal_is_not_counted_as_peaks():
    tool = _tool()
    db = np.full(200, -100.0)
    d = np.abs(np.arange(200) - 100)
    db[d <= 20] = -40.0 - 2.5 * d[d <= 20]      # one strong signal with sloping sides
    assert tool.peaks(db, -100.0) == [100]
    res = tool.compare(db, db)
    assert res['d_snr_db'] == 0 and res['d_level_db'] == 0 and res['gone'] == res['new'] == 0


def test_old_dll_is_said_in_words(capsys, monkeypatch):
    tool = _tool()

    class NoTuner(object):
        def get(self, sdr):
            return None
    sdr = sim.FakeRtlSdr(air=sim.Air())
    with pytest.raises(tool.NoControl) as e:
        tool.measure(sdr, [602.0], 33.8, [11], 1, NoTuner())
    assert 'scanner-v9' in str(e.value) and 'install_dll.py' in str(e.value)
