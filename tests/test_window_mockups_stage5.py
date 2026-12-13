"""Stitch mockups, stage 5: the threshold of Bands > Free ranges is a line above the graph that stays while
the scan is looked at (with the free width under it), until it is hidden; the TV channel of the cursor."""
from test_v2215_window import _child, _WINDOW

_CODE = _WINDOW + r'''
def drawn(name):
    return [i for i in below(win.contentItem()) if i.objectName() == name] or named(name)

def shown(name):
    return any(i.property('visible') for i in drawn(name))

def text_of(name):
    return [i.property('text') for i in drawn(name) if i.property('visible')]

with open('scan.csv', 'w') as f:
    for i in range(401):
        mhz = 500 + 0.025 * i
        f.write('%.3f,%.1f\n' % (mhz, -50 if abs(mhz - 505) < 0.01 else -100))
js('chartWrapper.loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('scan.csv')).toString()))
pump(1.2)

assert not shown('thresholdRow') and not shown('thresholdLine')
js('freeDialog.open()')
pump(0.8)
assert shown('thresholdRow') and shown('thresholdLine')
first = text_of('thresholdText')[0]
assert first.startswith('Threshold -90 dBFS/Hz') and 'free: ' in first and first.endswith(' MHz'), first
assert js('freeDialog.freeMhz') > 5

# closing the window does not take the threshold off the graph: it is looked at while the scan is checked
js('freeDialog.close()')
pump(0.5)
assert shown('thresholdRow') and shown('thresholdLine'), 'the threshold went with the window'
js('freeDialog.setThreshold(-60)')
pump(0.5)
assert text_of('thresholdText')[0].startswith('Threshold -60 dBFS/Hz'), text_of('thresholdText')
assert shown('thresholdTag') and text_of('thresholdTag') == ['-60'], (shown('thresholdTag'), text_of('thresholdTag'))

# the row edits and hides it
drawn('thresholdEdit')[0].clicked.emit()
pump(0.6)
assert js('freeDialog.opened')
js('freeDialog.close()')
pump(0.4)
drawn('thresholdHide')[0].clicked.emit()
pump(0.5)
assert not shown('thresholdRow') and not shown('thresholdLine')
assert not js('freeDialog.hasThreshold') and not js('freeDialog.pinned')

# the TV channel under the cursor follows the plan
assert js('chartWrapper.tvChannelAt(582.45)') == 35        # EU: 8 MHz channels from 470 MHz (ch 21)
assert js('chartWrapper.tvChannelAt(469.9)') == 0 and js('chartWrapper.tvChannelAt(862.0)') == 0
js('chartWrapper.tvPlan = "US"')
assert js('chartWrapper.tvChannelAt(582.45)') == 32        # US: 6 MHz channels from 470 MHz (ch 14)
js('chartWrapper.tvPlan = "off"')
assert js('chartWrapper.tvChannelAt(582.45)') == 0
print('child ok', flush=True)
'''


def test_the_threshold_stays_on_the_graph_and_the_tv_channel(tmpdir):
    _child(_CODE, tmpdir)
