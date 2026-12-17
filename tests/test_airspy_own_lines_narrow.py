"""A narrow line on the grid of the Airspy's clocks is remembered, compared and hidden by its
own three points (17.12.2026: the GSM carrier on 959.8 MHz was one line with 960.0 - the spur
stayed whenever the carrier grew, and the carrier was hidden with it whenever it did not)."""
import numpy as np
import pytest

from wwb_scanner.receivers.profile import AIRSPY_MINI
from wwb_scanner.scanner import cleanup as C

F = np.arange(24.0, 1700.0001, 0.025)


def ix(mhz):
    return int(round((mhz - F[0]) / 0.025))


def scan(spur=-90., gsm=-102., gsm_from=959.7, spur_at=960.):
    y = -118. + np.random.RandomState(5).randn(F.size) * 0.3
    if gsm is not None:
        y[ix(gsm_from):ix(959.95) + 1] = gsm
        y[ix(959.8)] = gsm + 1.
    if spur is not None:
        y[ix(spur_at) - 1:ix(spur_at) + 2] = (spur - 5., spur, spur - 5.)
    return y


def hide(cal, y):
    known = [e for e in C.find_own_lines(F, cal, 6.) if C._own_line_learned(e[0], e[1], 0.025, 6.)]
    out, hidden, left = C.hide_own_lines(F, y, [], known, 6.)
    return out, any(abs(m - 960.) < 0.06 for m in hidden)


def test_the_line_is_its_own_three_points():
    lines = [e for e in C.find_own_lines(F, scan(), 6.) if e[0] - 0.01 < 960. < e[0] + 0.025 * len(e[1])]
    assert len(lines) == 1
    assert abs(lines[0][0] - 959.975) < 0.001 and len(lines[0][1]) == 3


def test_without_a_grid_nothing_is_cut():
    lines = [e for e in C.find_own_lines(F, scan()) if e[0] - 0.01 < 960. < e[0] + 0.025 * len(e[1])]
    assert lines[0][0] < 959.71


@pytest.mark.parametrize('louder', [0., 4., 8., 12.])
def test_the_spur_is_hidden_whatever_the_neighbour_does(louder):
    y = scan(gsm=-102. + louder)
    out, hidden = hide(scan(), y)
    assert hidden and out[ix(960.)] < -98.


def test_the_neighbour_is_not_touched():
    y = scan()
    out, hidden = hide(scan(), y)
    assert hidden
    changed = np.flatnonzero(out != y)
    near = changed[np.abs(F[changed] - 960.) < 0.5]
    assert np.all(np.abs(F[near] - 960.) <= 0.026)


def test_a_wide_neighbour_in_the_calibration_does_not_lose_the_spur():
    _, hidden = hide(scan(gsm_from=959.5), scan())
    assert hidden


@pytest.mark.parametrize('over', [10., 20.])
def test_a_transmitter_on_the_line_stays(over):
    y = scan(spur=-90. + over)
    out, hidden = hide(scan(), y)
    assert not hidden and out[ix(960.)] == y[ix(960.)]


def test_a_wide_signal_centred_on_the_grid_is_not_notched():
    y = scan(spur=None, gsm=None)
    y[ix(959.9):ix(960.1) + 1] = -92.
    out, hidden = hide(scan(), y)
    assert not hidden and out[ix(960.)] == -92.


@pytest.mark.parametrize('spur_at', [959.975, 960.025])
def test_a_line_one_point_off_is_found(spur_at):
    _, hidden = hide(scan(spur_at=spur_at, gsm=None), scan(spur_at=spur_at, gsm=None))
    assert hidden


def test_a_weak_grid_line_is_still_hidden():
    y = scan(spur=-113., gsm=None)
    _, hidden = hide(scan(spur=-113., gsm=None), y)
    assert hidden


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(C, 'calibration_dir', lambda: str(tmp_path))


def calibrate(y):
    saved, text = C.calibrate(F, y, F[0], 156, {'gain': 15., 'sample_rate': 6000000},
                              receiver=AIRSPY_MINI)
    assert saved, text
    return C.find_profile(15., 6000000)[0]['meta']['own_lines_cal']


def test_a_calibration_stores_the_narrow_line(folder):
    known = calibrate(scan(gsm_from=959.5))
    out, hidden, _ = C.hide_own_lines(F, scan(), [], known, 6.)
    assert 960. in hidden


def test_a_line_glued_by_an_older_version_is_cut_when_the_file_is_read(folder, monkeypatch):
    old = C.find_own_lines
    monkeypatch.setattr(C, 'find_own_lines', lambda f, y, grid=0.: old(f, y))
    known = calibrate(scan())
    y = scan(gsm=-90.)
    out, hidden, _ = C.hide_own_lines(F, y, [], known, 6.)
    assert 960. in hidden and out[ix(959.8)] == y[ix(959.8)]
    out, hidden, _ = C.hide_own_lines(F, scan(), [], known, 6.)
    assert out[ix(959.8)] == scan()[ix(959.8)]
