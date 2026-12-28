"""L-1 and M-3 (deep test of 27.12.2026): a TV multiplex is never called free, and a scan with no quiet part at all
takes its reference from the receiver's floor calibration instead of the signal that fills it."""
import numpy as np
import pytest

from wwb_scanner import coordination as C
from wwb_scanner.file_handlers import exporters

STEP = 0.025
FLOOR = -101.0


def air(lo, hi, seed=1):
    f = np.round(np.arange(lo, hi + STEP / 2, STEP), 6)
    return f, FLOOR + np.random.RandomState(seed).normal(0., .15, f.size)


def multiplex(f, y, lo, over, seed=2):
    """A faded DVB-T multiplex in the 8 MHz channel from ``lo``: median ``over`` dB above the floor."""
    m = (f >= lo + .2) & (f <= lo + 7.8)
    y = y.copy()
    y[m] = FLOOR + over + 3. * np.sin(2 * np.pi * (f[m] - lo) / 1.9) + np.random.RandomState(seed).normal(0., .4, m.sum())
    return y


def free_in(got, lo, hi):
    return sum(max(0., min(r['hi'], hi) - max(r['lo'], lo)) for r in got['free'])


@pytest.mark.parametrize('over', [8., 11., 30.])
def test_a_weak_faded_multiplex_is_not_free(over):
    f, y = air(470., 510.)
    y = multiplex(f, y, 486., over)
    got = C.free_ranges(f, y, C.suggest_threshold(f, y), .2)
    assert free_in(got, 486., 494.) == 0.
    assert got['tv'] == [(486.0, 494.0)]
    assert free_in(got, 470., 486.) > 15. and free_in(got, 494., 510.) > 15.


def test_wireless_microphones_are_no_multiplex():
    f, y = air(470., 510.)
    for mhz in (487.0, 488.2, 489.6, 491.0, 492.4):
        y[np.abs(f - mhz) <= .09] = FLOOR + 40.
    got = C.free_ranges(f, y, C.suggest_threshold(f, y), .2)
    assert got['tv'] == []
    assert free_in(got, 486., 494.) > 5.


def test_the_us_raster_is_seen_too():
    f, y = air(470., 510.)
    m = (f >= 476.2) & (f <= 481.8)
    y[m] = FLOOR + 9.
    got = C.free_ranges(f, y, FLOOR + 10., .2)
    assert free_in(got, 476., 482.) == 0.


def test_an_own_frequency_on_a_multiplex_is_not_called_below():
    f, y = air(470., 510.)
    y = multiplex(f, y, 486., 8.)
    text = C.report(f, y, FLOOR + 16., .2, frequencies=[(490.0, 'Vocal'), (500.0, 'IEM')])
    assert '490.000 Vocal: below the threshold, but on a TV multiplex' in text
    assert '500.000 IEM: below the threshold' in text.split('\n')
    assert 'TV multiplex, not counted: 486.000-494.000' in text


def filled(cnr=40.):
    """478-502 MHz, all of it on three multiplexes."""
    f, y = air(478., 502.)
    for lo in (478., 486., 494.):
        y = multiplex(f, y, lo, cnr, seed=int(lo))
    return f, y


def test_without_a_quiet_part_the_threshold_comes_from_the_calibration():
    f, y = filled()
    assert C.suggest_threshold(f, y, cal_floor=FLOOR) == FLOOR + C.MARGIN_DB
    got = C.free_ranges(f, y, FLOOR + C.MARGIN_DB, .2, cal_floor=FLOOR)
    assert got['free'] == []
    assert 'No quiet part in this scan' in C.report(f, y, FLOOR + 10., .2, cal_floor=FLOOR)


def test_an_antenna_with_more_noise_than_the_calibration_keeps_the_threshold_of_the_scan():
    """Airspy with an antenna on the owner's PC: the quiet part 16-18 dB above the terminated floor."""
    f, y = air(470., 510.)
    assert C.suggest_threshold(f, y, cal_floor=FLOOR - 18.) == C.suggest_threshold(f, y)
    text = C.report(f, y, FLOOR + 10., .2, cal_floor=FLOOR - 18.)
    assert 'No quiet part' not in text


class _Spectrum:
    def __init__(self, info):
        self.cleanup_info = info


def test_the_calibrated_floor_is_known_only_for_a_levelled_scan():
    assert C.calibrated_floor(_Spectrum({'flatten': True, 'floor_ref_db': -101.5})) == -101.5
    assert C.calibrated_floor(_Spectrum({'flatten': False, 'floor_ref_db': -101.5})) is None
    assert C.calibrated_floor(_Spectrum(None)) is None


@pytest.mark.parametrize('values,cal', [
    (np.r_[np.full(875, -60.), np.full(125, -101.)], None),       # 7 of 8 channels on multiplexes
    (np.full(1000, -60.), -101.),                                 # all of them, with a calibration
])
def test_the_zero_of_a_wsm_file_is_not_a_signal(values, cal):
    assert exporters.wsm_zero(values, cal) == -101.


def test_the_zero_of_a_wsm_file_of_an_ordinary_scan_is_as_before():
    f, y = air(470., 510.)
    y = multiplex(f, y, 486., 30.)
    assert exporters.wsm_zero(y, None) == float(np.percentile(y, 20))
