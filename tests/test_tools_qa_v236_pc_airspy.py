"""V23.6 (DSP-5, DSP-11, TODO-HW): the analysis of tools/qa_v236_pc_airspy.py (Airspy Mini variant of qa_v236_pc.py)
on made-up data. The measurement itself needs the Airspy."""
import importlib.util
import os

import numpy as np

_T = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools')
spec = importlib.util.spec_from_file_location('qa_v236_pc_airspy', os.path.join(_T, 'qa_v236_pc_airspy.py'))
qa = importlib.util.module_from_spec(spec)
import sys
sys.path.insert(0, _T)
spec.loader.exec_module(qa)


def _grid(a, b):
    return np.round(np.arange(a, b, 0.025), 3)


def test_line_level_is_the_peak_near_the_line_over_the_floor_around_it():
    f = _grid(470.0, 490.0)
    y = np.full(f.size, -100.0)
    y[np.abs(f - 480.0) <= 0.026] = -80.0
    assert abs(qa.line_over_floor(f, y, 480.0) - 20.0) < 1e-9


def test_line_level_is_nan_when_the_scan_does_not_cover_the_line():
    f = _grid(470.0, 475.0)
    assert np.isnan(qa.line_over_floor(f, np.full(f.size, -100.0), 480.0))


def test_a_steady_receiver_is_settled_from_the_first_minute():
    rows = [(m, -100.0 + 0.02 * (m % 2), 20.0) for m in (0, 3, 6, 9)]
    s = qa.summarize_levels(rows)
    assert abs(s['floor_change_db']) < 0.1 and s['settled_after_min'] == 0


def test_a_warming_receiver_settles_at_the_first_row_that_stays_within_0_2_db():
    rows = [(0, -100.0, 20.0), (3, -99.5, 20.4), (6, -99.1, 20.1), (9, -99.0, 20.0), (12, -99.0, 20.0)]
    s = qa.summarize_levels(rows)
    assert abs(s['floor_change_db'] - 1.0) < 1e-9 and s['settled_after_min'] == 6


def test_it_reuses_the_comparison_of_the_dongle_script():
    f = _grid(240.0, 260.0)
    a = np.full(f.size, -100.0)
    assert qa.shifted_differences(f, a, f, a, f, a)['regions'] == []


def test_one_odd_last_row_does_not_make_the_whole_run_unsettled():
    """Owner's Airspy run 22.12.2026: floor wandered within 0.23 dB, the last row happened to be the lowest;
    comparing every row with the last one called the run 'settled after 45 min'."""
    floors = [-128.77, -128.71, -128.75, -128.70, -128.78, -128.72, -128.69, -128.82,
              -128.82, -128.81, -128.71, -128.71, -128.72, -128.73, -128.67, -128.90]
    rows = [(3. * k, fl, 26.7 + 0.1 * ((-1) ** k)) for k, fl in enumerate(floors)]
    s = qa.summarize_levels(rows)
    assert s['settled_after_min'] == 0
    assert abs(s['floor_span_db'] - 0.23) < 0.005 and abs(s['line_span_db'] - 0.2) < 1e-9


def test_levels_in_a_range_gives_the_points_for_the_report(tmp_path):
    f = _grid(249.0, 251.0)
    y = np.arange(f.size, dtype=float)
    got = qa.levels_in(f, y, 249.675, 249.750)
    assert [round(x[0], 3) for x in got] == [249.675, 249.7, 249.725, 249.75]
    assert [x[1] for x in got] == list(y[(f >= 249.675) & (f <= 249.750)])


def test_a_scan_is_saved_as_a_csv_with_frequency_and_level(tmp_path):
    f = _grid(100.0, 100.1)
    y = -100.0 + np.arange(f.size)
    p = qa.save_scan_csv(str(tmp_path), 'a_240', f, y)
    lines = open(p, encoding='utf-8').read().splitlines()
    assert lines[0] == 'MHz;dBFS_Hz' and len(lines) == 1 + f.size and lines[1].startswith('100.000;-100.')
