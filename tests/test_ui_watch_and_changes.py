"""V23.6: View > Watch frequencies and View > Changes since a scan in the real window (dongle: the simulator)."""
import os

import pytest

from wwb_scanner.ui.pyside import i18n
from test_window_scan_aids import _WINDOW_AIDS
from test_v2214_window import _child

HEAD = _WINDOW_AIDS[:_WINDOW_AIDS.index('# a scan 500-510 MHz')]
MESSAGES = ['Watching %d frequencies...', 'Watch stopped after %d rounds.',
            'Watch: no frequency to listen to. Write them in Bands > My frequencies or put a marker.',
            'Watch: the receiver can not tune to any of the frequencies.', 'Watch failed: %s',
            'Watch failed: dongle not found or busy.', 'The dongle is busy: stop the narrow check or the watch first.',
            'The scans are from different receivers.', 'The scans have different gain.',
            'Only one of the two scans is cleaned of own spurs.']


@pytest.mark.parametrize('code', ['rus', 'pol', 'ukr', 'bel'])
def test_messages_are_translated(code):
    msgs = i18n.messages(code)
    for m in MESSAGES:
        assert msgs.get(m), m


WATCH = r'''
import sim
from wwb_scanner.scanner import sdrwrapper
from wwb_scanner.ui.pyside import scanner as ui

air = sim.Air(noise=0.01).tone(501.3e6, 0.003)
sdrwrapper.RtlSdr = lambda **kw: sim.FakeRtlSdr(air=air, read_delay=0.05)
from wwb_scanner import scan_dll
scan_dll._cache['lib'] = None    # the simulator's handle must not reach librtlsdr
ui.ScannerInterface.start_problem = lambda self: ''

js('bandSettings.own = "501.3 Vocal 1\\n560 Spare"'); pump(0.2)
js('watchDialog.open()'); pump(0.5)
assert js('watchDialog.candidates.length') == 2
js('watchDialog.start()'); pump(0.2)
assert js('scanner.watchRunning') is True and js('scanner.recheckRunning') is True
js('scanControls.toggleScan()'); pump(0.3)
assert js('scanner.running') is False, 'no scan while the watch uses the dongle'

for _ in range(100):
    pump(0.1)
    if js('scanner.watchRows.length') == 2 and js('scanner.watchRows[0].passes') >= 3:
        break
texts = sorted(i.property('text') for i in items('watchState'))
assert texts[0] == 'Quiet' and texts[1].startswith('Signal +'), texts


assert sorted(i.property('visible') for i in items('watchAlert')) == [False, True]
js('window.width = 1400'); js('window.height = 850'); pump(1.0)
win.grabWindow().save('/tmp/out/watch.png')
del air.tones[:]
for _ in range(100):
    pump(0.1)
    # the rows change in the watch thread before the window has the signal: wait for both
    if not js('scanner.watchRows[0].busy') and not any(i.property('visible') for i in items('watchAlert')):
        break
assert js('scanner.watchRows[0].seen') >= 3 and js('scanner.watchRows[0].last_seen') > 0
assert [i.property('visible') for i in items('watchAlert')] == [False, False]
js('watchDialog.close()')
for _ in range(100):
    pump(0.1)
    if not js('scanner.watchRunning'):
        break
assert js('scanner.watchRunning') is False and js('scanner.recheckRunning') is False
assert 'rounds' in js('scanner.watchText')
print('watch ok', flush=True)
'''

CHANGES = r'''
def load(name, carriers):
    with open(name, 'w') as f:
        for i in range(401):
            mhz = 500 + 0.025 * i
            f.write('%.3f,%.1f\n' % (mhz, -80 if i in carriers else -100))
    js('chartWrapper.loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath(name)).toString()))
    pump(1.0)

load('soundcheck.csv', (120,))        # 503.0 MHz
js('changesDialog.open()'); pump(0.5)
assert js('changesDialog.rows.length') == 0 and 'two scans' in js('changesDialog.summary()')
load('show.csv', (280,))              # 507.0 MHz
pump(0.5)
rows = json.loads(js('JSON.stringify(changesDialog.rows)'))
assert [(r['appeared'], r['part']['mhz']) for r in rows] == [(True, 507.0), (False, 503.0)], rows
assert sorted(i.property('text') for i in items('changesKind')) == ['Appeared', 'Gone']
assert 'Compared 10.0 MHz' in js('changesDialog.summary()')
assert js('changesDialog.outcome.warnings.length') == 0
js('window.width = 1400'); js('window.height = 850'); pump(1.0)
win.grabWindow().save('/tmp/out/changes.png')
print('changes ok', flush=True)
'''


@pytest.mark.parametrize('body, word', [(WATCH, 'watch ok'), (CHANGES, 'changes ok')])
def test_in_the_window(tmpdir, body, word):
    tests = os.path.dirname(os.path.abspath(__file__))
    r = _child('import sys\nsys.path.insert(0, %r)\n' % tests + HEAD + body, tmpdir)
    assert r.returncode == 0 and word in r.stdout, (r.returncode, r.stdout[-2000:], r.stderr[-3000:])
