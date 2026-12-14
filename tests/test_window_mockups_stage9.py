"""Stitch mockups, stage 9: the sizes of the main screen are the ones of the mockup (the mockup wins over
the 8 px grid): the top bar 35, the tool bar 53 with controls 26 high and Start 116 x 36, the receiver chip
26 high, the status bar 25 in one line, the frame of the plot 12 px above it with the scroll line inside."""
from test_v2215_window import _child, _WINDOW

_CODE = _WINDOW + r'''
win.setWidth(1600); win.setHeight(1280); pump(0.8)
def box(o):
    p = o.mapToScene(QtCore.QPointF(0, 0)); return round(p.x()), round(p.y()), round(o.property('width')), round(o.property('height'))
H = round(win.property('height'))

chip = named('receiverChip')[0]
x, y, w, h = box(chip)
assert h == 26 and 3 <= y <= 5 and x + w == 1588, (x, y, w, h)          # 12 px from the right edge
bar = named('scanControls')[0]
bx, by, bw, bh = box(bar)
assert by == 35 and bh == 53, (by, bh)                                  # under the top bar, 53 with the line
start = named('scanButton')[0]
sx, sy, sw, sh = box(start)
assert sh == 36 and sw >= 116 and sy - by in (8, 9), (sx, sy, sw, sh)
for name in ('bandsButton', 'ruleToggle', 'spurToggle', 'receiverButton', 'scanSettingsButton', 'exportButton', 'maxHoldButton'):
    b = box(named(name)[0])
    assert b[3] == 26 and b[1] - by in (13, 14), (name, b)                    # on one line, centred on Start
mh = box(named('maxHoldButton')[0])
assert abs(mh[0] + mh[2] - 1588) <= 1, mh                          # 12 px from the right edge
sy_ = box(named('statusLine')[0])
assert sy_[1] > H - 25 and sy_[1] + sy_[3] <= H, sy_                    # the status bar is one line of 25 px
frame = box(named('plotFrame')[0])
assert frame[0] == 12 and frame[1] + frame[3] == H - 25 - 12, (frame, H)
hv = box(named('graphViewControls')[0])
assert frame[1] < hv[1] and hv[1] + hv[3] <= frame[1] + frame[3], (frame, hv)    # the scroll line is inside the frame
side = box(named('sidePanel')[0])
assert side[0] == 1296 and side[1] == 88 and side[2] == 304, side
print('child ok', flush=True)
'''


def test_the_sizes_of_the_main_screen_are_the_ones_of_the_mockup(tmpdir):
    _child(_CODE, tmpdir)
