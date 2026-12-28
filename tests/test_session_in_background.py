"""Audit P-1: the window does not stand while a session is written or opened (a slow disk: fsync of 200 ms)."""
from test_v2215_window import _child, _WINDOW

_SLOW = _WINDOW + r'''
import numpy as np
from wwb_scanner import session
from wwb_scanner.utils import dbstore

def win_js(code):
    expr = QtQml.QQmlExpression(engine.rootContext(), win, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value.toVariant() if hasattr(value, 'toVariant') else value

def shown():
    return js('spectrumGraphs.filter(function(g){ return g }).length')

def until(cond, seconds=30):
    end = time.time() + seconds
    while not cond():
        assert time.time() < end, 'timeout'
        pump(0.05)

for n in range(3):
    with open('scan%d.csv' % n, 'w') as f:
        f.write(''.join('%.3f,-90\n' % (470 + 30 * n + 0.025 * i) for i in range(200)))
    js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('scan%d.csv' % n)).toString()))
    pump(0.8)
assert shown() == 3

real = os.fsync
def slow(fd):
    time.sleep(0.2)
    return real(fd)
os.fsync = slow

files = named('sessionFiles')[0]
target = os.path.abspath('Hall.wwbsession')
url = QtCore.QUrl.fromLocalFile(target).toString()
t = time.time()
win_js('saveSessionInBackground(%s, "Hall", "notes")' % json.dumps(url))
assert time.time() - t < 0.5, time.time() - t
assert files.property('busy') and named('sessionBusy')[0].property('visible')
assert not win.close()                              # not while the file is being written
until(lambda: not files.property('busy'))
pump(0.3)
assert not named('sessionBusy')[0].property('visible')
assert len(session.info(target)['scans']) == 3
assert shown() == 3

for i in range(3):
    js('removeSpectrum(spectrumGraphs.filter(function(g){ return g })[0])')
    pump(0.3)
t = time.time()
win_js('openSessionInBackground(%s)' % json.dumps(url))
assert time.time() - t < 0.5, time.time() - t
assert files.property('busy')
until(lambda: not files.property('busy') and shown() == 3)
assert len(dbstore.db_store.get_all_scans()) == 6
assert named('sessionVenue')[0].property('text') == 'Hall'

open('bad.wwbsession', 'w').write('not a zip')
win_js('openSessionInBackground(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('bad.wwbsession')).toString()))
until(lambda: not files.property('busy'))
pump(0.3)
assert shown() == 3 and named('errorText') and 'not a session' in named('errorText')[0].property('text')
print('child ok', flush=True)
'''


def test_the_window_answers_while_a_session_is_saved_and_opened(tmpdir):
    _child(_SLOW, tmpdir)
