"""Deep test of 27.12.2026: W-4 (the focus of the questions before an export is on the safe button) and
W-11 (the window does not close without a question while scans are in no session and no file)."""
from tests.test_v2215_window import _WINDOW, _child

_COMMON = _WINDOW + r'''
import numpy as np

def win_js(code, obj=None):
    obj = obj or win
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(obj) or engine.rootContext(), obj, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value.toVariant() if hasattr(value, 'toVariant') else value
'''

_FOCUS = _COMMON + r'''
for name, safe in (('exportCheckDialog', 'Back to the scan'), ('exportUnfinishedDialog', 'Wait')):
    dialog = named(name)[0]
    win_js('open()', dialog)
    pump(0.6)
    item = win.activeFocusItem()
    got = item.property('text') if item else None
    assert got == safe, (name, got)
    win_js('close()', dialog)
    pump(0.4)
print('child ok', flush=True)
'''

_CLOSE = _COMMON + r'''
from wwb_scanner.scan_objects import Spectrum
with open('scan.csv', 'w') as f:
    f.write(''.join('%.3f,%.1f\n' % (470 + 0.025 * i, -60 - i % 7) for i in range(200)))
js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('scan.csv')).toString()))
pump(0.8)
spectrum = js('activeSpectrum.spectrum')
asking = named('closeUnsavedDialog')[0]
spectrum.unsaved_to_file = True              # as after a scan made in the window
win.close()
pump(0.6)
assert win.isVisible() and asking.property('visible')
assert win.activeFocusItem().property('text') == 'Back'
win_js('reject()', asking)
pump(0.4)

# saved in a session: no question
url = QtCore.QUrl.fromLocalFile(os.path.abspath('s.wwbsession')).toString()
assert win_js('saveSessionTo(%s, "v", "")' % json.dumps(url))['ok']
assert spectrum.unsaved_to_file is False

# "Close without saving" closes
spectrum.unsaved_to_file = True
win.close()
pump(0.6)
win_js('closeWithoutSaving()')
pump(0.4)
assert not win.isVisible()
print('child ok', flush=True)
'''


def test_the_safe_button_has_the_focus_in_the_questions_before_an_export(tmpdir):
    _child(_FOCUS, tmpdir)


def test_the_window_asks_before_it_closes_with_scans_that_are_not_saved(tmpdir):
    _child(_CLOSE, tmpdir)
