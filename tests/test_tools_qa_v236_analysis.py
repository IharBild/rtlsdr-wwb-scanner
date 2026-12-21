"""V23.6 (DSP-5, DSP-11, TODO-HW): the analysis of tools/qa_v236_pc.py (shifted-Start comparison and cold-start
drift) on made-up data. The measurement itself needs the dongle."""
import importlib.util
import os

import numpy as np

_P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools', 'qa_v236_pc.py')
spec = importlib.util.spec_from_file_location('qa_v236_pc', _P)
qa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qa)


def _grid(a, b):
    return np.round(np.arange(a, b, 0.025), 3)


def test_the_same_floor_with_a_shifted_start_shows_no_difference_region():
    rng = np.random.RandomState(1)
    f = _grid(240.0, 260.0)
    a, a2, b = (-100 + 0.1 * rng.randn(f.size) for _ in range(3))
    got = qa.shifted_differences(f, a, f, b, f, a2)
    assert got['regions'] == [] and got['threshold_db'] >= 1.0


def test_a_step_in_one_scan_only_is_found_with_its_frequencies():
    rng = np.random.RandomState(2)
    f = _grid(240.0, 260.0)
    a, a2 = (-100 + 0.1 * rng.randn(f.size) for _ in range(2))
    b = -100 + 0.1 * rng.randn(f.size)
    b[(f >= 250.0) & (f < 250.5)] += 4.0          # a path switched inside a tile of one scan
    got = qa.shifted_differences(f, a, f, b, f, a2)
    assert len(got['regions']) == 1
    lo, hi, mean, worst = got['regions'][0]
    assert abs(lo - 250.0) < 0.03 and abs(hi - 250.475) < 0.03 and 3.5 < mean < 4.5


def test_shifted_start_compares_only_common_frequencies():
    f1 = _grid(240.0, 250.0)
    f2 = f1 + 0.0125            # no common point: nothing to compare, no crash
    got = qa.shifted_differences(f1, np.zeros(f1.size), f2, np.zeros(f2.size), f1, np.zeros(f1.size))
    assert got['common'] == 0 and got['regions'] == []


def test_cold_start_drift_in_db_hz_and_ppm():
    rows = [(0.0, -101.0, -300.0), (10.0, -100.6, -200.0), (20.0, -100.5, -130.0), (30.0, -100.5, -120.0)]
    s = qa.summarize_drift(rows, 489.6)
    assert abs(s['floor_change_db'] - 0.5) < 1e-9
    assert abs(s['offset_change_hz'] - 180.0) < 1e-9
    assert abs(s['offset_change_ppm'] - 180.0 / 489.6) < 1e-6          # Hz / MHz = ppm
    assert s['settled_after_min'] == 20.0                                 # last 2 rows within 0.2 dB / 20 Hz


class _FailingLab:
    def scan(self, name, start, end, **kw):
        return {'name': name, 'hung': False, 'aborted': False, 'f': np.array([]), 'y': np.array([]),
                'error': "ScanFailed('Error loading librtlsdr')"}


def test_failed_scans_are_not_reported_as_a_clean_floor(capsys, tmp_path):
    del qa.LINES[:]
    ok = qa.run_dsp5(_FailingLab(), str(tmp_path), True)
    text = '\n'.join(qa.LINES)
    assert ok is False
    assert 'не удался' in text and 'librtlsdr' in text
    assert 'не отличается' not in text and 'скрипт прошёл' not in text
