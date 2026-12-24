"""Airspy Mini: a clipped tile is read again with less gain, and the peak check runs.

On a stand-in for libairspy whose signal follows the gain index by the built-in level table
and clips like a converter. Nothing here was run on an Airspy: the steps of the table come
from one receiver, and whether its overload is found this way with a transmitter nearby is not known.
"""
import numpy as np
import pytest

import sim
from fake_airspy import FakeAirspyLib
from profile_scan import home_fixture
from test_sdrwrapper_airspy_scan import Backend, no_rtl
from profile_scan import make
from wwb_scanner.scanner import gain_profile, main, sdrwrapper

__all__ = ['home_fixture']
pytestmark = pytest.mark.usefixtures('home')

LEVELS = gain_profile.airspy_levels()
CARRIER = 475.0e6


class GainAirspyLib(FakeAirspyLib):
    """Signal and noise follow the sensitivity index; I and Q stop at ``rail``. A tone of
    ``products`` rises 3 dB per dB of gain (made in the receiver), one of ``tones`` 1 dB."""
    def __init__(self, tones, products=(), noise=0.002, rail=0.65):
        super(GainAirspyLib, self).__init__()
        self.tones, self.products = tones, products
        self.noise, self.rail = noise, rail
        self.index = 15
        self.indices = []

    def airspy_set_sensitivity_gain(self, device, value):
        self.index = int(value)
        self.indices.append(self.index)
        return super(GainAirspyLib, self).airspy_set_sensitivity_gain(device, value)

    def make_buffer(self):
        fc = self._old.pop() if self._old else self.fc
        self.buffers += 1
        g = 10. ** ((LEVELS.get(self.index, 0.) - LEVELS[15]) / 20.)
        air = sim.Air(noise=self.noise * g)
        for f, a in self.tones:
            air.tone(f, a * g)
        for f, a in self.products:
            air.tone(f, a * g ** 3)
        x = air.iq(fc, float(self.fs), 65536, int(fc // 1000) + self.buffers)
        if self.rail is None:
            return x
        return np.clip(x.real, -self.rail, self.rail) + 1j * np.clip(x.imag, -self.rail, self.rail)


def run(monkeypatch, lib, gain=15, **sampling):
    monkeypatch.setattr(sdrwrapper, 'Airspy', Backend(lib))
    monkeypatch.setattr(sdrwrapper, 'RtlSdr', no_rtl)
    conf = make('airspy_mini', 470., 480.,
                sampling=dict(dict(sample_rate=6.0e6, auto_gain=True), **sampling))
    conf['device']['gain'] = gain
    sc = main.Scanner(config=conf, history=None)
    sc.run_scan()
    assert sc.error is None, sc.error
    return sc


def level_at(sc, mhz):
    f, y = sim.spectrum_arrays(sc)
    return float(y[np.abs(f - mhz) <= 0.05].max())


def test_the_level_table():
    assert min(LEVELS) == 8 and max(LEVELS) == 21 and LEVELS[8] == 0.
    assert LEVELS[15] - LEVELS[13] == pytest.approx(8.10)
    assert gain_profile.airspy_levels({'steps_db': {'9': 1.0, '11': 1.0}}) == {}
    assert gain_profile.airspy_levels({'steps_db': {}}) == {}


def test_a_clipped_tile_is_read_again_and_keeps_its_level(monkeypatch):
    air = [(CARRIER, 0.7)]
    wanted = level_at(run(monkeypatch, GainAirspyLib(air, rail=None), auto_gain=False), 475.)
    lib = GainAirspyLib(air)
    sc = run(monkeypatch, lib)
    coll = sc.sample_collection
    tiles = [s for s in coll.sample_sets.values() if s.gain_drop > 0]
    assert tiles and all(s.gain_drop == pytest.approx(8.10) and s.low_gain == 13 for s in tiles)
    assert all(s.clip_ratio < 1e-3 <= s.clip_ratio_first for s in tiles)
    assert len(coll.remeasured) == len(tiles) and not any(s.overload for s in tiles)
    assert coll.overload == [] and 'overloaded' not in coll.overload_note
    assert abs(level_at(sc, 475.) - wanted) < 0.5
    # only the clipped tiles, no neighbours; the gain of the scan is back after each
    assert set(lib.indices) == {15, 13} and lib.indices[-1] == 15
    assert not any(s.neighbour for s in coll.sample_sets.values()) and not coll.images


def test_clipped_down_to_the_lowest_measured_step_is_said(monkeypatch):
    lib = GainAirspyLib([(CARRIER, 10.0)])
    sc = run(monkeypatch, lib)
    coll = sc.sample_collection
    assert min(lib.indices) == 8 and lib.indices[-1] == 15     # no step below the table
    assert any(s.overload for s in coll.sample_sets.values())
    assert coll.overload_warn and 'clipped even at the lowest gain' in coll.overload_note
    assert 'kept as measured' not in coll.overload_note


@pytest.mark.parametrize('gain,sampling', [(15, dict(auto_gain=False)), (7, {})])
def test_no_second_reading_without_the_switch_or_a_measured_step(monkeypatch, gain, sampling):
    lib = GainAirspyLib([(CARRIER, 10.0 if gain == 7 else 0.7)])    # 7 is below the table, level as 8
    sc = run(monkeypatch, lib, gain=gain, **sampling)
    coll = sc.sample_collection
    assert set(lib.indices) <= {15, gain} and lib.indices[-1] == gain    # 15: set on opening
    assert all(s.gain_drop == 0. and s.powers_low is None for s in coll.sample_sets.values())
    assert 'kept as measured' in coll.overload_note


def test_the_peak_check_tells_a_product_from_a_signal(monkeypatch):
    lib = GainAirspyLib([(474.5e6, 0.1), (475.3e6, 0.1), (476.7e6, 0.004)],
                        products=[(476.1e6, 0.004)])
    sc = run(monkeypatch, lib, verify_peaks=True)
    checks = sc.sample_collection.peak_checks
    kinds = {round(c['f'], 1): c['kind'] for c in checks}
    assert kinds.get(476.1) == 'product' and kinds.get(476.7) == 'real', checks
    assert all(c['drop'] == pytest.approx(11.28, abs=0.05) for c in checks)   # index 15 -> 12
    assert 12 in lib.indices and lib.indices[-1] == 15
