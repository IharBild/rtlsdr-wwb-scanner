import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import qa_rate_bench as q  # noqa: E402


def test_bin_khz_is_the_median_step_of_the_points():
    f = 470. + 0.025 * np.arange(2000)
    assert abs(q.bin_khz(f) - 25.0) < 1e-6
    f2 = 470. + 0.025098 * np.arange(2000)
    assert abs(q.bin_khz(f2) - 25.098) < 1e-3


def test_exact_25_khz_rates_are_the_ones_with_a_whole_window():
    assert q.window_for(2.4e6) == 96 and q.exact_25(2.4e6)
    assert q.window_for(2.55e6) == 102 and q.exact_25(2.55e6)
    assert q.window_for(2.56e6) == 102 and not q.exact_25(2.56e6)       # 25.098 kHz
    assert q.exact_25(2.05e6) and q.exact_25(2.875e6)


def test_verdict_calls_a_lower_floor_or_a_slow_scan_by_name():
    base = dict(time=7.0, floor=-120.0, spread=0.2, missing=0)
    good = dict(time=6.6, floor=-120.1, spread=0.2, missing=0)
    assert q.verdict(base, good)[0] == 'PASS'
    raised = dict(time=6.6, floor=-118.9, spread=0.2, missing=0)
    st, why = q.verdict(base, raised)
    assert st == 'WARN' and 'floor' in why or 'пол' in why
    lost = dict(time=6.6, floor=-120.0, spread=0.2, missing=2)
    assert q.verdict(base, lost)[0] == 'FAIL'
    slow = dict(time=7.6, floor=-120.0, spread=0.2, missing=0)
    assert q.verdict(base, slow)[0] == 'INFO'
