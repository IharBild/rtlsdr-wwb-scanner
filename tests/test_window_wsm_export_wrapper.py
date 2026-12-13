"""Export to WSM from the window (found 13.12.2026): the wrapper of the scan must pass on every slot of
the data object that the export code calls. V23.2 forgot wsmGapSummary: the export to WSM failed with a
TypeError in QML, wrote no file and told the user nothing."""
import os  # noqa: F401  (used by the child code below)

from test_v2215_window import _child, _WINDOW


_WSM = _WINDOW + r'''
def load(name, rows):
    with open(name, 'w') as f:
        f.write(''.join('%.3f,%.1f\n' % (470 + 0.025 * i, -90 - i % 7) for i in rows))
    js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath(name)).toString()))
    pump(1.5)

def ev(obj, code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(obj), obj, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value

load('whole.csv', range(2000))
assert js('typeof activeSpectrum.wsmGapSummary') == 'function'
assert js('activeSpectrum.wsmGapSummary()') == ''

export = named('exportDialog')[0]
export.setProperty('graphData', js('activeSpectrum'))
url = QtCore.QUrl.fromLocalFile(os.path.abspath('wsm')).toString()
assert ev(export, 'doExport(%s, "Sennheiser WSM CSV (*.csv)")' % json.dumps(url)) is True
pump(1.0)
assert os.path.getsize('wsm.csv') > 100, 'the WSM export wrote no file'

# a scan with a gap: the window asks first, nothing is written before the answer
load('gap.csv', [i for i in range(2000) if not 800 <= i < 960])
assert js('activeSpectrum.wsmGapSummary()') != ''
export.setProperty('graphData', js('activeSpectrum'))
url = QtCore.QUrl.fromLocalFile(os.path.abspath('wsmgap')).toString()
assert ev(export, 'doExport(%s, "Sennheiser WSM CSV (*.csv)")' % json.dumps(url)) is True
pump(0.6)
assert named('wsmGapConfirm')[0].property('opened')
assert not os.path.exists('wsmgap.csv')
print('child ok', flush=True)
'''


def test_wsm_export_from_the_window_reaches_the_data_object(tmpdir):
    _child(_WSM, tmpdir)
