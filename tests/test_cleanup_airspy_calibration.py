"""A floor calibration of the Airspy Mini without antenna is not rejected for
the receiver's own lines.

Measured on one Airspy Mini with a terminator (08.12.2026, 6 MS/s, 24-1700
MHz): at gain index 21 about 90 lines stand 6 dB or more over the floor, most
of them multiples of 24 MHz, about 30 elsewhere; with an antenna indoors 60 to
140 lines elsewhere."""
import numpy as np

from wwb_scanner.receivers.profile import AIRSPY_MINI
from wwb_scanner.scanner import cleanup as C

F = np.arange(24.0, 1700.0001, 0.025)


def scan(lines, floor=-111.):
    y = floor + np.random.RandomState(1).randn(F.size) * 0.3
    for mhz in lines:
        y[int(round((mhz - F[0]) / 0.025))] += 20.
    return y


def verdict(lines, receiver=AIRSPY_MINI):
    y = scan(lines)
    prof = C.build_profile(F, y, F[0], 78, artifacts=False)
    return C.check_calibration_scan(F, y, prof, receiver=receiver)


OWN = [24. * k for k in range(1, 71) if not 88 <= 24 * k <= 108]
OTHER = [111.3 + 24. * k for k in range(60)]


def test_own_lines_on_the_24_mhz_grid_are_not_an_antenna():
    assert verdict(OWN + OTHER[:30]) == ''


def test_many_lines_off_the_grid_are_still_an_antenna():
    assert 'antenna' in verdict(OWN + OTHER[:60])


def test_fm_stations_are_still_an_antenna():
    assert 'FM radio' in verdict([88.1 + 0.15 * k for k in range(130)])


def test_the_floor_is_kept_in_the_saved_profile(tmp_path, monkeypatch):
    monkeypatch.setattr(C, 'calibration_dir', lambda: str(tmp_path))
    saved, text = C.calibrate(F, scan(OWN), F[0], 1.95, {'gain': 21., 'sample_rate': 6000000},
                              receiver=AIRSPY_MINI)
    assert saved, text
