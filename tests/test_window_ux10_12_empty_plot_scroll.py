"""V23.6 (expert review UX-12, UX-10): the plot of a window without a scan shows the axes of the planned range (not a
bare grid), and the line that moves the view under the plot is shown only when the view is zoomed."""
from test_window_scan_aids import _WINDOW_AIDS
from test_v2214_window import _child

HEAD = _WINDOW_AIDS[:_WINDOW_AIDS.index('# a scan 500-510 MHz')]

BODY = r'''
pump(1.0)
lo, hi = js('scanControls.startFreq'), js('scanControls.endFreq')
assert hi > lo > 0, (lo, hi)
ax_lo, ax_hi = js('chartWrapper.freqAxis.min'), js('chartWrapper.freqAxis.max')
assert abs(ax_lo - lo) < 1e-6 and abs(ax_hi - hi) < 1e-6, ('no scan: the axis shows the planned range', ax_lo, ax_hi, lo, hi)
y_lo, y_hi = js('chartWrapper.levelAxis.min'), js('chartWrapper.levelAxis.max')
assert -160 < y_lo < y_hi <= 0 and y_hi - y_lo >= 30, (y_lo, y_hi)

bar = items('graphViewControls')[0]
assert not bar.isVisible(), 'no zoom: no scroll line'
with open('scan.csv', 'w') as f:
    for i in range(401):
        f.write('%.3f,%.1f\n' % (500 + 0.025 * i, -100))
js('chartWrapper.loadFromFile(%s)' % json.dumps(
    QtCore.QUrl.fromLocalFile(os.path.abspath('scan.csv')).toString()))
pump(1.0)
assert abs(js('chartWrapper.freqAxis.min') - 500) < 0.1, 'the data replace the planned range'
assert not items('graphViewControls')[0].isVisible()
js('chartWrapper.zoomIn()'); pump(0.8)
assert items('graphViewControls')[0].isVisible(), 'zoomed: the scroll line'
js('chartWrapper.resetView()'); pump(0.8)
assert not items('graphViewControls')[0].isVisible(), 'reset: hidden again'
print('ux10 ok', flush=True)
'''


def test_empty_plot_has_axes_and_scroll_line_only_when_zoomed(tmpdir):
    r = _child(HEAD + BODY, tmpdir)
    assert r.returncode == 0 and 'ux10 ok' in r.stdout, (r.returncode, r.stdout[-2000:], r.stderr[-3000:])
