"""Redesign, stage 1: selected scan stands out, hidden spurs are not marked, one
Start/Stop button, the report stays after a click, tools on the toolbar."""
from test_v2215_window import _child, _WINDOW

_CODE = _WINDOW + r'''
def load(name, level):
    with open(name, 'w') as f:
        f.write(''.join('%.3f,%.1f\n' % (470 + 0.025 * i, level - i % 7) for i in range(400)))
    js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath(name)).toString()))
    pump(1.2)

load('a.csv', -90)
first = js('activeSpectrum.color.toString()')
load('b.csv', -80)
shown = "spectrumGraphs[0].series.color.toString() + ' ' + spectrumGraphs[1].series.color.toString()"
assert js(shown) == '#7d8794 #4cc9f0', js(shown)
# the colour stored with the scan is not touched
assert js('spectrumGraphs[0].color.toString()') == first
js('highlightSelected = false')
pump(0.3)
assert js(shown).split()[0] == first
js('highlightSelected = true')

# only the lines still in the data are marked while the switch is off
js('activeSpectrum = ({spursCleaned: true, spurMarks: [{f: 480, db: 0, kept: false}, {f: 490, db: 12, kept: true}]})')
marked = "spurMarkModel().map(function(m) { return m.f }).join(' ')"
assert js(marked) == '490', js(marked)
js('showHiddenSpurs = true')
assert js(marked) == '480 490', js(marked)

button = named('scanButton')[0]
assert button.property('text') == 'Start' and not named('scanStopBtn')
win.setWidth(1400)
pump(0.5)
for name in ('receiverButton', 'scanSettingsButton', 'exportButton'):
    assert named(name)[0].property('visible'), name
win.setWidth(700)
pump(0.5)
assert not named('exportButton')[0].property('visible') and button.property('visible')
# not cut off by the edge of a narrow window
right = button.mapToItem(win.contentItem(), QtCore.QPointF(button.property('width'), 0)).x()
assert right <= 700, right

line = named('statusLine')[0]
before = line.property('text')
assert before
expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(win), win, 'showReport()')
expr.evaluate()
assert not expr.hasError(), expr.error().toString()
pump(0.5)
assert before in named('reportText')[0].property('text') and line.property('text') == before
print('child ok', flush=True)
'''


def test_stage1_window(tmpdir):
    _child(_CODE, tmpdir)
