"""Own frequencies and ranges below a threshold (wwb_scanner/coordination.py).

The rule behind every case: what was not measured, or measured with lost
sensitivity, is never reported as free."""
import numpy as np
import pytest

from wwb_scanner import coordination as C

STEP = 0.025


def scan(lo=500.0, hi=510.0, floor=-100.0):
    f = np.round(np.arange(lo, hi + STEP / 2, STEP), 6)
    return f, np.full(f.size, floor)


def spans(report):
    return [(round(r['lo'], 4), round(r['hi'], 4)) for r in report['free']]


# ---------------------------------------------------------------- own list
def test_parse_reads_comma_decimals_khz_names_and_comments():
    items, bad = C.parse_frequencies(
        '518.200 Vocal 1\n# a comment\n\n606,5; IEM drums\n823100\n')
    assert items == [(518.2, 'Vocal 1'), (606.5, 'IEM drums'), (823.1, '')]
    assert bad == []


@pytest.mark.parametrize('line', ['vocal 518.2', '0', '-500', '99999999', 'nan', '518..2'])
def test_parse_reports_a_line_that_is_not_a_frequency(line):
    items, bad = C.parse_frequencies('500 ok\n' + line)
    assert items == [(500.0, 'ok')]
    assert bad == [line]


# ---------------------------------------------------------------- threshold
def test_suggested_threshold_is_10_db_over_the_quiet_part():
    f, y = scan()
    y[:100] = -40.0                         # a quarter of the scan is a signal
    assert C.suggest_threshold(f, y) == -90.0


def test_no_threshold_without_measured_points():
    f, y = scan()
    y[:] = np.nan
    assert C.suggest_threshold(f, y) is None
    assert C.suggest_threshold(f[:0], y[:0]) is None
    y[:] = -140.0                           # "no data" of the files
    assert C.suggest_threshold(f, y) is None


# ---------------------------------------------------------------- free ranges
def test_a_carrier_splits_the_free_range():
    f, y = scan()
    y[(f > 504.99) & (f < 505.01)] = -50.0  # one point at 505.000
    got = C.free_ranges(f, y, -90.0, 0.2)
    assert spans(got) == [(499.9875, 504.9875), (505.0125, 510.0125)]


def test_a_range_narrower_than_asked_is_left_out():
    f, y = scan()
    y[:] = -50.0
    y[(f >= 505.0) & (f < 505.149)] = -100.0        # 6 points = 150 kHz
    assert C.free_ranges(f, y, -90.0, 0.2)['free'] == []
    assert len(C.free_ranges(f, y, -90.0, 0.15)['free']) == 1


@pytest.mark.parametrize('hole', [np.nan, -140.0])
def test_points_without_data_are_not_free(hole):
    f, y = scan()
    y[(f > 502.0) & (f < 503.0)] = hole
    got = C.free_ranges(f, y, -90.0, 0.2)
    assert all(not (r['lo'] < 502.5 < r['hi']) for r in got['free'])
    assert len(got['free']) == 2
    assert len(got['not_measured']) == 1
    lo, hi = got['not_measured'][0]
    assert 501.9 < lo < 502.1 and 502.9 < hi < 503.1


def test_a_gap_between_scanned_ranges_is_not_free():
    f = np.r_[scan(500, 502)[0], scan(600, 602)[0]]
    got = C.free_ranges(f, np.full(f.size, -100.0), -90.0, 0.2)
    assert len(got['free']) == 2
    assert got['free'][0]['hi'] < 502.1 and got['free'][1]['lo'] > 599.9
    assert len(got['not_measured']) == 1


def test_a_band_with_lost_sensitivity_is_not_free():
    f, y = scan()
    got = C.free_ranges(f, y, -90.0, 0.2, unreliable=[(503.0, 504.0)])
    assert len(got['free']) == 2
    assert all(r['hi'] <= 503.0 + STEP or r['lo'] >= 504.0 - STEP for r in got['free'])


def test_not_allowed_parts_are_left_out_and_the_status_is_named():
    f, y = scan(600.0, 620.0)
    regions = [dict(lo=24.0, hi=608.0, status='allowed'), dict(lo=608.0, hi=614.0, status='no'),
               dict(lo=614.0, hi=700.0, status='licence')]
    got = C.free_ranges(f, y, -90.0, 0.2, regions=regions)
    assert [r['status'] for r in got['free']] == ['allowed', 'licence']
    a, b = got['free']
    assert (a['lo'], a['hi']) == pytest.approx((599.9875, 607.9875))
    assert (b['lo'], b['hi']) == pytest.approx((614.0, 620.0125))
    assert len(got['not_allowed']) == 1


# ---------------------------------------------------------------- own channels
def test_own_frequency_states():
    f, y = scan()
    y[(f > 504.99) & (f < 505.01)] = -60.0
    y[(f > 507.0) & (f < 508.0)] = np.nan
    got = C.check_frequencies(f, y, -90.0, [(505.05, 'a'), (502.0, 'b'), (507.5, 'c'),
                                            (800.0, 'd'), (510.0, 'e')])
    assert [g['state'] for g in got] == ['above', 'below', 'unknown', 'unknown', 'unknown']
    assert got[0]['over'] == pytest.approx(30.0)


def test_own_frequency_in_a_deaf_band_is_unknown_not_below():
    f, y = scan()
    got = C.check_frequencies(f, y, -90.0, [(505.0, '')], unreliable=[(504.0, 506.0)])
    assert got[0]['state'] == 'unknown'


# ---------------------------------------------------------------- the text
def test_report_names_what_was_not_measured_and_warns_about_off_transmitters():
    f, y = scan()
    y[(f > 502.0) & (f < 503.0)] = np.nan
    text = C.report(f, y, -90.0, 0.2, frequencies=[(502.5, 'Vocal')])
    assert 'Not measured: 502.' in text
    assert '502.500 Vocal: not measured' in text
    assert 'switched off' in text


def test_report_without_a_free_range_says_so():
    f, y = scan()
    assert 'No range of this width is below the threshold.' in C.report(f, y, -120.0, 0.2)


def test_report_of_an_empty_scan_says_not_measured_not_free():
    f, y = scan()
    y[:] = np.nan
    assert C.report(f, y, -90.0, 0.2) == 'This scan has no measured points.'


def test_a_smaller_loss_of_sensitivity_is_named_on_the_range():
    f, y = scan()
    text = C.report(f, y, -90.0, 0.2, weak=[(503.0, 504.0, 6.4), (700.0, 701.0, 8.0)])
    assert ' kHz)  sensitivity down 6 dB in a part' in text and 'down 8' not in text


def test_marks_of_a_scan_are_split_by_the_depth_of_the_loss():
    class SP(object):
        loss_bands = [{'lo': 1., 'hi': 2., 'db': 6.}, {'lo': 3., 'hi': 4., 'db': 10.}]
        unmeasurable_bands = [{'lo': 5., 'hi': 6., 'clip': .5}]
    unreliable, weak = C.sensitivity_marks(SP())
    assert unreliable == [(3., 4.), (5., 6.)] and weak == [(1., 2., 6.)]


def test_overloaded_bands_are_not_counted_as_free():
    """Owner, 16.12.2026: a band where the receiver clipped (overload_bands) is as unreliable as an
    unmeasurable one - a level under the threshold there is not proof that the range is free."""
    class SP(object):
        loss_bands = []
        unmeasurable_bands = [{'lo': 5., 'hi': 6., 'clip': .5}]
        overload_bands = [{'lo': 790., 'hi': 821., 'clip': .2}]
    unreliable, weak = C.sensitivity_marks(SP())
    assert (790., 821.) in unreliable and (5., 6.) in unreliable and weak == []
    f, y = scan()
    got = C.free_ranges(f, y, -90.0, 0.2, unreliable=[(503.0, 504.0)])
    assert not any(r['lo'] < 504.0 and r['hi'] > 503.0 for r in got['free'])
