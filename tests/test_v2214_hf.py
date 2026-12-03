"""V22.14 block 5.1: the dongle's own lines below 31 MHz (decision of
27.11.2026). The calibration without antenna starts at 0.5 MHz and keeps the
narrow lines there; a scan with the same gain hides them like own spurs, up to
their level without antenna + 6 dB. Floor shape and levelling stay as before
(from 31 MHz), the values as measured are kept.
"""
import numpy as np
import pytest

import sim
from wwb_scanner.scanner import cleanup as C, main

BIN = 0.025
# a few of the lines of the user's V4 without antenna, 27.11 (MHz: dB)
LINES = {4.05: 14.0, 8.35: 29.0, 15.15: 15.0, 22.225: 17.0}


def grid(lo, hi):
    return np.round(lo + BIN * np.arange(int(round((hi - lo) / BIN)) + 1), 4)


def noise(f, level=-100., seed=0):
    return level + 0.1 * np.random.RandomState(seed).randn(f.size)


def add_line(y, f, mhz, db, floor=-100.):
    """One narrow tone as a Hann window shows it: centre and one point each side."""
    i = int(np.argmin(np.abs(f - mhz)))
    for k, d in ((0, 0.), (-1, -6.), (1, -6.)):
        y[i + k] = 10 * np.log10(10 ** (y[i + k] / 10.) +
                                 10 ** ((floor + db + d) / 10.) - (10 ** (floor / 10.) if k == 0 else 0))
    return y


def cal_scan(lo=0.5, hi=140., lines=LINES, seed=0):
    f = grid(lo, hi)
    y = noise(f, seed=seed)
    y[f < 29.] += 6.                       # the HF path is noisier
    for mhz, db in lines.items():
        if lo < mhz < hi:
            add_line(y, f, mhz, db, floor=-94.)
    return f, y


def profile(**kw):
    f, y = cal_scan(**kw)
    return C.build_profile(f, y, float(f[0]), 31, meta={'gain': 33.8, 'sample_rate': 2.4e6})


def level(f, y, mhz):
    return y[int(np.argmin(np.abs(f - mhz)))]


# ---------------------------------------------------------------- calibration

def test_calibration_starts_at_half_a_megahertz():
    assert C.CALIBRATION_RANGE_MHZ == (0.5, 1766.0)


def test_calibration_keeps_the_lines_and_floor_from_31():
    prof = profile()
    got = dict((round(f, 3), db) for f, db in prof['hf_lines'])
    for mhz, db in LINES.items():
        assert got[mhz] == pytest.approx(db, abs=0.6)
    assert all(f < 31. for f in got) and len(got) <= len(LINES) + 1
    assert prof['freq'][0] == pytest.approx(31.0) and prof['floor_db'].size == prof['freq'].size
    assert prof['floor_ref_db'] == pytest.approx(-100., abs=0.2)      # not the HF noise


def test_floor_and_spurs_above_31_are_as_from_31():
    f, y = cal_scan()
    add_line(y, f, 43.2, 9.)                # an own spur of the 14.4 MHz grid
    add_line(y, f, 77.3, 12.)               # something received
    whole = C.build_profile(f, y, 0.5, 31)
    m = f >= 31. - 1e-6
    upper = C.build_profile(f[m], y[m], 0.5, 31)
    for key in ('freq', 'floor_db', 'spur_pw', 'ripple_db'):
        assert np.array_equal(whole[key], upper[key]), key
    assert whole['spurs'] == upper['spurs'] and whole['external'] == upper['external']
    assert 'hf_lines' not in upper


def test_calibration_that_starts_higher_does_not_know_the_lines():
    assert 'hf_lines' not in profile(lo=31.)
    assert 'hf_lines' not in profile(lo=20.)     # only a part of the range


def test_lines_are_saved_and_named(tmpdir):
    from wwb_scanner import paths
    paths.set_data_dir(str(tmpdir.join('data')))
    try:
        prof = profile()
        C.save_profile(prof, C.profile_path(33.8, 2.4e6))
        assert C.load_profile(C.profile_path(33.8, 2.4e6))['hf_lines'] == prof['hf_lines']
        assert '%d own lines below 31 MHz' % len(prof['hf_lines']) in C.status_text(33.8, 2.4e6)
        old = profile(lo=31.)
        C.save_profile(old, C.profile_path(33.8, 2.4e6))
        assert 'calibrate again' in C.status_text(33.8, 2.4e6)
        f, y = cal_scan(hi=400.)
        ok, text = C.calibrate(f, y, 0.5, 0.775, {'gain': 33.8, 'sample_rate': 2.4e6})
        assert ok, text
        assert 'own lines below 31 MHz (4.050, 8.350, 15.150, 22.225' in text
    finally:
        paths.set_data_dir(None)


# ---------------------------------------------------------------- hiding

def test_lines_are_hidden_up_to_6_db_above_the_calibration():
    lines = profile()['hf_lines']
    f = grid(0.5, 30.)
    y = noise(f, seed=3)
    add_line(y, f, 4.05, 10.)               # weaker than without antenna
    add_line(y, f, 8.35, 34.)               # 5 dB more: still the own line
    add_line(y, f, 15.15, 24.)              # 9 dB more: may be a transmitter
    add_line(y, f, 18.0, 10.)               # no line of the dongle there
    raw = y.copy()
    out, hidden, kept = C.hide_hf_lines(f, y, lines)
    assert np.array_equal(y, raw)
    assert hidden == [4.05, 8.35]
    assert [k[0] for k in kept] == [15.15]
    assert level(f, out, 4.05) < -99. and level(f, out, 8.35) < -99.
    assert level(f, out, 15.15) == level(f, y, 15.15)
    assert level(f, out, 18.0) == level(f, y, 18.0)


def test_a_wide_signal_on_a_line_stays():
    lines = profile()['hf_lines']
    f = grid(0.5, 30.)
    y = noise(f, seed=4)
    y[np.abs(f - 8.35) <= 0.1] += 12.
    out, hidden, kept = C.hide_hf_lines(f, y, lines)
    assert hidden == [] and np.allclose(out, y)


def test_a_line_one_point_to_the_side_is_found():
    f = grid(0.5, 30.)
    y = add_line(noise(f), f, 8.375, 20.)
    _, hidden, _ = C.hide_hf_lines(f, y, [[8.35, 25.]])
    assert hidden == [8.375]


def test_bad_entries_are_left_out():
    f = grid(0.5, 30.)
    y = add_line(noise(f), f, 8.35, 20.)
    out, hidden, kept = C.hide_hf_lines(f, y, [[8.35], 'x', [None, 1], [float('nan'), 3],
                                               [40., 30.], [14.4, 30.]])
    assert hidden == [] and kept == [] and np.allclose(out, y)


def test_clean_hides_them_with_the_spur_switch_only():
    prof = profile()
    f = grid(0.5, 60.)
    y = noise(f, seed=5)
    add_line(y, f, 8.35, 28.)
    for kw in (dict(profile=prof, flatten=False), dict(spur_profile=prof, flatten=False)):
        out, info = C.clean(f, y, 0.5, 31, ripple=False, **kw)
        assert info['hf'] == {'hidden': [8.35], 'kept': []}
        assert level(f, out, 8.35) < -99.
    out, info = C.clean(f, y, 0.5, 31, ripple=False, spurs=False, profile=prof, flatten=False)
    assert 'hf' not in info and level(f, out, 8.35) == level(f, y, 8.35)


def test_levelling_still_starts_at_31():
    # V23.1: only for a calibration made before the floor below 31 MHz was kept
    # (no 'hf_freq'); with the new calibration the levelling starts at 0.5 MHz,
    # see test_cleanup_hf_floor_levelling.py
    prof = profile()
    for k in ('hf_freq', 'hf_floor_db'):
        del prof[k]
    f = grid(0.5, 60.)
    y = noise(f, seed=6)
    out, info = C.clean(f, y, 0.5, 31, ripple=False, spurs=False, profile=prof)
    assert info['flatten']
    low = f < 30.9
    assert np.array_equal(out[low], y[low])


def test_without_a_calibration_they_are_reported_as_not_hidden():
    f = grid(0.5, 30.)
    y = add_line(noise(f), f, 8.35, 28.)
    for prof in (None, profile(lo=31.)):
        out, info = C.clean(f, y, 0.5, 31, ripple=False, profile=prof, flatten=False)
        assert info['hf']['unknown'] and info['hf']['hidden'] == []
        assert level(f, out, 8.35) == level(f, y, 8.35)
    _, info = C.clean(grid(470., 480.), noise(grid(470., 480.)), 470., 31, ripple=False)
    assert 'hf' not in info


def test_a_line_on_the_grid_uses_its_calibrated_level():
    f = grid(0.5, 60.)
    y = add_line(noise(f), f, 28.8, 40.)            # over the usual 20 dB limit
    _, info = C.clean(f, y, 0.5, 31, ripple=False, flatten=False,
                      profile={'hf_lines': [[28.8, 42.]]})
    assert 28.8 in info['spurs_removed']
    _, info = C.clean(f, y, 0.5, 31, ripple=False, flatten=False, profile={'hf_lines': []})
    assert [k[0] for k in info['spurs_kept']] == [28.8]


# ---------------------------------------------------------------- scan and window

def test_status_line_and_marks():
    from wwb_scanner.ui.pyside.graph import SpectrumGraphData
    info = {'spurs': True, 'spurs_removed': [], 'hf': {'hidden': [8.35], 'kept': [[15.15, 24.]],
                                                       'no_calibration': [40.2]}}
    text = ', '.join(main.hf_note_parts(info))
    assert '1 own line(s) below 31 MHz hidden' in text
    assert 'kept below 31 MHz: 15.150 (+24 dB)' in text
    assert 'NOT hidden at 40.2 dB' in text
    assert 'below 31' in main.Scanner._clean_note(info)
    merged = main.merge_band_infos([
        {'ranges': [[0.5, 30]], 'spurs': True, 'hf': {'hidden': [8.35], 'kept': []}},
        {'ranges': [[30, 88]], 'spurs': True},
        {'ranges': [[25, 30]], 'spurs': True, 'hf': {'hidden': [], 'kept': [], 'unknown': True,
                                                    'no_calibration': [44.5]}}])
    assert merged['hf'] == {'hidden': [8.35], 'kept': [], 'no_calibration': [44.5]}
    sp = type('S', (), {'cleanup_info': info})()
    marks = SpectrumGraphData.spur_marks_of(sp)
    assert marks == [{'f': 8.35, 'db': 0., 'kept': False}, {'f': 15.15, 'db': 24., 'kept': True}]


@pytest.mark.parametrize('calibrated', [True, False])
def test_scan_below_31_keeps_the_raw_values(monkeypatch, tmpdir, caplog, calibrated):
    import logging
    from wwb_scanner import paths
    paths.set_data_dir(str(tmpdir.join('data')))
    try:
        if calibrated:
            prof = profile()
            prof['hf_lines'] = [[8.35, 80.]]        # the simulator's tone is strong
            C.save_profile(prof, C.profile_path(33.8, 2.4e6))
        air = sim.Air(noise=0.01).tone(8.35e6, 0.02)
        with caplog.at_level(logging.INFO, logger='wwb_scanner.status'):
            sc, sdr, _ = sim.run_scan(monkeypatch, tmpdir, 6., 11., gain=33.8,
                                      clean={'clean_ripple': False, 'clean_spurs': True,
                                             'clean_floor': False},
                                      sdr_kwargs={'air': air})
        assert sc.error is None, sc.error
        f, y = sim.spectrum_arrays(sc)
        raw = np.asarray(sc.spectrum.raw_dbFS)
        i = int(np.argmin(np.abs(f - 8.35)))
        info = sc.spectrum.cleanup_info
        assert raw[i] > np.median(raw) + 15.
        if calibrated:
            assert info['hf']['hidden'] and y[i] < np.median(y) + 3.
            assert 'below 31 MHz hidden' in caplog.text
        else:
            assert info['hf']['no_calibration'] == [33.8] and y[i] == raw[i]
            assert 'NOT hidden at 33.8 dB' in caplog.text
    finally:
        paths.set_data_dir(None)
