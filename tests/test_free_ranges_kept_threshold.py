"""Deep test of 27.12.2026, W-9: the threshold of "Free ranges" stays on the graph after its window is closed. A next
scan made with less gain lies lower: its transmitters must not be painted as free. Failed on 777bb1f."""
from test_window_scan_aids import _WINDOW_AIDS
from test_v2214_window import _child

HEAD = _WINDOW_AIDS[:_WINDOW_AIDS.index('# a scan 500-510 MHz')]

BODY = r'''
def load(name, floor):
    with open(name, 'w') as f:
        for i in range(401):
            mhz = 500 + 0.025 * i
            f.write('%.3f,%.1f\n' % (mhz, floor + (22 if min(abs(mhz - 503), abs(mhz - 507)) < 0.06 else 0)))
    js('chartWrapper.loadFromFile(%s)' % json.dumps(
        QtCore.QUrl.fromLocalFile(os.path.abspath(name)).toString()))
    pump(1.0)

def painted():
    spans = js('freeDialog.spans')
    spans = spans.toVariant() if hasattr(spans, 'toVariant') else spans
    return [mhz for mhz in (503., 507.) if any(a <= mhz <= b for a, b in spans)], len(spans)

load('gain_49.csv', -74.)
js('freeDialog.open()'); pump(0.8)
print('first', js('freeDialog.threshold'), painted(), flush=True)
assert painted()[0] == [] and painted()[1] > 0
js('freeDialog.close()'); pump(0.5)
load('gain_19.csv', -104.)
print('second', js('freeDialog.threshold'), painted(), flush=True)
free, _n = painted()
print('RESULT painted as free: %s' % free, flush=True)
'''


def test_a_kept_threshold_does_not_paint_the_transmitters_of_the_next_scan_as_free(tmpdir):
    r = _child(HEAD + BODY, tmpdir)
    assert 'RESULT' in r.stdout, (r.returncode, r.stdout[-2000:], r.stderr[-3000:])
    assert 'RESULT painted as free: []' in r.stdout, r.stdout[-600:]
