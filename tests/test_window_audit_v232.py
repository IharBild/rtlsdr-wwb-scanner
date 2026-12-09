"""Design audit of V23.2 (09.12.2026): what the window must keep true."""
import os
import re
import subprocess
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QML = os.path.join(ROOT, 'wwb_scanner', 'ui', 'pyside', 'qml')


def _text(name):
    with open(os.path.join(QML, name), encoding='utf-8') as f:
        return f.read()


def _lum(c):
    v = [int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    v = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def contrast(a, b):
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def test_text_on_every_rule_colour_reads():
    from wwb_scanner import bands
    for status in bands.STATUS.values():
        colour = status[2]
        assert max(contrast('#ffffff', colour), contrast('#000000', colour)) >= 4.5, colour
    # the badge picks the better of the two instead of white always
    assert 'colours.onColour(' in _text('BandsDialog.qml')
    assert 'function onColour(' in _text('Theme.qml')


def test_outlines_and_resolution_note_can_be_seen():
    theme = _text('Theme.qml')
    for panel, name in (('#161b22', 'dark'), ('#efefef', 'light')):
        m = re.search(r'color outline: dark \? "(#\w{6})" : "(#\w{6})"', theme)
        assert m, 'no outline token'
        assert contrast(m.group(1 if name == 'dark' else 2), panel) >= 3, name
    assert 'colours.outline' in _text('InfoTip.qml')
    assert 'colours.outline' in _text('BoxCheck.qml')
    assert 'colours.outline' in _text('XScrollBar.qml')
    dialog = _text('ScanControlsDialog.qml')
    assert "'#008000'" not in dialog and "'#800000'" not in dialog


def test_scan_settings_are_a_modal_form_with_check_boxes():
    dialog = _text('ScanControlsDialog.qml')
    assert not re.search(r'^\s*Switch\s*\{', dialog, re.M)
    assert 'closePolicy: Popup.CloseOnEscape' in dialog
    assert re.search(r'^    modal: true', dialog, re.M)


def test_symbol_buttons_have_names_for_screen_readers():
    for name in ('ScanControls.qml', 'ChartSelectDelegate.qml', 'GraphHViewControls.qml'):
        assert 'Accessible.name' in _text(name), name


def test_peak_near_the_cursor_beats_the_nearest_point():
    from wwb_scanner.ui.pyside import graph
    data = np.zeros(7, dtype=graph.GRAPH_DTYPE)
    data['x'] = [500.0, 500.1, 500.2, 500.3, 500.4, 500.5, 500.6]
    data['y'] = [-100, -99, -70, -98, -97, -60, -99]
    # the window holds the carrier at 500.2, not the stronger one outside it
    assert graph.peak_near(data, 500.27, 0.1) == 2
    # nothing inside the window: the nearest point
    assert graph.peak_near(data, 500.04, 0.001) == 0
    assert graph.peak_near(data[:0], 500.0, 1.0) is None


WINDOW = r'''
import os, sys
sys.path.insert(0, os.path.join(ROOT, 'tools'))
os.environ['QT_QUICK_BACKEND'] = 'software'
import qa_ui
from wwb_scanner.ui.pyside import qt
from wwb_scanner.ui.pyside.qt import QtCore, QtQml, QApplication
from wwb_scanner.ui.pyside import main as ui_main

app = QApplication(sys.argv[:1])
app.setOrganizationName('wwb-audit-test'); app.setApplicationName('wwb_scanner')
ui_main.setup_settings('wwb-audit-test', 'wwb_scanner')
getattr(ui_main, 'apply_style', lambda: None)()
d = qa_ui.portable_qml_copy()
engine = QtQml.QQmlApplicationEngine()
engine.setBaseUrl(str(d)); engine.addImportPath(str(d)); engine.addImportPath(qt.compat_qml_dir(d))
ui_main.register_qml_types(); engine.load(str(d / 'main.qml'))
win = engine.rootObjects()[0]
pump = lambda s: qa_ui.pump(app, s)
named = lambda n: win.findChildren(QtCore.QObject, n)
win.setWidth(1400); win.setHeight(800); win.show(); pump(1.0)

# an empty window says what to do
hint = named('emptyHint')[0]
assert hint.property('visible') and hint.property('text')

graph = [o for o in win.findChildren(QtCore.QObject)
         if o.metaObject().indexOfSignal('loadFromFile(QUrl)') >= 0][0]
path = os.path.join(str(d), 'audit.csv')
with open(path, 'w') as f:
    for i in range(2001):
        mhz = 470 + i * 0.1
        f.write('%.3f, %.1f\n' % (mhz, -70 if 500 <= mhz < 508 else -100))
graph.loadFromFile.emit(QtCore.QUrl.fromLocalFile(path))
pump(3.0)
assert not hint.property('visible')

# neither the channel numbers nor the rule strip may cover a point
axis = graph.property('levelAxis')
lo, hi = axis.property('min'), axis.property('max')
plot = named('crosshairArea')[0].property('height')
below = (-100 - lo) / (hi - lo) * plot
above = (hi - -70) / (hi - lo) * plot
assert below >= 26 and above >= 18, (below, above, plot)
# a smaller window: the room stays
win.setHeight(600); pump(1.5)
lo, hi = axis.property('min'), axis.property('max')
plot = named('crosshairArea')[0].property('height')
assert (-100 - lo) / (hi - lo) * plot >= 26 and (hi - -70) / (hi - lo) * plot >= 18, (lo, hi, plot)

# a narrow window: the tools that left the bar are one button away
more = named('moreButton')[0]
win.setWidth(1700); pump(0.8)
assert not more.property('visible')
win.setWidth(900); pump(0.8)
assert not named('exportButton')[0].property('visible') and more.property('visible')
x = more.mapToScene(QtCore.QPointF(0, 0)).x()
assert x + more.property('width') <= win.width(), (x, win.width())
print('OK')
'''


def test_window_keeps_data_clear_and_tools_reachable(tmp_path):
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', HOME=str(tmp_path),
               XDG_CONFIG_HOME=str(tmp_path / 'cfg'),
               PYTHONPATH=ROOT + os.pathsep + os.environ.get('PYTHONPATH', ''))
    run = subprocess.run([sys.executable, '-c', 'ROOT = %r\n' % ROOT + WINDOW],
                         env=env, capture_output=True, text=True, timeout=240)
    assert run.returncode == 0 and 'OK' in run.stdout, run.stderr[-3000:]
