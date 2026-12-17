"""Stitch mockups, stage 3: a stopped scan shows what it did not measure (a neutral hatch
over the unmeasured part, never red like "Not allowed") and how much of the range it measured."""
import os

from test_v2215_window import _child
from test_window_stage2_verdict import _LIVE

_CODE = _LIVE.replace("print('child ok', flush=True)", "") + r'''
def drawn(name):
    return [i for i in below(win.contentItem()) if i.objectName() == name] or named(name)

def hatched():
    return [i for i in drawn('unmeasuredHatch') if i.property('visible')]

def share_text():
    items = [i for i in drawn('verdictShare') if i.property('visible')]
    return items[0].property('text') if items else ''

button = named('scanButton')[0]
def running():
    return button.property('text') == 'Stop'
def finish():
    end = time.time() + 120
    while running() and time.time() < end:
        pump(0.2)
    assert not running()
    pump(1.5)

cfg('config.startFreq = 470'); cfg('config.endFreq = 480')
button.clicked.emit()
pump(0.3)
finish()
assert js('scanSummary.state') in ('clean', 'remarks')
assert not hatched() and share_text() == ''           # a whole scan: nothing hatched, no share

cfg('config.startFreq = 470'); cfg('config.endFreq = 1700')
# the fake dongle reads a tile in 20 ms, as a real one does: without that a slow computer (CI) had read
# 16-21 % before this script could press Stop, and the limit of 15 % below failed
qa_ui.UIFakeRtlSdr.extra_kw = {'read_delay': 0.02}
button.clicked.emit()
end = time.time() + 60
# the line has one point per pixel of the plot (about 800 here), not up to 15 000: 50 points = about 6 % read
while js('activeSpectrum.series.count') < 50 and time.time() < end:
    pump(0.1)
pump(0.3)
button.clicked.emit()
finish()
assert js('scanSummary.state') == 'gaps'
assert hatched(), 'the part that was not measured has no hatch'
span = js('scanSummary.remarks[0].spans[0]')
assert span[1] > 1690, span
text = share_text()
assert text.endswith('% of the range measured'), text
share = int(text.split('%')[0])
assert 0 <= share <= 15, text                          # about 7 % of 470-1700 was read
assert abs(js('scanSummary.share') * 100 - share) < 1.5

print('child ok', flush=True)
'''


def test_stopped_scan_shows_the_unmeasured_part(tmpdir):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    paths = 'import sys\nTOOLS = %r\nTESTS = %r\n' % (os.path.join(root, 'tools'), os.path.join(root, 'tests'))
    _child(paths + _CODE, tmpdir)
