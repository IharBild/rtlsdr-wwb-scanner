"""tools/qa_v236_hw.py (hardware check of V23.6): the script imports and its border-jump helper is right."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import qa_v236_hw as q   # noqa: E402


def test_jump_is_the_level_step_over_a_border():
    f = np.arange(549., 551., 0.025)
    y = np.where(f < 550., -80., -70.) + np.random.RandomState(1).randn(f.size) * .1
    assert q._jump(f, y, 550.) == np.float64(q._jump(f, y, 550.))
    assert abs(q._jump(f, y, 550.) - 10.) < 0.5


def test_jump_without_points_is_nan():
    assert np.isnan(q._jump(np.array([1., 2.]), np.array([0., 0.]), 550.))


def test_the_checks_are_declared():
    for name in ('v1_memory', 'v2_listing', 'v3_gain_step', 'v4_settle', 'record_iq', 'main'):
        assert callable(getattr(q, name))
