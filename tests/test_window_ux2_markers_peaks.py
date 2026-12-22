"""V23.6 (expert review UX-2): markers M1..M4 with a delta, the next peak, cursor keys, the cursor plaque with the level
over the floor and the levels of the other scans, and the peak table with "Copy as CSV"."""
from test_window_scan_aids import _WINDOW_AIDS
from test_v2214_window import _child

HEAD = _WINDOW_AIDS[:_WINDOW_AIDS.index('# a scan 500-510 MHz')]

BODY = r'''
def write(name, levels):
    with open(name, 'w') as f:
        for i in range(401):
            mhz = 500 + 0.025 * i
            lvl = -100
            for at, v in levels:
                if abs(mhz - at) < 0.01:
                    lvl = v
            f.write('%.3f,%.1f\n' % (mhz, lvl))
def load(name):
    js('chartWrapper.loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath(name)).toString()))
    pump(1.0)

def shown(name):
    got = items(name)
    return bool(got) and got[0].isVisible()

write('a.csv', [(505, -50), (507, -60), (508.5, -80)])
load('a.csv')

# markers: none at first, M1..M4, the fifth drops the oldest, the delta of the last two
assert not shown('markerBox') and js('chartWrapper.markers.length') == 0
js('chartWrapper.addMarkerAt(505, -50)'); pump(0.3)
assert shown('markerBox') and len([m for m in items('markerLine') if m.isVisible()]) == 1
assert not shown('markerDelta'), 'one marker has no delta'
js('chartWrapper.addMarkerAt(507, -60)'); pump(0.3)
assert shown('markerDelta')
d = items('markerDelta')[0].property('text')
assert '+2.000' in d and '-10.0' in d and 'M1' in d and 'M2' in d, d
for f in (508, 509, 509.5):
    js('chartWrapper.addMarkerAt(%s, -90)' % f)
pump(0.3)
assert js('chartWrapper.markers.length') == 4 and js('chartWrapper.markers[0].f') == 507, 'the oldest goes'
rows = sorted(r.property('text') for r in items('markerRow'))
assert len(rows) == 4 and rows[0].startswith('M1') and rows[3].startswith('M4'), rows
js('chartWrapper.clearMarkers()'); pump(0.3)
assert not shown('markerBox') and js('chartWrapper.markers.length') == 0

# the cursor: next peak both ways, keys by a pixel
assert js('chartWrapper.placeCursor(505, 0)')
assert abs(js('chartWrapper.mouseDataPoint.x') - 505) < 0.02
js('chartWrapper.jumpPeak(1)'); pump(0.2)
assert abs(js('chartWrapper.mouseDataPoint.x') - 507) < 0.02, js('chartWrapper.mouseDataPoint.x')
js('chartWrapper.jumpPeak(-1)'); js('chartWrapper.jumpPeak(-1)'); pump(0.2)
assert abs(js('chartWrapper.mouseDataPoint.x') - 505) < 0.02, 'no peak below 505: stays'
before = js('chartWrapper.mouseDataPoint.x')
js('chartWrapper.stepCursor(1, 1)'); pump(0.2)
assert js('chartWrapper.mouseDataPoint.x') > before
js('chartWrapper.stepCursor(-1, 10)'); pump(0.2)
assert js('chartWrapper.mouseDataPoint.x') < before

# the plaque: the level over the floor of the scan
js('chartWrapper.placeCursor(505, 0)'); pump(0.2)
line = items('floorLine')[0].property('text')
assert '+50.0' in line, line
assert js('chartWrapper.cursorOtherLevels().length') == 0, 'one scan: no list of other scans'

# a second scan: the plaque lists the level of the other one at the cursor
write('b.csv', [(505, -70)])
load('b.csv')
js('chartWrapper.placeCursor(505, 0)'); pump(0.3)
lv = json.loads(js('JSON.stringify(chartWrapper.cursorOtherLevels())'))
assert len(lv) == 1 and abs(lv[0]['y'] - (-50.0)) < 0.2, lv

# the peak table
load('a.csv')
js('peakDialog.open()'); pump(0.8)
rows = items('peakRow')
assert len(rows) >= 3, len(rows)
t = json.loads(js('JSON.stringify(chartWrapper.activeSpectrum.peak_table(3))'))
assert [round(r['f'], 1) for r in t] == [505.0, 507.0, 508.5], t
from wwb_scanner.ui.pyside.qt import QtGui
QtGui.QGuiApplication.clipboard().setText('')
js('peakDialog.spectrumGraph.copy_peaks_csv(10)')
text = QtGui.QGuiApplication.clipboard().text()
assert text.splitlines()[0] == 'f_MHz;level_dBFS_Hz;over_floor_dB' and '505.000;-50.0;50.0' in text, text
js('peakDialog.markRequested(505, -50)'); pump(0.3)
assert js('chartWrapper.markers.length') == 1
js('peakDialog.close()')
print('ux2 ok', flush=True)
'''


def test_markers_next_peak_plaque_and_peak_table(tmpdir):
    r = _child(HEAD + BODY, tmpdir)
    assert r.returncode == 0 and 'ux2 ok' in r.stdout, (r.returncode, r.stdout[-2000:], r.stderr[-3000:])
