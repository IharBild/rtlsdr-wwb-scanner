"""The cursor reading of the graph (Graph.qml asks activeSpectrum.get_peak_near) must reach the data of
both kinds of scan item. It was missing from SpectrumGraph.qml and LiveSpectrumGraph.qml since V23.2: every
move of the mouse over the plot logged a TypeError (the log of the owner, 14.12.2026: 3800 lines) and the
reading showed nothing."""
import wwb_scanner
from pathlib import Path
from test_v2215_window import _child, _WINDOW

QML = Path(wwb_scanner.__file__).resolve().parent / 'ui' / 'pyside' / 'qml'


def test_both_scan_items_pass_the_peak_search_on():
    for name in ('SpectrumGraph.qml', 'LiveSpectrumGraph.qml'):
        text = (QML / name).read_text(encoding='utf-8')
        assert 'function get_peak_near(value, reach)' in text, name
        assert 'graphData.get_peak_near(value, reach)' in text, name


_CODE = _WINDOW + r'''
with open('scan.csv', 'w') as f:
    f.write(''.join('%.3f,%.1f\n' % (470 + 0.025 * i, -60 - i % 7) for i in range(200)))
js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('scan.csv')).toString()))
pump(1.0)
# the highest point within the reach: point 7 (470.175) is -60, its neighbours are lower
x = js('activeSpectrum.get_peak_near(470.18, 0.03).x')
y = js('activeSpectrum.get_peak_near(470.18, 0.03).y')
assert abs(x - 470.175) < 1e-6 and y == -60.0, (x, y)
assert abs(js('activeSpectrum.get_peak_near(300, 0.03).x') - 470.0) < 1e-6    # nothing within reach: the nearest point
print('child ok', flush=True)
'''


def test_the_cursor_finds_the_peak_in_the_window(tmpdir):
    _child(_CODE, tmpdir)
