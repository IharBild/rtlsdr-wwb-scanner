"""V23.6 (expert review UX-3): the free ranges of Bands > Free ranges are easy to see (a solid track along the bottom of
the plot, bands stronger than 0.12), the threshold has its own colour (not one of the greens of the free ranges and
of "my frequencies"), and Ctrl+F shows and hides them."""
from test_window_scan_aids import _WINDOW_AIDS
from test_v2214_window import _child

HEAD = _WINDOW_AIDS[:_WINDOW_AIDS.index('# a scan 500-510 MHz')]

BODY = r'''
with open('scan.csv', 'w') as f:
    for i in range(401):
        mhz = 500 + 0.025 * i
        f.write('%.3f,%.1f\n' % (mhz, -50 if abs(mhz - 505) < 0.01 else -100))
js('chartWrapper.loadFromFile(%s)' % json.dumps(
    QtCore.QUrl.fromLocalFile(os.path.abspath('scan.csv')).toString()))
pump(1.0)

def shown(name):
    got = items(name)
    return bool(got) and got[0].isVisible()

assert not shown('freeTrack') and not shown('thresholdLine')
js('freeDialog.open()'); pump(0.8)
assert shown('freeTrack'), 'free ranges: a track along the plot'
assert items('freeTrack')[0].property('height') >= 6
spans = items('freeSpanRepeater')[0]
band = [i for i in items('freeBand')]
assert band and all(b.property('opacity') >= 0.2 for b in band), [b.property('opacity') for b in band]
line = items('thresholdLine')[0]
tag = items('thresholdTag')[0]
c = lambda it, p: it.property(p).name()
colour = c(line, 'color')
assert colour not in ('#43b05c', '#5fd07a', '#22c55e', '#17782f', '#1d8a3a'), colour    # none of the greens
assert colour in ('#38d6c9', '#0b6b66'), colour           # Theme.threshold, dark or light

# Ctrl+F: a closed window opens, a shown threshold is hidden
js('freeDialog.close()'); pump(0.5)
assert shown('thresholdLine')                      # stays after the window (stage 5)
js('freeShortcut.trigger()'); pump(0.5)
assert not shown('thresholdLine') and not shown('freeTrack'), 'Ctrl+F hides what is shown'
js('freeShortcut.trigger()'); pump(0.8)
assert shown('thresholdLine') and shown('freeTrack'), 'Ctrl+F shows it again'
js('freeDialog.close()'); js('freeDialog.hideThreshold()')
print('ux3 ok', flush=True)
'''


def test_free_ranges_are_visible_and_ctrl_f_toggles_them(tmpdir):
    r = _child(HEAD + BODY, tmpdir)
    assert r.returncode == 0 and 'ux3 ok' in r.stdout, (r.returncode, r.stdout[-2000:], r.stderr[-3000:])


BODY4 = r'''
with open('scan.csv', 'w') as f:
    for i in range(401):
        f.write('%.3f,%.1f\n' % (500 + 0.025 * i, -100))
js('chartWrapper.loadFromFile(%s)' % json.dumps(
    QtCore.QUrl.fromLocalFile(os.path.abspath('scan.csv')).toString()))
pump(1.0)

def shown(name):
    got = items(name)
    return bool(got) and got[0].isVisible()

# UX-4: a legend of the marks, off until View > Legend of marks is switched on
assert not shown('marksLegend')
js('uiSettings.showMarksLegend = true'); pump(0.5)
assert shown('marksLegend')
def keys():
    return sorted(r.property('key') for r in items('legendRow') if r.isVisible())
def spurs(on):
    return ['spur', 'spurKept'] if on else []
js('chartWrapper.showSpurs = false'); pump(0.3)
assert keys() == ['image', 'loss', 'product', 'unmeasurable'], keys()
js('chartWrapper.showSpurs = true'); pump(0.3)
assert keys() == sorted(['image', 'loss', 'product', 'unmeasurable'] + spurs(True)), keys()
js('chartWrapper.showSpurs = false')
js('bandSettings.own = "502.5 IEM"'); js('freeDialog.open()'); pump(0.8)
assert keys() == ['free', 'image', 'loss', 'own', 'product', 'threshold', 'unmeasurable'], keys()
js('freeDialog.close()'); js('freeDialog.hideThreshold()'); js('bandSettings.own = ""'); pump(0.3)
js('uiSettings.showImageMarks = false'); pump(0.3)
assert 'image' not in [r.property('key') for r in items('legendRow') if r.isVisible()], 'a switched-off mark has no row'
js('uiSettings.showImageMarks = true')
js('uiSettings.showMarksLegend = false'); pump(0.3)
assert not shown('marksLegend')
print('ux4 ok', flush=True)
'''


def test_the_legend_of_marks_lists_the_marks_that_are_on(tmpdir):
    r = _child(HEAD + BODY4, tmpdir)
    assert r.returncode == 0 and 'ux4 ok' in r.stdout, (r.returncode, r.stdout[-2000:], r.stderr[-3000:])
