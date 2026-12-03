"""V23.1 (owner, 03.12.2026): the floor calibration levels the whole range, from
0.5 MHz up, not from 31 MHz only.

Before, below 31 MHz the calibration kept only the dongle's own lines; the floor
there stayed 18 dB above the rest (user's V4, terminator and open connector give
the same -77 ... -83 dBFS there) and the meaning of "3 dB over the floor" changed
at 31 MHz. Now the calibration also keeps the floor shape below 31 MHz, and a scan
is levelled with it to the same reference level as the rest."""
import numpy as np
import pytest

import sim                                  # noqa: F401  (the tests dir on the path)
from wwb_scanner.scanner import cleanup as C
from tests.test_v2214_hf import cal_scan, grid, noise, add_line


def prof(**kw):
    f, y = cal_scan(**kw)
    return C.build_profile(f, y, float(f[0]), 31, meta={'gain': 33.8, 'sample_rate': 2.4e6})


def test_the_profile_keeps_the_floor_below_31_mhz():
    p = prof()
    assert p['hf_freq'][0] == pytest.approx(0.5) and p['hf_freq'][-1] < 31.0
    assert p['hf_freq'].size == p['hf_floor_db'].size
    # cal_scan: the HF path is 6 dB noisier below 29 MHz
    f = p['hf_freq']
    assert np.median(p['hf_floor_db'][f < 28.]) == pytest.approx(-94., abs=0.3)
    assert np.median(p['hf_floor_db'][f > 29.5]) == pytest.approx(-100., abs=0.3)
    # the reference stays that of the main range
    assert p['floor_ref_db'] == pytest.approx(-100., abs=0.2)


def test_a_scan_is_levelled_below_31_mhz_to_the_reference():
    p = prof()
    f, y = cal_scan(seed=3)                  # another scan of the same dongle
    y = y.copy()
    add_line(y, f, 10.0, 20., floor=-94.)    # a real carrier 20 dB over the HF floor
    out, info = C.clean(f, y, float(f[0]), 31, profile=p, spurs=False)
    hf = (f > 1.0) & (f < 28.0) & (np.abs(f - 10.0) > 0.2)
    assert abs(np.median(out[hf]) - (-100.)) < 0.3          # was -94
    assert np.percentile(np.abs(out[hf] + 100.), 98) < 1.0
    # the carrier keeps its height over the floor
    i = int(np.argmin(np.abs(f - 10.0)))
    assert out[i] - np.median(out[hf]) == pytest.approx(20., abs=1.0)
    assert info['flatten'] and info.get('hf_flatten') is True
    # the step at 29 MHz is followed too (a median keeps edges)
    step = (f > 28.5) & (f < 29.5)
    assert np.percentile(np.abs(out[step] + 100.), 90) < 1.0


def test_an_old_calibration_does_not_level_below_31_mhz():
    p = prof()
    for k in ('hf_freq', 'hf_floor_db'):
        del p[k]
    f, y = cal_scan(seed=3)
    out, info = C.clean(f, y, float(f[0]), 31, profile=p, spurs=False)
    hf = (f > 1.0) & (f < 28.0)
    assert np.median(out[hf]) == pytest.approx(-94., abs=0.3)     # as before
    assert not info.get('hf_flatten')


def test_the_floor_below_31_mhz_is_saved_and_loaded(tmpdir):
    p = prof()
    path = str(tmpdir.join('cal.npz'))
    C.save_profile(p, path)
    q = C.load_profile(path)
    assert np.array_equal(q['hf_freq'], p['hf_freq'])
    assert np.array_equal(q['hf_floor_db'], p['hf_floor_db'])
    assert 'hf_freq' not in q['meta'] and q['hf_lines'] == p['hf_lines']


def test_a_calibration_that_does_not_reach_the_hf_has_no_hf_floor():
    assert 'hf_freq' not in prof(lo=31.)
    assert 'hf_freq' not in prof(lo=20.)


def test_the_status_text_tells_an_old_calibration_to_be_made_again(tmpdir):
    from wwb_scanner import paths
    paths.set_data_dir(str(tmpdir.join('data')))
    try:
        p = prof()
        C.save_profile(p, C.profile_path(33.8, 2.4e6))
        assert 'floor below 31 MHz is not levelled' not in C.status_text(33.8, 2.4e6)
        for k in ('hf_freq', 'hf_floor_db'):
            del p[k]
        C.save_profile(p, C.profile_path(33.8, 2.4e6))
        assert 'The floor below 31 MHz is not levelled: calibrate again.' in C.status_text(33.8, 2.4e6)
    finally:
        paths.set_data_dir(None)
