"""V23.6: View > Narrow check. The window collects the markers, hidden spurs and weak peaks of the chosen scan, the
dongle (here the simulator) reads them again, and the rows say what is there. A scan can not start meanwhile."""
import pytest

from wwb_scanner.ui.pyside import i18n
from test_window_scan_aids import _WINDOW_AIDS
from test_v2214_window import _child

HEAD = _WINDOW_AIDS[:_WINDOW_AIDS.index('# a scan 500-510 MHz')]
MESSAGES = ['Narrow check: %d frequencies read.', 'Narrow check stopped.',
            'Narrow check: no frequency to look at. Make a scan or put a marker first.', 'Narrow check failed: %s',
            'Reading %d frequencies again (narrow bins)...']


@pytest.mark.parametrize('code', ['rus', 'pol', 'ukr', 'bel'])
def test_messages_of_the_check_are_translated(code):
    msgs = i18n.messages(code)
    for m in MESSAGES:
        assert msgs.get(m), m


BODY = r'''
import sys, types
import sim
from wwb_scanner.scanner import sdrwrapper
from wwb_scanner.ui.pyside import scanner as ui

air = sim.Air(noise=0.01).tone(501.3e6 + 900, 0.001)
sdrwrapper.RtlSdr = lambda **kw: sim.FakeRtlSdr(air=air, read_delay=0.3)
from wwb_scanner import scan_dll
scan_dll._cache['lib'] = None    # the simulator's handle must not reach librtlsdr
# the check of "is a dongle there" of the Start button is not the subject here
ui.ScannerInterface.start_problem = lambda self: ''

with open('a.csv', 'w') as f:
    for i in range(401):
        mhz = 500 + 0.025 * i
        f.write('%.3f,%.1f\n' % (mhz, -97 if i == 60 else -100))
js('chartWrapper.loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('a.csv')).toString()))
pump(1.0)
js('narrowDialog.open()'); pump(0.5)
assert js('narrowDialog.candidates.length') == 1, 'the weak peak of the scan at 501.5'
js('chartWrapper.addMarkerAt(501.3, -99)'); pump(0.3)
assert js('narrowDialog.candidates.length') == 2 and js('narrowDialog.candidates[0].why') == 'marker'
js('narrowDialog.run()'); pump(0.1)
assert js('scanner.recheckRunning') is True
assert js('scanControls.scanRunning') is False
js('scanControls.toggleScan()'); pump(0.1)
assert js('scanner.running') is False, 'no scan while the check reads the dongle'
for _ in range(100):
    pump(0.1)
    if not js('scanner.recheckRunning'):
        break
pump(0.5)
rows = json.loads(js('JSON.stringify(scanner.recheckRows)'))
assert [(r['f'], r['why'], r['verdict']) for r in rows] == [(501.3, 'marker', 'carrier'),
                                                            (501.5, 'weak', 'nothing')], rows
assert abs(rows[0]['offset_hz'] - 900) < 150
texts = [i.property('text') for i in items('narrowVerdict')]
assert sorted(texts) == ['Narrow carrier', 'Nothing over the floor'], texts
assert '2 frequencies read' in js('scanner.recheckText')
print('narrow ok', flush=True)
'''


def test_the_window_reads_the_candidates_again(tmpdir):
    import os
    tests = os.path.dirname(os.path.abspath(__file__))
    r = _child('import sys\nsys.path.insert(0, %r)\n' % tests + HEAD + BODY, tmpdir)
    assert r.returncode == 0 and 'narrow ok' in r.stdout, (r.returncode, r.stdout[-2000:], r.stderr[-3000:])
