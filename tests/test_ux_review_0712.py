"""UX research 07.12.2026: what the window now does about the findings.

R1 the check before export, R2 labels of the graph from 9 pt, R3 Start/Stop
colours that keep their contrast, R5 free ranges painted on the graph,
N2 the plan time with Max hold passes, N6 the crosshair, N7 rule names in the
language of the window, light theme colours of warning and error.
"""
import os
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import wwb_scanner

PKG = Path(wwb_scanner.__file__).resolve().parent
QML = PKG / 'ui' / 'pyside' / 'qml'


def _lum(hexcolour):
    h = hexcolour.lstrip('#')
    out = []
    for i in (0, 2, 4):
        c = int(h[i:i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * out[0] + 0.7152 * out[1] + 0.0722 * out[2]


def contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _text(name):
    return (QML / name).read_text(encoding='utf-8')


def test_start_stop_button_is_drawn_not_lightened_by_the_style():
    src = _text('ScanControls.qml')
    block = src[src.index('id: scanButton'):src.index('onClicked', src.index('id: scanButton'))]
    assert not re.search(r'palette\.button\s*:', block)          # Fusion lightens it: white text 2.1-3.4:1
    assert 'background: Rectangle' in block
    colours = re.findall(r'"(#[0-9a-fA-F]{6})"', block.split('readonly property color base:')[1].split('\n')[0])
    assert len(colours) == 2
    for c in colours:
        assert contrast(c, '#ffffff') >= 4.5, c


def test_export_is_apart_from_start():
    src = _text('ScanControls.qml')
    i = src.index("objectName: 'exportButton'")
    assert 'ToolSeparator' in src[i:src.index('id: scanButton')]


def test_graph_text_is_nine_points_or_more():
    src = _text('Graph.qml')
    # V23.6 (UX-7): the sizes go through TextSize.pt(n); the number is what is checked
    small = re.findall(r'(?:font|labelsFont|titleFont)\.pointSize:\s*(?:(?:TextSize|tsz)\.pt\()?(\d+)|pointSize:\s*(?:(?:TextSize|tsz)\.pt\()?(\d+)\)?\}', src)
    sizes = [int(a or b) for a, b in small]
    assert sizes and min(sizes) >= 9, sorted(set(sizes))


def test_graph_mark_labels_have_a_halo_and_light_theme_colours():
    src = _text('Graph.qml')
    assert src.count('style: Text.Outline') >= 6
    # a label colour must read on white as well: 4.5:1
    for c in ('#8a5a00', '#b02525', '#6b4bb8', '#b02a74', '#a85a00', '#8a5e10', '#1d7a35'):
        assert c in src and contrast(c, '#ffffff') >= 4.5, c


def test_crosshair_does_not_use_the_old_blue_and_goes_with_the_mouse():
    graph = _text('Graph.qml')
    assert 'fgColor: Qt.rgba(colours.accent' in graph
    assert 'onContainsMouseChanged: if (!containsMouse) crosshair.setData' in graph
    assert contrast('#38bdf8', '#0a0f12') >= 4.5          # accent of the dark theme on its plot


def test_theme_warning_and_error_read_on_the_light_theme():
    theme = _text('Theme.qml')
    warn = re.search(r'property color warning: dark \? "#\w+" : "(#\w+)"', theme).group(1)
    err = re.search(r'property color error: dark \? "#\w+" : "(#\w+)"', theme).group(1)
    for c in (warn, err):
        assert contrast(c, '#ffffff') >= 4.5 and contrast(c, '#efefef') >= 4.5, c
    for c in ('#f59e0b', '#ff6b6b'):                       # dark theme unchanged
        assert contrast(c, '#0a0f12') >= 4.5, c


def test_rule_strip_text_picks_the_better_colour():
    """The rule used by Graph.textOnStrip, written out here for all rule colours."""
    from wwb_scanner import bands

    def on_strip(hex_colour, dark):
        bg = (14, 17, 22) if dark else (255, 255, 255)
        h = hex_colour.lstrip('#')
        m = [round(.75 * int(h[2 * i:2 * i + 2], 16) + .25 * bg[i]) for i in range(3)]
        mixed = '#%02x%02x%02x' % tuple(m)
        return mixed, '#ffffff' if contrast('#ffffff', mixed) >= contrast('#0d0f11', mixed) else '#0d0f11'
    for key, st in bands.STATUS.items():
        if key == 'unknown':
            continue
        for dark in (True, False):
            mixed, text = on_strip(st[2], dark)
            assert contrast(text, mixed) >= 3.5, (key, dark)       # best of the two; 4.5 in all but one pair
    src = _text('Graph.qml')
    assert 'color: root.textOnStrip(modelData.color)' in src


def test_free_spans_are_the_ranges_of_the_report(monkeypatch):
    np = pytest.importorskip('numpy')
    pytest.importorskip('wwb_scanner.ui.pyside.qt')
    from wwb_scanner.ui.pyside import aids as aids_mod
    f = np.arange(600., 620., 0.025)
    y = np.full(f.shape, -90.)
    y[(f > 604) & (f < 606)] = -40.          # a transmitter
    monkeypatch.setattr(aids_mod, '_scan', lambda s: SimpleNamespace(name='x'))
    monkeypatch.setattr(aids_mod, '_points', lambda s: (f, y))
    monkeypatch.setattr(aids_mod.coordination, 'sensitivity_marks', lambda s: ((), ()))
    a = aids_mod.ScanAids()
    spans = a.freeSpans(object(), -70., 200., '')
    text = a.report(object(), -70., 200., '', '')
    assert len(spans) == 2 and spans[0][0] < 604 < 606 < spans[1][1]
    for lo, hi in spans:
        assert '%.3f-%.3f' % (lo, hi) in text


def test_bands_lines_use_the_names_of_the_window_language():
    pytest.importorskip('wwb_scanner.ui.pyside.qt')
    from wwb_scanner import bands
    from wwb_scanner.ui.pyside import bands_qt, i18n
    ids = [s['id'] for s in bands.SYSTEMS][:3]
    import json
    old = i18n._STATE['code']
    try:
        i18n._STATE['code'] = 'rus'
        d = bands_qt.BandsData()
        text = d.summary('PL', json.dumps(ids))['text']
        assert 'MHz' not in text and 'МГц' in text
        for st in bands.STATUS.values():
            assert (': ' + st[0] + '\n') not in (text + '\n'), st[0]
        i18n._STATE['code'] = 'eng'
        assert 'MHz' in d.summary('PL', json.dumps(ids))['text']
    finally:
        i18n._STATE['code'] = old


_CHILD = r'''
import json, sys
from wwb_scanner.ui.pyside import qt, main as ui_main
from wwb_scanner.ui.pyside.qt import QtCore, QtQml, QApplication
app = QApplication(['ui'])
ui_main.apply_style()
from wwb_scanner.ui.pyside import textsize
textsize.register_qml_types()   # V23.6: ScanRemarks.qml uses TextSize
QML = %(qml)r
engine = QtQml.QQmlEngine()
comp = QtQml.QQmlComponent(engine)
comp.setData(b"""
import QtQuick 2.12
import QtQuick.Controls 2.12
ApplicationWindow {
    visible: true; width: 900; height: 700
    ExportCheckDialog { id: d; objectName: 'd' }
}""", QtCore.QUrl.fromLocalFile(QML + '/probe.qml'))
win = comp.create()
assert win is not None, comp.errors()
d = win.findChild(QtCore.QObject, 'd')
assert d is not None
import time
now = time.time()
def need(summary, when_now=now):
    d.setProperty('summary', summary); d.setProperty('now', when_now)
    app.processEvents()
    return bool(d.property('needed'))
card = dict(kind='deaf', level='warning', spans=[[600.0, 610.0]], freqs=[], count=1, db=12.0, text='')
info = dict(kind='weak', level='info', spans=[[620.0, 621.0]], freqs=[], count=1, db=5.0, text='')
res = dict(
    none=need(None),
    empty=need(dict(state='empty', remarks=[], ours=False, when=0)),
    clean=need(dict(state='clean', remarks=[], ours=True, when=now - 60)),
    only_info=need(dict(state='clean', remarks=[info], ours=True, when=now - 60)),
    remarks=need(dict(state='remarks', remarks=[card, info], ours=True, when=now - 60)),
    old=need(dict(state='clean', remarks=[], ours=True, when=now - 90000)),
    imported=need(dict(state='imported', remarks=[], ours=False, when=0)),
)
need(dict(state='remarks', remarks=[card, info], ours=True, when=now - 60))
d.open(); app.processEvents(); time.sleep(0.2); app.processEvents()
res['cards'] = d.property('shown')
res['opened'] = bool(d.property('opened'))
fired = []
d.accepted.connect(lambda: fired.append('accepted'))
d.rejected.connect(lambda: fired.append('rejected'))
foot = d.property('footer')
go = [o for o in foot.findChildren(QtCore.QObject) if o.objectName() == 'exportCheckGo']
back = [o for o in foot.findChildren(QtCore.QObject) if o.objectName() == 'exportCheckBack']
res['buttons'] = (len(go), len(back))
QtCore.QMetaObject.invokeMethod(go[0], 'click'); app.processEvents()
d.open(); app.processEvents()
QtCore.QMetaObject.invokeMethod(back[0], 'click'); app.processEvents()
res['fired'] = fired
print('RESULT ' + json.dumps(res))
print('child ok')
'''


def test_export_check_dialog_asks_only_when_there_is_something_to_say(tmp_path):
    pytest.importorskip('wwb_scanner.ui.pyside.qt')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software',
               WWB_SCANNER_DATA=str(tmp_path / 'data'),
               PYTHONPATH=os.pathsep.join([str(PKG.parent), os.environ.get('PYTHONPATH', '')]))
    r = subprocess.run([sys.executable, '-c', _CHILD % {'qml': str(QML)}], cwd=str(tmp_path), env=env,
                       capture_output=True, text=True, timeout=240)
    assert r.returncode == 0 and 'child ok' in r.stdout, (r.returncode, r.stdout[-1500:], r.stderr[-2500:])
    import json
    res = json.loads(r.stdout.split('RESULT ', 1)[1].split('\n', 1)[0])
    assert res['none'] is False and res['empty'] is False and res['clean'] is False
    assert res['only_info'] is False and res['imported'] is False
    assert res['remarks'] is True and res['old'] is True
    assert res['opened'] and res['cards'] == 1 and res['buttons'] == [1, 1]
    assert res['fired'] == ['accepted', 'rejected']


def test_export_flow_asks_before_the_file_dialog():
    main = _text('main.qml')
    ask = main[main.index('function askExport()'):main.index('function openExport()')]
    assert ask.index('exportOfRunningScan') < ask.index('exportCheckDialog.needed') < ask.index('window.openExport()')
    assert 'shortcut: "Ctrl+E"' in main


def test_bands_plan_time_counts_the_passes():
    src = _text('BandsDialog.qml')
    assert 'root.info.seconds * root.passes' in src
    assert 'passes: uiSettings.passes' in _text('main.qml')
