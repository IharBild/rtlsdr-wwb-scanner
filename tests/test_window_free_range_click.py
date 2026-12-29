"""Window audit of 27.12.2026, D2: a click on a range of the list of "Free ranges" puts the cursor of the graph
there, and the graph paints the ranges without a rule of the country apart from the allowed ones."""
from test_window_scan_aids import _WINDOW_AIDS
from test_v2214_window import _child

HEAD = _WINDOW_AIDS[:_WINDOW_AIDS.index('# a scan 500-510 MHz')]

BODY = r'''
with open('s.csv', 'w') as f:
    for i in range(1201):
        mhz = 40 + 0.025 * i           # Poland: a rule up to 47 MHz, none above
        f.write('%.3f,%.1f\n' % (mhz, -40. if 44 < mhz < 45 else -100.))
js('chartWrapper.loadFromFile(%s)' % json.dumps(
    QtCore.QUrl.fromLocalFile(os.path.abspath('s.csv')).toString()))
pump(1.0)
js('bandSettings.country = "PL"')
js('freeDialog.open()'); pump(0.8)
js('freeDialog.setThreshold(-80)'); pump(0.8)

def plain(v):
    return v.toVariant() if hasattr(v, 'toVariant') else v

free = plain(js('freeDialog.spans'))
other = plain(js('freeDialog.noRuleSpans'))
print('spans', free, other, flush=True)
assert free and max(b for a, b in free) <= 47.001
assert other and min(a for a, b in other) >= 46.999

report = js('freeDialog.reportText')
line = [l for l in report.split('\n') if l.startswith(('44.9', '45.0'))][0]
js("freeDialog.goToLine(%d)" % (report.index(line) + 3)); pump(0.5)
lo, hi = [float(x) for x in line.split(' ')[0].split('-')]
at = js('chartWrapper.cursorOrMiddle()')
print('cursor', at, lo, hi, flush=True)
assert abs(at - (lo + hi) / 2) < 0.1
js('freeDialog.goToLine(%d)' % report.index('MHz:')); pump(0.3)     # a heading: nothing moves
assert js('chartWrapper.cursorOrMiddle()') == at
# zoomed in elsewhere: the view is scrolled to the range
js('chartWrapper.goToRange(65, 65.2)'); pump(0.3)
for _ in range(8):
    js('chartWrapper.zoomIn()'); pump(0.1)
js('freeDialog.goToLine(%d)' % report.index(line)); pump(0.8)
at = js('chartWrapper.cursorOrMiddle()')
print('zoomed cursor', at, js('chartWrapper.pixelMhz()'), flush=True)
assert abs(at - (lo + hi) / 2) < 0.1
print('RESULT ok', flush=True)
'''


def test_a_click_on_a_free_range_puts_the_cursor_there(tmpdir):
    r = _child(HEAD + BODY, tmpdir)
    assert r.returncode == 0 and 'RESULT ok' in r.stdout, (r.returncode, r.stdout[-2000:], r.stderr[-3000:])
