"""16.12.2026, the owner's list after the comparison with the Stitch mockups: no second name and version in
the menu bar (the title bar has them), Start is the last button of the tool bar with Max hold before it,
the threshold stands in the row of the verdict, the zoom buttons do not cover the TV channels, and in every
dialog Cancel stands left of the action."""
import os
import re

from test_v2215_window import _child, _WINDOW, PKG

_CODE = _WINDOW + r'''
win.setWidth(1920); win.setHeight(1080); pump(0.8)
def box(o):
    p = o.mapToScene(QtCore.QPointF(0, 0)); return round(p.x()), round(p.y()), round(o.property('width')), round(o.property('height'))

# the name and the version are in the title bar only
assert win.property('title').startswith('wwb_scanner')
texts = [str(i.property('text')) for i in below(win.property('menuBar')) if i.property('text') and i.isVisible()]
assert 'wwb_scanner' not in texts, texts
first = [i for i in below(win.property('menuBar')) if i.metaObject().className().startswith('MenuBarItem')]
assert min(box(i)[0] for i in first) <= 12, [box(i) for i in first]

# Export, Max hold, Start
ex, mh, st = box(named('exportButton')[0]), box(named('maxHoldButton')[0]), box(named('scanButton')[0])
assert ex[0] + ex[2] <= mh[0] and mh[0] + mh[2] <= st[0], (ex, mh, st)
assert abs(st[0] + st[2] - 1908) <= 1, st
assert mh[2] >= 123 and mh[3] == 26, mh
assert '▾' in named('maxHoldButton')[0].property('text')

# the threshold in the row of the verdict, where there is room
js("""(function() {
    scanSummary = {state: 'clean', remarks: [], when: 1, share: 1};
    showThreshold = true; thresholdLevel = -80; thresholdFreeMhz = 120;
})()""")
pump(0.6)
vd, th = named('scanVerdict')[0], named('thresholdRow')[0]
assert vd.isVisible() and th.isVisible()
vt = box(named('verdictText')[0]); tt = box(named('thresholdText')[0])
assert abs((vt[1] + vt[3] / 2) - (tt[1] + tt[3] / 2)) <= 2, (vt, tt)
assert tt[0] > vt[0] + vt[2], (vt, tt)
frame = box(named('plotFrame')[0])
assert frame[1] - box(vd)[1] <= 72 + 8, (frame, box(vd))     # the reserved band (72), no extra row for the threshold
when = box(named('verdictWhen')[0])
assert tt[0] > when[0] + when[2], (when, tt)
# a narrow window: the threshold takes a second row and nothing overlaps
win.setWidth(1000); pump(0.8)
vt = box(named('verdictText')[0]); tt = box(named('thresholdText')[0])
assert tt[1] >= vt[1] + vt[3], (vt, tt)
assert box(named('plotFrame')[0])[1] >= tt[1] + tt[3]
win.setWidth(1920); pump(0.8)

# the zoom buttons stand under the strip of the TV channels
ch = [o for o in win.findChildren(QtCore.QObject) if o.metaObject().className().startswith('UHFChannels')][0]
c = box(ch); z = box(named('zoomPill')[0])
assert ch.property('plan') == 'EU'
assert z[1] >= c[1] + c[3], (c, z)
assert z[1] - (c[1] + c[3]) <= 16, (c, z)
print('child ok', flush=True)
'''


def test_the_bars_of_the_main_screen(tmpdir):
    _child(_CODE, tmpdir)


_ORDER = _WINDOW + r'''
win.setWidth(1600); win.setHeight(1000); pump(0.8)
for dialog in ('device_config', 'scanControlsDialog', 'themeSelect', 'ownDialog', 'sessionSaveDialog'):
    js(dialog + '.open()'); pump(0.8)
    assert js('%s.standardButton(Dialog.Cancel).x < %s.standardButton(Dialog.Ok).x' % (dialog, dialog)) is True, dialog
    js(dialog + '.close()'); pump(0.5)
js('exportUnfinishedDialog.open()'); pump(0.8)
assert js('exportUnfinishedDialog.footer.itemAt(0).text') == 'Wait'
js('exportUnfinishedDialog.close()'); pump(0.3)
print('child ok', flush=True)
'''


def test_cancel_is_left_of_the_action_in_every_dialog(tmpdir):
    _child(_ORDER, tmpdir)


def test_no_dialog_keeps_the_order_of_the_system():
    qml = os.path.join(PKG, 'ui', 'pyside', 'qml')
    for name in os.listdir(qml):
        if not name.endswith('.qml') or name == 'ButtonBox.qml':
            continue
        src = open(os.path.join(qml, name), encoding='utf-8').read()
        assert 'DialogButtonBox {' not in src, name
        # every dialog with standard buttons brings the footer with the fixed order
        uses = len(re.findall(r'^\s*standardButtons: Dialog\.(?:Ok|Yes) \|', src, re.M))
        assert src.count('footer: ButtonBox') >= uses, name


def test_bands_has_close_left_of_scan():
    src = open(os.path.join(PKG, 'ui', 'pyside', 'qml', 'BandsDialog.qml'), encoding='utf-8').read()
    footer = src[src.index('footer: RowLayout'):]
    assert footer.index('qsTr("Close")') < footer.index("objectName: 'scanBandsButton'")
