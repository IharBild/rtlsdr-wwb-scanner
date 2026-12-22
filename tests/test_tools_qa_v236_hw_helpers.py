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


def test_muxes_are_found_and_borders_make_touching_bands():
    f = np.arange(470., 560., 0.025)
    y = np.full(f.size, -100.) + np.random.RandomState(2).randn(f.size) * .3
    for lo in (490., 520.):
        y[(f >= lo) & (f < lo + 7.8)] = -75.
    y[(f >= 540.) & (f < 541.)] = -75.                     # a narrow carrier is not a multiplex
    got = q.find_muxes(f, y)
    assert len(got) == 2 and abs(got[0] - 493.9) < .5 and abs(got[1] - 523.9) < .5
    bands = q.make_bands(470., 560., got)
    assert [b[0] for b in bands[1:]] == [b[1] for b in bands[:-1]]
    assert bands[0][2] != bands[1][2]


def test_line_excess_sees_a_narrow_line_and_not_a_flat_floor():
    rs = np.random.RandomState(3)
    n = 2048 * 40
    t = np.arange(n)
    noise = (rs.randn(n) + 1j * rs.randn(n)) * 0.01
    tone = 0.02 * np.exp(2j * np.pi * 0.25 * t)           # 0.6 MHz off the centre at 2.4 MS/s, about +6 dB per bin
    assert q.line_excess_db(noise + tone) > 6.
    assert q.line_excess_db(noise) < 2.5       # the largest of 2000 noisy bins


def test_spur_frequencies_pick_the_strongest_apart_and_nothing_weak():
    cands = [475.2, 489.6, 504.0, 518.4, 532.8, 547.2]
    ex = dict(zip(cands, [0.2, 9., 8., 0.4, 2.5, 5.]))
    assert q.pick_spur_frequencies(ex, most=2) == [489.6, 504.0]
    assert q.pick_spur_frequencies(ex, most=4) == [489.6, 504.0, 547.2]      # weaker than min_db are left out
    assert q.pick_spur_frequencies({c: 0.3 for c in cands}) == []


def test_airspy_qa_script_imports_and_declares_its_checks():
    import qa_airspy_hw as a
    for name in ('a1_listing', 'a2_smoke', 'a3_scans', 'a4_repeat', 'a5_lines', 'a6_probe', 'main'):
        assert callable(getattr(a, name))
    cfg = a.AirspyLab.config(a.AirspyLab.__new__(a.AirspyLab), 470, 480)
    assert cfg['device']['profile'] == 'airspy_mini' and cfg['sampling']['sample_rate'] == 6.0e6
