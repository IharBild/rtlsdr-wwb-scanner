"""16.12.2026, stage 10 of the Stitch mockups: the running scan (words over a thin line as wide as the frame
of the plot, the pass in the place of Max hold, the card of the scan that is being taken) and the Scans
column (legend on top, the number of scans, cards 50 high with the range and the date)."""
from test_v2215_window import _child, _WINDOW

_CODE = _WINDOW + r'''
win.setWidth(1920); win.setHeight(1080); pump(0.8)
def box(o):
    p = o.mapToScene(QtCore.QPointF(0, 0)); return round(p.x()), round(p.y()), round(o.property('width')), round(o.property('height'))
def drawn(name):
    return [i for i in below(win.contentItem()) if i.objectName() == name]

for name, top in (('a.csv', -90), ('b.csv', -80)):
    with open(name, 'w') as f:
        f.write(''.join('%.3f,%.1f\n' % (470 + 0.025 * i, top - i % 7) for i in range(400)))
    js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath(name)).toString()))
    pump(1.5)

panel = box(named('sidePanel')[0])
leg = named('scanLegend')[0]
assert leg.isVisible()
lx, ly, lw, lh = box(leg)
title = box(drawn('scanListTitle')[0])
assert lx > panel[0] and ly + lh <= title[1], (leg, title)          # the legend stands over the title
count = drawn('scanListCount')[0]
assert count.isVisible() and '2' in count.property('text')
assert box(count)[0] > title[0] + 100 and abs(box(count)[1] - title[1]) <= 6

cards = drawn('scanCard')
assert len(cards) == 2
assert {box(c)[3] for c in cards} == {50}, [box(c) for c in cards]
for c in cards:
    meta = [i for i in below(c) if i.objectName() == 'scanCardMeta'][0]
    assert meta.property('text').startswith('470'), meta.property('text')
    assert '480' in meta.property('text'), meta.property('text')
    assert not [i for i in below(c) if i.objectName() == 'scanCardLive'][0].isVisible()

# one scan: no legend
assert named('scanLegend')[0].property('wanted') is True

# a running scan
controls = named('scanControls')[0]
controls.setProperty('scanRunning', True)
graph.setProperty('scanProgress', 0.42)
pump(0.8)
row = named('scanProgressRow')[0]
assert row.isVisible()
frame = box(named('plotFrame')[0])
bar = box(named('scanProgressLine')[0])
assert bar[3] == 6, bar
assert abs(bar[0] - frame[0]) <= 1 and abs(bar[2] - frame[2]) <= 1, (bar, frame)
words = named('scanProgressText')[0]
assert '42' in words.property('text')
assert box(words)[1] + box(words)[3] <= bar[1], (box(words), bar)
assert bar[1] + bar[3] <= frame[1]
mh = named('maxHoldButton')[0]
assert mh.property('text') == 'Pass 1 of 1', mh.property('text')
for name in ('startFreqField', 'endFreqField'):
    assert not named(name)[0].property('enabled'), name
assert named('receiverChip')[0].property('busy') is True
controls.setProperty('scanRunning', False)
pump(0.6)
assert named('startFreqField')[0].property('enabled')
assert '▾' in mh.property('text')
assert named('receiverChip')[0].property('busy') is False
print('child ok', flush=True)
'''


def test_the_running_scan_and_the_scans_column(tmpdir):
    _child(_CODE, tmpdir)
