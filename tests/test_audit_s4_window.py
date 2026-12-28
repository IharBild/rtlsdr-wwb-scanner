"""Audit of 27.12.2026, S4 (W-13, W-14): the window from the keyboard, names for a screen reader, contrast on the
light theme, and the export of a scan that is hidden on the graph."""
from test_window_scan_aids import _WINDOW_AIDS
from test_v2214_window import _child

HEAD = _WINDOW_AIDS[:_WINDOW_AIDS.index('assert not items')]

BODY = r'''
from wwb_scanner.ui.pyside.qt import QtGui
QtGui.QAccessible.setActive(True)

def key(k, mods=QtCore.Qt.NoModifier):
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtCore.QCoreApplication.sendEvent(win, QtGui.QKeyEvent(kind, k, mods, '\t' if k == QtCore.Qt.Key_Tab else ''))
    pump(0.05)

def acc(item):
    face = QtGui.QAccessible.queryAccessibleInterface(item)
    return face.text(QtGui.QAccessible.Name) if face else ''

def walk(item=None, out=None):
    out = [] if out is None else out
    item = win.contentItem() if item is None else item
    if item.isVisible():
        out.append(item)
        for child in item.childItems():
            walk(child, out)
    return out

def chain(n):
    seen = []
    for _ in range(n):
        key(QtCore.Qt.Key_Tab)
        item = win.activeFocusItem()
        names, p = [], item
        while p is not None:
            names.append(p.objectName())
            p = p.parentItem()
        seen.append((item, names))
    return seen

win.requestActivate(); pump(0.3)

# the scan card is reached with Tab
print('card', any(names[0] == 'scanCard' for _, names in chain(60)), flush=True)

def nameless(dialog):
    js(dialog + '.open()'); pump(0.8)
    out = sorted({item.metaObject().className().split('_')[0] for item, _ in chain(40) if not acc(item)})
    js(dialog + '.close()'); pump(0.5)
    return out

print('nameless free', nameless('freeDialog'), flush=True)
print('nameless settings', nameless('scanControlsDialog'), flush=True)
js('bandsDialog.open()'); pump(1.0)
boxes = [i for i in walk() if i.metaObject().className().startswith('BoxCheck')]
print('bands boxes', bool(boxes), [acc(i) for i in boxes if not acc(i)][:3], flush=True)
js('bandsDialog.close()'); pump(0.5)

# Tab leaves the list of own frequencies and writes nothing into it
js('ownDialog.open()'); pump(0.8)
area = [i for i in walk() if i.objectName() == 'ownText'][0]
area.forceActiveFocus(); pump(0.2)
before = area.property('text')
key(QtCore.Qt.Key_Tab)
print('tab', area.property('text') == before, win.activeFocusItem() != area, flush=True)
key(QtCore.Qt.Key_Backtab, QtCore.Qt.ShiftModifier)
print('backtab', area.property('text') == before, win.activeFocusItem() == area, flush=True)
js('ownDialog.close()'); pump(0.5)

# contrast on the light theme: 4.5:1 at least
js('uiSettings.darkWindow = false'); js('themeSelect.darkWindow = false'); pump(0.6)

def lum(c):
    v = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in (c.redF(), c.greenF(), c.blueF())]
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]

def low(start, skip=()):
    bg = QtGui.QColor('#f5faff')
    out = []
    for i in walk():
        text = str(i.property('text') or '') if i.inherits('QQuickText') else ''
        if text and text.startswith(start) and i not in skip and i.property('color') is not None:
            a, b = sorted((lum(i.property('color')), lum(bg)), reverse=True)
            if (a + .05) / (b + .05) < 4.5:
                out.append((text[:30], round((a + .05) / (b + .05), 1)))
    return out

def shown(start):
    return any(i.inherits('QQuickText') and str(i.property('text') or '').startswith(start) for i in walk())

js('ownDialog.open()'); pump(0.8)
area = [i for i in walk() if i.objectName() == 'ownText'][0]
area.setProperty('text', '505.0 A\nrubbish'); pump(0.4)
print('contrast own', shown('Not understood'), low('Not understood'), flush=True)
js('ownDialog.close()'); pump(0.5)
before = walk()
js('peakDialog.open()'); pump(0.8)
print('contrast peaks', len(walk()) > len(before), low('', before), flush=True)
js('peakDialog.close()'); pump(0.5)

# a scan hidden on the graph: the export says so
def note():
    n = win.findChild(QtCore.QObject, 'exportHiddenNote')
    return bool(n.property('visible')) if n else None

js('openExport()'); pump(0.6)
print('hidden shown-scan', note(), flush=True)
js('exportFormatDialog.close()'); pump(0.4)
js('chartWrapper.activeSpectrum.graphVisible = false'); pump(0.3)
js('openExport()'); pump(0.6)
print('hidden hidden-scan', note(), flush=True)
print('END', flush=True)
'''

EXPECT = """card True
nameless free []
nameless settings []
bands boxes True []
tab True True
backtab True True
contrast own True []
contrast peaks True []
hidden shown-scan False
hidden hidden-scan True
END"""

_WORDS = ('card', 'nameless', 'bands', 'tab', 'backtab', 'contrast', 'hidden', 'END')


def test_keyboard_names_contrast_and_hidden_export(tmpdir):
    r = _child(HEAD + BODY, tmpdir)
    got = [l for l in r.stdout.splitlines() if l.split(' ')[0] in _WORDS]
    assert got == EXPECT.splitlines(), (got, r.stderr[-3000:])
