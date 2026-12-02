"""V23.1: File > Save session / Open session in the window.

Owner's decision (02.12.2026): a session holds all scans that are on the graph
now; a scan that is not in the history yet (a file that was imported) is put
there first. Opening adds the scans of the file to the history as new scans
and shows them on the graph."""
import os

import pytest

from tests.test_v2215_window import _WINDOW, _child

_SESSION = _WINDOW + r'''
import numpy as np
from wwb_scanner import session
from wwb_scanner.utils import dbstore

def win_js(code):
    expr = QtQml.QQmlExpression(engine.rootContext(), win, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value.toVariant() if hasattr(value, 'toVariant') else value     # a JS object

def shown():
    return js('spectrumGraphs.filter(function(g){ return g }).length')

for n, lo in enumerate((470, 600)):
    with open('scan%d.csv' % n, 'w') as f:
        f.write(''.join('%.3f,%.1f\n' % (lo + 0.025 * i, -60 - i % 7) for i in range(200)))
    js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('scan%d.csv' % n)).toString()))
    pump(0.8)
assert shown() == 2, shown()
assert dbstore.db_store.get_all_scans() == {}              # imported files are not in the history

target = os.path.abspath('Hall.wwbsession')
url = QtCore.QUrl.fromLocalFile(target).toString()
res = win_js('saveSessionTo(%s, "Hall Torwar", "soundcheck 15:00")' % json.dumps(url))
assert res['ok'], res
card = session.info(target)
assert card['venue'] == 'Hall Torwar' and card['notes'] == 'soundcheck 15:00'
assert len(card['scans']) == 2
assert len(dbstore.db_store.get_all_scans()) == 2          # they were put into the history first

# the second save of the same graph adds nothing to the history
assert win_js('saveSessionTo(%s, "Hall Torwar", "")' % json.dumps(url))['ok']
assert len(dbstore.db_store.get_all_scans()) == 2

# empty the graph, then open the session
for i in range(2):
    js('removeSpectrum(spectrumGraphs.filter(function(g){ return g })[0])')
    pump(0.3)
assert shown() == 0
res = win_js('openSessionFrom(%s)' % json.dumps(url))
pump(1.0)
assert res['ok'] and res['venue'] == 'Hall Torwar' and len(res['eids']) == 2, res
assert shown() == 2, shown()
assert active_series_points() > 0
assert len(dbstore.db_store.get_all_scans()) == 4          # opened as new scans

# no scans on the graph / a file that is not a session: a reason, nothing changes
for i in range(2):
    js('removeSpectrum(spectrumGraphs.filter(function(g){ return g })[0])')
    pump(0.3)
res = win_js('saveSessionTo(%s, "x", "")' % json.dumps(url))
assert not res['ok'] and 'no scans' in res['text'], res
open('bad.wwbsession', 'w').write('not a zip')
bad = QtCore.QUrl.fromLocalFile(os.path.abspath('bad.wwbsession')).toString()
res = win_js('openSessionFrom(%s)' % json.dumps(bad))
assert not res['ok'] and 'not a session' in res['text'], res
assert shown() == 0 and len(dbstore.db_store.get_all_scans()) == 4
print('child ok', flush=True)
'''


def test_session_menu_saves_the_graph_and_opens_it_again(tmpdir):
    _child(_SESSION, tmpdir)
