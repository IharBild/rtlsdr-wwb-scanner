"""Redesign stage 2: the summary of a scan for the window. What was not measured
is never reported as fine, and a file that was not checked is not "clean"."""
import numpy as np
import pytest

import sim
from wwb_scanner import scan_summary
from wwb_scanner.scan_objects.samplearray import SampleArray
from wwb_scanner.scan_objects.spectrum import Spectrum
from wwb_scanner.scanner.config import ScanConfig


def make(f, y=None, lo=470., hi=480., ranges='', **marks):
    sp = Spectrum()
    f = np.asarray(f, float)
    y = np.full(f.size, -100.) if y is None else np.asarray(y, float)
    sp.sample_data = SampleArray.create(frequency=f, dbFS=y)
    if lo is not None:
        sp.scan_config = ScanConfig(scan_range=[lo, hi], scan_ranges=ranges)
    for k, v in marks.items():
        setattr(sp, k, v)
    return sp


def grid(lo, hi):
    return np.arange(int(round(lo * 40)), int(round(hi * 40)) + 1) / 40.


def kinds(s):
    return [r['kind'] for r in s['remarks']]


def spans(s, kind):
    return [r for r in s['remarks'] if r['kind'] == kind][0]['spans']


def test_a_complete_scan_has_no_remarks():
    s = scan_summary.summarize(make(grid(470, 480)))
    assert s['state'] == 'clean' and s['remarks'] == [] and s['ours']


def test_no_points_is_not_clean():
    s = scan_summary.summarize(make([]))
    assert s['state'] == 'empty'
    assert scan_summary.summarize(None)['state'] == 'empty'


@pytest.mark.parametrize('f,y,expected', [
    (grid(470, 475), None, (475.0, 480.0)),                    # stopped: the end is missing
    (grid(474, 480), None, (470.0, 474.0)),                    # the start is missing
    (np.r_[grid(470, 473), grid(476, 480)], None, (473.0, 476.0)),
    (grid(470, 480), np.where(abs(grid(470, 480) - 475) <= 0.5, np.nan, -100.), (474.5, 475.5)),
    (grid(470, 480), np.where(abs(grid(470, 480) - 475) <= 0.5, -140., -100.), (474.5, 475.5)),
])
def test_what_was_not_measured(f, y, expected):
    s = scan_summary.summarize(make(f, y))
    assert s['state'] == 'gaps' and kinds(s) == ['not_measured']
    (got,) = spans(s, 'not_measured')
    assert got == pytest.approx(expected, abs=0.04)
    assert s['remarks'][0]['level'] == 'error'


def test_the_space_between_the_ranges_is_not_a_gap():
    f = np.r_[grid(470, 480), grid(520, 530)]
    sp = make(f, lo=470, hi=530, ranges='[[470, 480], [520, 530]]')
    assert scan_summary.summarize(sp)['state'] == 'clean'
    # a whole range missing is
    sp = make(grid(470, 480), lo=470, hi=530, ranges='[[470, 480], [520, 530]]')
    assert spans(scan_summary.summarize(sp), 'not_measured') == [pytest.approx((520, 530))]


def test_an_imported_file_is_not_called_clean():
    s = scan_summary.summarize(make(grid(470, 480), lo=None))
    assert s['state'] == 'imported' and not s['ours']
    s = scan_summary.summarize(make(np.r_[grid(470, 473), grid(476, 480)], lo=None))
    assert s['state'] == 'gaps'


def test_marks_and_cleaning_become_remarks():
    sp = make(grid(470, 480),
              unmeasurable_bands=[{'lo': 471., 'hi': 472., 'clip': 0.1}],
              loss_bands=[{'lo': 473., 'hi': 474., 'db': 25., 'signal': 473.5},
                          {'lo': 476., 'hi': 477., 'db': 4., 'signal': 476.5}],
              image_marks=[{'f': 475., 'of': 473.5, 'hidden': False}],
              product_marks=[{'f': 478., 'delta': 1., 'drop': 8.}],
              overlap_marks=[{'f': 479., 'delta': 9., 'tile': 479.4}],
              cleanup_info={'spurs': True, 'spurs_removed': [475.2], 'spurs_kept': [[470.4, 22.]],
                            'comb': {'hidden': [471.1, 475.3], 'kept': []},
                            'floor_skipped': 'calibration was made with another tile step',
                            'hf': {'no_calibration': [25.4]}})
    s = scan_summary.summarize(sp)
    assert s['state'] == 'remarks'
    by = {r['kind']: r for r in s['remarks']}
    assert [r['kind'] for r in s['remarks'] if r['level'] == 'warning'] == [
        'unmeasurable', 'deaf', 'images', 'products', 'one_tile', 'floor', 'hf']
    assert by['deaf']['db'] == 25. and by['deaf']['spans'] == [(473., 474.)]
    assert by['images']['freqs'] == [475.] and by['products']['freqs'] == [478.]
    assert by['floor']['text'] == 'calibration was made with another tile step'
    assert by['weak']['level'] == 'info' and by['kept']['freqs'] == [470.4]
    assert by['hidden']['count'] == 3 and by['hidden']['level'] == 'info'


def test_info_alone_leaves_the_scan_clean():
    sp = make(grid(470, 480), cleanup_info={'spurs': True, 'spurs_removed': [475.2]})
    s = scan_summary.summarize(sp)
    assert s['state'] == 'clean' and kinds(s) == ['hidden']


@pytest.mark.parametrize('lo,hi,cfg', [
    (470., 500., dict()), (470., 500., dict(band_gain=True)), (470., 500., dict(window=480)),
    (470., 530., dict(ranges=[[470, 480], [520, 530]])),
    (470., 530., dict(ranges=[[470, 480], [520, 530]], band_gain=True)),
    (0.5, 40., dict()), (0.5, 40., dict(band_gain=True)),
])
def test_a_real_scan_has_no_false_gaps(monkeypatch, tmpdir, lo, hi, cfg):
    sc, _, _ = sim.run_scan(monkeypatch, tmpdir, lo, hi, **cfg)
    s = scan_summary.summarize(sc.spectrum)
    assert s['ours'] and 'not_measured' not in kinds(s), s
    # the same answer for the scan as it comes back from the history
    again = Spectrum.from_dbstore(eid=sc.spectrum.eid)
    assert scan_summary.summarize(again) == s

