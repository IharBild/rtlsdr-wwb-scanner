"""V23.6 (expert review DSP-2, the part for the screen): the cursor plaque names the highest single-tile reading of
the point under the cursor when it is 3 dB or more above the averaged point (a signal that one of two tiles saw).
No second line is drawn: a second trace cost 0.6-0.9 s per redraw at 200 % (V23.4)."""
import numpy as np
import wwb_scanner
from pathlib import Path
from wwb_scanner.scan_objects.samplearray import SampleArray
from wwb_scanner.ui.pyside.graph import tile_peak_gain

QML = Path(wwb_scanner.__file__).resolve().parent / 'ui' / 'pyside' / 'qml'


def _two_tiles(first, second):
    sd = SampleArray()
    sd.insert_sorted(SampleArray.create(frequency=np.array([100.0, 100.025]), dbFS=np.array(first, dtype=float)))
    sd.insert_sorted(SampleArray.create(frequency=np.array([100.025, 100.05]), dbFS=np.array(second, dtype=float)))
    return sd


def test_a_point_read_by_one_of_two_tiles_reports_the_gain():
    sd = _two_tiles([-100., -70.], [-100., -100.])
    peak, gain = tile_peak_gain(sd, 100.025)
    assert abs(peak - (-70.)) < 1e-6 and 2.9 < gain < 3.1


def test_nothing_to_say_for_a_plain_point_or_without_data():
    sd = _two_tiles([-100., -90.], [-90., -100.])
    assert tile_peak_gain(sd, 100.025)[1] < 0.05
    assert tile_peak_gain(SampleArray(), 100.0) is None
    assert tile_peak_gain(None, 100.0) is None
    assert tile_peak_gain(sd, 300.0) is None         # far from any point


def test_both_scan_items_pass_the_reading_on_and_the_plaque_shows_it():
    for name in ('SpectrumGraph.qml', 'LiveSpectrumGraph.qml'):
        text = (QML / name).read_text(encoding='utf-8')
        assert 'function tile_peak_gain(value)' in text, name
        assert 'graphData.tile_peak_gain(value)' in text, name
    graph = (QML / 'Graph.qml').read_text(encoding='utf-8')
    assert 'objectName: \'tilePeakLine\'' in graph
