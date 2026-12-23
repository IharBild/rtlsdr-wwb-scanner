"""Airspy own lines are hidden only up to the level they had without antenna
(08.12.2026: with the antenna and nothing else there they read within -2...0 dB
of the terminator; with a signal there 5...26 dB higher)."""
import numpy as np
import pytest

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


def cal(lines):
    """What a calibration remembers of a scan without antenna with these lines."""
    return C.find_own_lines(F, scan(lines))


def hide(y, known):
    found = C.own_grid_lines(F, y, AIRSPY_MINI.own_line_grid_mhz)
    return C.hide_own_lines(F, y, found, known)


def test_a_line_at_its_calibrated_level_is_hidden():
    y = scan([(504., -106.)])
    out, hidden, left = hide(y, cal([(504., -106.5)]))
    assert hidden == [504.] and left == []
    assert at(out, 504.) < -123.
    changed = np.abs(out - y) > 0
    assert np.all(np.abs(F[changed] - 504.) <= 0.126)       # nothing else is touched
    assert at(y, 504.) == -106.                             # the input is not changed


def test_a_line_off_the_grid_is_hidden_too():
    y = scan([(510., -106.), (539.8, -110.)])
    out, hidden, left = hide(y, cal([(510., -106.), (539.8, -110.)]))
    assert [round(m, 3) for m in hidden] == [510., 539.8] and left == []
    assert at(out, 510.) < -123. and at(out, 539.8) < -123.


def test_lines_at_the_ends_of_the_range_are_hidden():
    y = scan([(470.025, -106.), (699.975, -108.)])
    out, hidden, _ = hide(y, cal([(470.025, -106.), (699.975, -108.)]))
    assert len(hidden) == 2
    assert at(out, 470.025) < -123. and at(out, 699.975) < -123.


def test_the_margin_covers_the_spread_of_a_max_hold():
    out, hidden, _ = hide(scan([(510., -102.5)]), cal([(510., -106.)]))       # +3.5 dB
    assert hidden and at(out, 510.) < -123.


def test_a_stronger_line_is_a_signal_and_stays():
    y = scan([(600., -90.)])
    out, hidden, left = hide(y, cal([(600., -106.)]))
    assert hidden == [] and [m for m, _ in left] == [600.] and np.array_equal(out, y)


def test_a_stronger_line_off_the_grid_is_named():
    y = scan([(510., -90.)])
    out, hidden, left = hide(y, cal([(510., -106.)]))
    assert hidden == [] and [round(m, 3) for m, _ in left] == [510.] and np.array_equal(out, y)


def test_a_line_the_calibration_does_not_know_stays():
    y = scan([(528., -106.)])
    out, hidden, left = hide(y, cal([(504., -106.)]))
    assert 528. not in hidden and [m for m, _ in left] == [528.]
    assert at(out, 528.) == -106.


def test_a_signal_beside_the_line_keeps_it():
    y = scan([(504., -106.), (504.1, -90.)])
    out, hidden, _ = hide(y, cal([(504., -106.)]))
    assert hidden == [] and np.array_equal(out, y)


def test_a_wide_hump_is_not_remembered():
    y = scan([])
    y[(F >= 600.) & (F <= 601.)] += 8.          # 1 MHz: a signal or the floor, not a line
    assert C.find_own_lines(F, y) == []


def test_the_calibration_stores_the_lines(tmp_path, monkeypatch):
    monkeypatch.setattr(C, 'calibration_dir', lambda: str(tmp_path))
    f = np.arange(24.0, 1700.0001, 0.025)
    y = -125. + np.random.RandomState(1).randn(f.size) * 0.3
    for mhz in (24.0, 504., 510.):
        i = int(round((mhz - 24.) / 0.025))
        y[max(i - 1, 0):i + 2] = -106.
    saved, text = C.calibrate(f, y, f[0], 156, {'gain': 15., 'sample_rate': 6000000},
                              receiver=AIRSPY_MINI)
    assert saved, text
    assert '3 own lines' in text and 'own spurs' not in text and 'NOT removed' not in text
    known = C.find_profile(15., 6000000)[0]['meta']['own_lines_cal']
    tops = [(round(f0 + 0.0125 * (len(db) - 1), 1), max(db)) for f0, db in known]
    assert tops == [(24.0, -106.0), (504.0, -106.0), (510.0, -106.0)]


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
            None if known is None else {'meta': {'own_lines_cal': known}}, ''))
        sc = main.Scanner(config=make('airspy_mini', 470., 490., sampling={'sample_rate': 6.0e6},
                                      processing={'clean_spurs': spurs}), history=None)
        sc.run_scan()
        assert sc.error is None, sc.error
        f, y = sim.spectrum_arrays(sc)
        return sc.spectrum, f, y

    _, f, plain = one(False, None)
    top = float(plain[np.abs(f - 480.) < 0.03].max())
    sp, f, y = one(True, [[479.975, [top, top, top]]])
    assert y[np.abs(f - 480.) < 0.03].max() < top - 15.
    assert sp.cleanup_info['own_lines_hidden'] == [480.0] and not sp.cleanup_info.get('own_lines')
    assert abs(float(np.max(sp.raw_dbFS[np.abs(f - 480.) < 0.03])) - top) < 1.
    sp, f, y = one(False, [[479.975, [top, top, top]]])
    assert y[np.abs(f - 480.) < 0.03].max() > top - 1. and sp.cleanup_info['own_lines']


# --- V23.6: hidden silently fails without a floor calibration: the scan must say so ------------------------------

def test_without_a_floor_calibration_the_scan_says_the_own_lines_stay(monkeypatch, home):
    import sim
    from fake_airspy import FakeAirspyLib
    from test_sdrwrapper_airspy_scan import Backend, no_rtl
    from profile_scan import make
    from wwb_scanner import scan_summary
    from wwb_scanner.scanner import main, sdrwrapper

    def one(spurs, flatten):
        monkeypatch.setattr(sdrwrapper, 'Airspy', Backend(FakeAirspyLib(
            air=sim.Air(noise=0.002).tone(480.0e6, 0.01))))
        monkeypatch.setattr(sdrwrapper, 'RtlSdr', no_rtl)
        sc = main.Scanner(config=make('airspy_mini', 470., 490., sampling={'sample_rate': 6.0e6},
                                      processing={'clean_spurs': spurs, 'clean_floor': flatten}), history=None)
        sc.run_scan()
        assert sc.error is None, sc.error
        info = getattr(sc.spectrum, 'cleanup_info', None) or {}
        return info, [r['kind'] for r in scan_summary._remarks_of_cleaning(sc.spectrum)]

    for flatten in (False, True):
        info, kinds = one(True, flatten)
        assert info['own_lines_not_hidden'] and 'own_not_hidden' in kinds, (flatten, info)
    info, kinds = one(False, True)                # hiding switched off: nothing to warn about
    assert 'own_lines_not_hidden' not in info and 'own_not_hidden' not in kinds


def test_a_line_left_because_it_is_louder_says_by_how_much():
    """17.12.2026: with the antenna 480 MHz read 21 dB over its calibration and stayed; the mark says it."""
    f = np.arange(470., 500.0001, 0.025)
    y = -118. + np.random.RandomState(2).randn(f.size) * 0.3
    i = int(np.argmin(np.abs(f - 480.)))
    cal = y.copy()
    cal[i - 1:i + 2] = (-96., -90., -96.)
    known = [e for e in C.find_own_lines(f, cal, 6.) if abs(e[0] + 0.0125 * (len(e[1]) - 1) - 480.) < 0.1]
    y[i - 1:i + 2] = (-75., -69., -75.)
    excess = {}
    _, hidden, left = C.hide_own_lines(f, y, [], known, 6., excess)
    assert not hidden and len(left) == 1 and left[0][0] == 480.0
    assert excess[480.0] == pytest.approx(21., abs=0.6)


def test_a_line_the_calibration_does_not_know_has_no_excess():
    f = np.arange(470., 500.0001, 0.025)
    y = -118. + np.random.RandomState(2).randn(f.size) * 0.3
    i = int(np.argmin(np.abs(f - 480.)))
    y[i - 1:i + 2] = (-96., -90., -96.)
    excess = {}
    _, _, left = C.hide_own_lines(f, y, [[480.0, 28.]], [[490.0, [-100., -100., -100.]]], 6., excess)
    assert left == [[480.0, 28.]] and excess == {}



def test_the_scan_keeps_the_excess_with_the_line(monkeypatch, home):
    """A line 20 dB over its calibration stays, and its entry carries the 20 dB (the mark names it)."""
    import sim
    from fake_airspy import FakeAirspyLib
    from test_sdrwrapper_airspy_scan import Backend, no_rtl
    from profile_scan import make
    from wwb_scanner.scanner import main, sdrwrapper

    def one(known):
        monkeypatch.setattr(sdrwrapper, 'Airspy', Backend(FakeAirspyLib(
            air=sim.Air(noise=0.002).tone(480.0e6, 0.01))))
        monkeypatch.setattr(sdrwrapper, 'RtlSdr', no_rtl)
        monkeypatch.setattr(C, 'find_profile', lambda *a, **k: (
            None if known is None else {'meta': {'own_lines_cal': known}}, ''))
        sc = main.Scanner(config=make('airspy_mini', 470., 490., sampling={'sample_rate': 6.0e6},
                                      processing={'clean_spurs': True}), history=None)
        sc.run_scan()
        assert sc.error is None, sc.error
        f, y = sim.spectrum_arrays(sc)
        return sc.spectrum, f, y

    sp, f, y = one([[479.975, [-100., -100., -100.]]])
    top = float(y[np.abs(f - 480.) < 0.03].max())
    sp, f, y = one([[479.975, [top - 20., top - 20., top - 20.]]])
    kept = sp.cleanup_info['own_lines']
    assert [m for m, *_ in kept] == [480.0] and len(kept[0]) == 3 and 18. < kept[0][2] < 22.
