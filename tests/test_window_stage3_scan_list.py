"""Redesign stage 3: the scan list has a title, every scan has a bar of its
graph colour, a labelled show box and a menu with Colour, Rename, Delete."""
from test_v2215_window import _child, _WINDOW

_CODE = _WINDOW + r'''
def drawn(name):
    return [i for i in below(win.contentItem()) if i.objectName() == name] or named(name)

assert drawn('scanListTitle')[0].property('visible') and drawn('scanListEmpty')[0].property('visible')   # mockup F3: the column is named before the first scan
with open('a.csv', 'w') as f:
    f.write(''.join('%.3f,%.1f\n' % (470 + 0.025 * i, -90 - i % 7) for i in range(400)))
js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('a.csv')).toString()))
pump(1.5)
title = drawn('scanListTitle')[0]
assert title.property('visible') and title.property('text') == 'Scans'
# V23.6 (UX-14): no separate dot; the box of the card is the colour of the curve
bar = drawn('scanColorBar')[0]
assert bar.property('color').name() == js('activeSpectrum.drawColor').name()
assert len(drawn('scanColorBar')) == 1
box = drawn('scanShowBox')[0]
assert box.property('checked') and box.property('tip') == 'Show on the graph'
# the menu belongs to its row, which is only in the drawn tree
row = drawn('scanShowBox')[0].parentItem()
menu = row.findChild(QtCore.QObject, 'scanItemMenu')
assert menu is not None
texts = [str(i.property('text')) for i in menu.findChildren(QtCore.QObject)
         if i.metaObject().indexOfSignal('triggered()') >= 0 and i.property('text')]
assert [t for t in texts if t in ('Colour...', 'Rename...', 'Delete...')] == ['Colour...', 'Rename...', 'Delete...'], texts
print('child ok', flush=True)
'''


def test_stage3_scan_list(tmpdir):
    _child(_CODE, tmpdir)
