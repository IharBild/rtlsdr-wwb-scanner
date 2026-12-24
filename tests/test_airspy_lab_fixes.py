"""Airspy Mini: gain mode, overload level and own lines, from the measurements
of one receiver on 08.12.2026 (terminator and antenna, 6 MS/s)."""
import numpy as np

from fake_airspy import FakeAirspyLib
from wwb_scanner.receivers import airspy
from wwb_scanner.receivers.profile import AIRSPY_MINI, RTL_SDR
from wwb_scanner.scanner import cleanup as C
from wwb_scanner.scanner import sample_processing as sp

F = np.arange(470.0, 700.0001, 0.025)


def noise(lines=(), db=15.):
    y = -125. + np.random.RandomState(3).randn(F.size) * 0.3
    for mhz in lines:
        i = int(round((mhz - F[0]) / 0.025))
        y[i - 1:i + 2] += (db - 6., db, db - 6.)
    return y


def test_the_airspy_is_set_by_its_sensitivity_gain():
    lib = FakeAirspyLib()
    rx = airspy.AirspyReceiver(lib=lib)
    rx.gain = 12
    rx.close()
    assert ('airspy_set_sensitivity_gain', 15) in lib.calls         # the default
    assert ('airspy_set_sensitivity_gain', 12) in lib.calls
    assert 'airspy_set_linearity_gain' not in lib.names()


def test_a_calibration_of_the_old_gain_mode_is_not_used(tmp_path, monkeypatch):
    monkeypatch.setattr(C, 'calibration_dir', lambda: str(tmp_path))
    old = {'meta': {'gain': 15., 'sample_rate': 6000000, 'device_key': 'airspy_mini'}}
    why = C.profile_matches(old, 15., 6000000)
    assert 'calibrate again' in why
    new = {'meta': dict(old['meta'], gain_mode='sensitivity')}
    assert C.profile_matches(new, 15., 6000000) == ''
    assert C.profile_matches({'meta': {'gain': 33.8, 'sample_rate': 2400000}}, 33.8, 2400000) == ''


def test_a_new_calibration_says_its_gain_mode(tmp_path, monkeypatch):
    monkeypatch.setattr(C, 'calibration_dir', lambda: str(tmp_path))
    f = np.arange(24.0, 1700.0001, 0.025)
    y = -125. + np.random.RandomState(1).randn(f.size) * 0.3
    saved, text = C.calibrate(f, y, f[0], 78, {'gain': 15., 'sample_rate': 6000000},
                              receiver=AIRSPY_MINI)
    assert saved, text
    prof, why = C.find_profile(15., 6000000)
    assert why == '' and prof['meta']['gain_mode'] == 'sensitivity'


def share(amplitude):
    """Share of 'clipped' samples of a carrier of ``amplitude`` as the program
    gets it, ``amplitude`` of full scale at the converter. The float I/Q keeps that scale:
    peaks up to 0.69 in the gain survey of 24.12.2026 (before: half of it was assumed)."""
    k = np.arange(100000)
    iq = amplitude * np.exp(2j * np.pi * 0.1234 * k)
    return sp.clip_ratio(iq, AIRSPY_MINI.clip_level)


def test_overload_is_seen_before_the_ceiling_of_the_receiver():
    # measured: the samples of the converter stop at 1400-1550 of 2047
    assert share(1400 / 2048.) >= sp.OVERLOAD_RATIO
    # 24.12.2026: from a peak of 0.6 strong signals were about 3 dB short
    assert share(0.6) >= sp.OVERLOAD_RATIO
    # broadcast FM at index 15 with an antenna (529): far from the ceiling
    assert share(529 / 2048.) == 0.


def test_own_lines_on_the_12_mhz_grid_are_named():
    y = noise([480.0, 540.0, 481.3])
    found = C.own_grid_lines(F, y, AIRSPY_MINI.own_line_grid_mhz)
    assert [round(f, 3) for f, _ in found] == [480.0, 540.0]
    assert all(db > 10. for _, db in found)


def test_a_wide_signal_on_the_grid_is_not_an_own_line():
    y = noise()
    y[np.abs(F - 504.0) <= 0.1] += 30.
    assert C.own_grid_lines(F, y, 12.0) == []


def test_the_rtl_sdr_has_no_such_grid():
    assert RTL_SDR.own_line_grid_mhz == 0 and RTL_SDR.gain_mode == ''
    assert C.own_grid_lines(F, noise([480.0]), 0) == []


def test_the_graph_does_not_draw_rtl_spurs_on_an_airspy_scan():
    from wwb_scanner.ui.pyside import graph
    from wwb_scanner.scan_objects.spectrum import Spectrum
    sp_ = Spectrum()
    sp_.receiver_info = {'device_key': 'airspy_mini'}
    sp_.cleanup_info = {'own_lines': [[480.0, 20.0]]}
    cls = [v for v in vars(graph).values() if isinstance(v, type) and 'spur_marks_of' in vars(v)][0]
    assert cls.spur_marks_of(sp_) == [{'f': 480.0, 'db': 20.0, 'kept': True}]
    g = cls()
    g._spectrum = sp_
    g._update_marks()
    assert g.spursCleaned and len(g.spurMarks) == 1


def test_a_mark_of_a_louder_line_carries_the_excess():
    import types
    from wwb_scanner.ui.pyside import graph
    sp_ = types.SimpleNamespace(cleanup_info={'own_lines': [[480.0, 20.0, 21.2], [600.0, 18.0]]})
    cls = [v for v in vars(graph).values() if isinstance(v, type) and 'spur_marks_of' in vars(v)][0]
    assert cls.spur_marks_of(sp_) == [{'f': 480.0, 'db': 20.0, 'kept': True, 'louder': 21.2},
                                      {'f': 600.0, 'db': 18.0, 'kept': True}]
