"""The calibration "is the antenna connected?" check counts lines of the same power at any Window Size.

Seen in the owner's log (Airspy Mini, 24-27.12.2026): with a terminator 55, 52, 56 "strong signals" were counted
against a limit of 50, then the same calibration passed. A narrower point shows the same line higher over the
floor, so at Window Size 480 more lines reached the fixed 6 dB."""
from wwb_scanner.scanner import cleanup

import numpy as np


class _Airspy:
    key = 'airspy_mini'


def _why(bin_mhz, over_db, lines=60):
    f = np.arange(30., 500., bin_mhz)
    y = np.full(f.size, -120.)
    prof = dict(floor_ref_db=-120., freq=f, floor_db=y,
                external=[[100.5 + 3. * i, over_db] for i in range(lines)])
    return cleanup.check_calibration_scan(f, y, prof, receiver=_Airspy())


def test_at_25_khz_the_limit_is_as_before():
    assert '60 strong signals' in _why(0.025, 6.0)
    assert _why(0.025, 5.9) == ''


def test_a_line_that_is_weak_at_25_khz_is_not_strong_in_a_narrow_point():
    assert _why(0.0125, 8.0) == ''                  # 7 dB at 12.5 kHz is about 5 dB at 25 kHz
    assert '60 strong signals' in _why(0.0125, 8.5)


def test_wider_points_keep_the_limit_of_6_db():
    assert '60 strong signals' in _why(0.05, 6.0)
