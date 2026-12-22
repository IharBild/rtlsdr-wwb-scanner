"""V23.6 item 3 (decision of 15.12.2026): tick marks where one tile read at least 3 dB louder than the average of the
tiles (an intermittent signal). Off by default (View menu), drawn only; nothing in the data changes."""
import os

import numpy as np
import pytest

from wwb_scanner.scan_objects.samplearray import SampleArray
from wwb_scanner.scan_objects.spectrum import Spectrum
from wwb_scanner.ui.pyside.graph import SpectrumGraphData as GraphData

QML = os.path.join(os.path.dirname(__file__), '..', 'wwb_scanner', 'ui', 'pyside', 'qml')


def _spectrum(peak_extra):
    n = len(peak_extra)
    sd = SampleArray.create(frequency=np.arange(n) * 0.025 + 600., dbFS=np.full(n, -90.))
    assert sd.set_peak_dbFS(np.full(n, -90.) + np.asarray(peak_extra, dtype=float))
    sp = Spectrum()
    sp.sample_data = sd
    return sp


def test_neighbouring_points_make_one_mark_with_the_largest_gap():
    extra = np.zeros(200)
    extra[20:24] = [3.2, 5., 4., 3.1]          # one signal, four points
    extra[100] = 9.0                           # another one, far away
    extra[150] = 2.9                           # below 3 dB: nothing
    marks = GraphData.intermittent_marks_of(_spectrum(extra))
    assert len(marks) == 2
    assert marks[0]['db'] == pytest.approx(5.0)
    assert marks[1]['db'] == pytest.approx(9.0)
    assert 600.4 < marks[0]['f'] < 600.7


def test_no_peak_row_or_no_points_gives_no_marks():
    assert GraphData.intermittent_marks_of(None) == []
    assert GraphData.intermittent_marks_of(Spectrum()) == []


def test_the_strongest_marks_are_kept_when_there_are_too_many():
    extra = np.zeros(4000)
    extra[::4] = np.linspace(3., 30., 1000)     # 1000 separate signals
    marks = GraphData.intermittent_marks_of(_spectrum(extra), most=100)
    assert len(marks) == 100
    assert min(m['db'] for m in marks) > 27.
    assert marks == sorted(marks, key=lambda m: m['f'])


def test_the_window_files_carry_the_switch_and_the_legend():
    main = open(os.path.join(QML, 'main.qml'), encoding='utf-8').read()
    assert 'property bool showIntermittentMarks: false' in main
    assert 'showIntermittentMarks: uiSettings.showIntermittentMarks' in main
    graph = open(os.path.join(QML, 'Graph.qml'), encoding='utf-8').read()
    assert "objectName: 'intermittentMarkRepeater'" in graph
    assert "'intermittentLegend'" in graph
    for name in ('SpectrumGraph.qml', 'LiveSpectrumGraph.qml'):
        assert 'property alias intermittentMarks: graphData.intermittentMarks' in open(
            os.path.join(QML, name), encoding='utf-8').read()


def test_the_strings_are_translated():
    from wwb_scanner.ui.pyside.translations import rus, bel, pol, ukr
    for key in ('&Intermittent signal marks', 'peak 3 dB or more over the average (intermittent)'):
        for cat in (rus, bel, pol, ukr):
            assert key in cat.CATALOG, (cat.__name__, key)
