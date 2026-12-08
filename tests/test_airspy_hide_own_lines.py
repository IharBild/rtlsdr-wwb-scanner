"""Airspy own lines are hidden only up to the level they had without antenna
(08.12.2026: with the antenna and nothing else there they read within -2...0 dB
of the terminator; with a signal there 5...26 dB higher)."""
import numpy as np

from profile_scan import home_fixture

from wwb_scanner.receivers.profile import AIRSPY_MINI
from wwb_scanner.scanner import cleanup as C

__all__ = ["home_fixture"]
F = np.arange(470.0, 700.0001, 0.025)


def scan(lines, floor=-125.):
    y = floor + np.random.RandomState(3).randn(F.size) * 0.3
    for mhz, top in lines:
        i = int(round((mhz - F[0]) / 0.025))
        y[i - 1:i + 2] = (top - 6., top, top - 6.)
    return y


def at(y, mhz):
    return float(y[np.abs(F - mhz) <= 0.03].max())


def hide(y, known):
    found = C.own_grid_lines(F, y, AIRSPY_MINI.own_line_grid_mhz)
    return C.hide_own_lines(F, y, found, known)


def test_a_line_at_its_calibrated_level_is_hidden():
    y = scan([(504., -106.)])
    out, hidden, left = hide(y, [[504., -106.5]])
    assert hidden == [504.] and left == []
    assert at(out, 504.) < -123.
    changed = np.abs(out - y) > 0
    assert np.all(np.abs(F[changed] - 504.) <= 0.126)       # nothing else is touched
    assert at(y, 504.) == -106.                             # the input is not changed


def test_a_stronger_line_is_a_signal_and_stays():
    y = scan([(600., -90.)])
    out, hidden, left = hide(y, [[600., -106.]])
    assert hidden == [] and [m for m, _ in left] == [600.] and np.array_equal(out, y)


def test_a_line_the_calibration_does_not_know_stays():
    y = scan([(528., -106.)])
    out, hidden, left = hide(y, [[504., -106.]])
    assert hidden == [] and [m for m, _ in left] == [528.] and np.array_equal(out, y)


def test_a_signal_beside_the_line_keeps_it():
    y = scan([(504., -106.), (504.1, -90.)])
    out, hidden, _ = hide(y, [[504., -106.]])
    assert hidden == [] and np.array_equal(out, y)


def test_the_calibration_stores_the_levels(tmp_path, monkeypatch):
    monkeypatch.setattr(C, 'calibration_dir', lambda: str(tmp_path))
    f = np.arange(24.0, 1700.0001, 0.025)
    y = -125. + np.random.RandomState(1).randn(f.size) * 0.3
    i = int(round((504. - 24.) / 0.025))
    y[i - 1:i + 2] = (-112., -106., -112.)
    saved, text = C.calibrate(f, y, f[0], 156, {'gain': 15., 'sample_rate': 6000000},
                              receiver=AIRSPY_MINI)
    assert saved, text
    known = C.find_profile(15., 6000000)[0]['meta']['own_line_levels']
    assert known == [[504.0, -106.0]]


def test_a_scan_hides_the_line_and_keeps_the_measured_values(monkeypatch, home):
    import sim
    from fake_airspy import FakeAirspyLib
    from test_sdrwrapper_airspy_scan import Backend, no_rtl
    from profile_scan import make
    from wwb_scanner.scanner import main, sdrwrapper

    def one(spurs, known):
        monkeypatch.setattr(sdrwrapper, 'Airspy', Backend(FakeAirspyLib(
            air=sim.Air(noise=0.002).tone(480.0e6, 0.01))))
        monkeypatch.setattr(sdrwrapper, 'RtlSdr', no_rtl)
        monkeypatch.setattr(C, 'find_profile', lambda *a, **k: (
            None if known is None else {'meta': {'own_line_levels': known}}, ''))
        sc = main.Scanner(config=make('airspy_mini', 470., 490., sampling={'sample_rate': 6.0e6},
                                      processing={'clean_spurs': spurs}), history=None)
        sc.run_scan()
        assert sc.error is None, sc.error
        f, y = sim.spectrum_arrays(sc)
        return sc.spectrum, f, y

    _, f, plain = one(False, None)
    top = float(plain[np.abs(f - 480.) < 0.03].max())
    sp, f, y = one(True, [[480.0, top]])
    assert y[np.abs(f - 480.) < 0.03].max() < top - 15.
    assert sp.cleanup_info['own_lines_hidden'] == [480.0] and not sp.cleanup_info.get('own_lines')
    assert abs(float(np.max(sp.raw_dbFS[np.abs(f - 480.) < 0.03])) - top) < 1.
    sp, f, y = one(False, [[480.0, top]])
    assert y[np.abs(f - 480.) < 0.03].max() > top - 1. and sp.cleanup_info['own_lines']
