"""Stitch mockups, stage 7: the layout of the mockups: the top bar with the name and the receiver chip, the
buttons of the view in the corner of the plot, the Scans column 304 px wide to the full height, the key hints."""
from test_v2215_window import _child, _WINDOW

_CODE = _WINDOW + r'''
win.setWidth(1600); win.setHeight(900); pump(0.8)
def box(o):
    p = o.mapToScene(QtCore.QPointF(0, 0)); return p.x(), p.y(), o.property('width'), o.property('height')

chip = named('receiverChip')[0]
cx, cy, cw, ch = box(chip)
assert cy < 40 and cx + cw > 1400, (cx, cy, cw)             # at the right end of the top bar, not in the status bar
panel = named('sidePanel')[0]
px, py, pw, ph = box(panel)
assert round(pw) == 304, pw
toolbar = named('scanControls')[0]
assert py <= box(toolbar)[1] + box(toolbar)[3] + 1, (py, box(toolbar))       # the column starts under the tool bar
assert py + ph > 850, (py, ph)                                              # and goes down to the status bar
pill = named('zoomPill')[0]
zx, zy, zw, zh = box(pill)
assert zx + zw <= px - 16 and zy < 250, (zx, zy, zw)
hints = named('keyHints')[0]
assert 'F5' in hints.property('text') and box(hints)[1] > 850
frame = named('plotFrame')[0]
assert round(frame.property('radius')) == 8
win.setWidth(1100); pump(0.6)
assert round(named('sidePanel')[0].property('width')) == 256
print('child ok', flush=True)
'''


def test_the_layout_of_the_mockups(tmpdir):
    _child(_CODE, tmpdir)
