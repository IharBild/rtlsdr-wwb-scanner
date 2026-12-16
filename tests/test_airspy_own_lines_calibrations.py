"""Own lines of the Airspy from two calibrations (17.12.2026, terminator, index 18):
600 MHz read -90.8 in one calibration and -95.6 in the next and was left in the scan
by 0.1 dB; the second calibration had learned base stations (938.0, 820.6 MHz)."""
import os

import numpy as np
import pytest

from wwb_scanner.receivers.profile import AIRSPY_MINI
from wwb_scanner.scanner import cleanup as C

F = np.arange(24.0, 1700.0001, 0.025)


def scan(lines):
    y = -125. + np.random.RandomState(1).randn(F.size) * 0.3
    for mhz, top in lines:
        i = int(round((mhz - F[0]) / 0.025))
        y[i - 1:i + 2] = top
    return y


def calibrate(lines):
    saved, text = C.calibrate(F, scan(lines), F[0], 156, {'gain': 15., 'sample_rate': 6000000},
                              receiver=AIRSPY_MINI)
    assert saved, text


def known():
    """{MHz: highest level} of the lines a scan hides by."""
    lines = C.find_profile(15., 6000000)[0]['meta']['own_lines_cal']
    return {round(f0 + 0.0125 * (len(db) - 1), 2): max(db) for f0, db in lines}


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(C, 'calibration_dir', lambda: str(tmp_path))
    return tmp_path


@pytest.mark.parametrize('first, second', [(-91., -96.), (-96., -91.)])
def test_a_grid_line_has_the_higher_level_of_the_two_calibrations(first, second):
    calibrate([(600., first)])
    calibrate([(600., second)])
    assert known() == {600.: -91.}


def test_a_line_of_the_6_mhz_grid_too():
    calibrate([(810., -100.)])
    calibrate([(810., -105.)])
    assert known() == {810.: -100.}


def test_a_grid_line_only_the_previous_calibration_saw_is_kept():
    calibrate([(504., -106.), (912., -103.)])
    calibrate([(504., -106.)])
    assert known() == {504.: -106., 912.: -103.}


def test_a_line_off_the_grid_comes_from_the_current_calibration_alone():
    calibrate([(504., -106.), (539.8, -100.), (701.3, -104.)])
    calibrate([(504., -106.), (539.8, -108.)])
    assert known() == {504.: -106., 539.8: -108.}


def test_only_the_last_two_count():
    calibrate([(600., -91.)])
    calibrate([(600., -96.)])
    calibrate([(600., -97.)])
    assert known() == {600.: -96.}


def test_the_files_keep_what_each_calibration_measured(folder):
    calibrate([(600., -91.)])
    calibrate([(600., -96.)])
    stored = C.load_profile(C.profile_path(15., 6000000))['meta']['own_lines_cal']
    assert max(stored[0][1]) == -96.


def test_a_damaged_previous_file_is_left_out():
    calibrate([(600., -96.)])
    with open(C.profile_path(15., 6000000)[:-4] + '.prev.npz', 'wb') as fh:
        fh.write(b'not a calibration')
    assert known() == {600.: -96.}


def test_a_previous_file_of_another_receiver_is_left_out():
    calibrate([(600., -91.)])
    calibrate([(600., -96.)])
    prev = C.profile_path(15., 6000000)[:-4] + '.prev.npz'
    p = C.load_profile(prev)
    p['meta']['serial'] = 'ANOTHER'
    os.replace(C.save_profile(p, prev), prev)
    assert known() == {600.: -96.}


@pytest.mark.parametrize('mhz', [791.3, 820.6, 925.45, 938.0, 953.625, 959.8])
def test_a_line_off_the_grid_in_a_cellular_downlink_is_not_an_own_line(mhz):
    calibrate([(504., -106.), (mhz, -108.)])
    assert known() == {504.: -106.}


@pytest.mark.parametrize('mhz', [790.2, 822.5, 923.5, 961.5])
def test_a_line_outside_the_downlinks_is_learned(mhz):
    calibrate([(mhz, -108.)])
    assert known() == {mhz: -108.}


@pytest.mark.parametrize('mhz', [810., 930., 936., 960.])
def test_a_grid_line_in_a_cellular_downlink_is_learned(mhz):
    calibrate([(mhz, -108.)])
    assert known() == {mhz: -108.}
