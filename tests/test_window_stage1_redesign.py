"""Redesign, stage 1: selected scan stands out, hidden spurs are not marked, one
Start/Stop button, the report stays after a click, tools on the toolbar."""
import pytest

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
a, b = js(shown).split()
assert len(a) == 9 and b == '#38bdf8', js(shown)      # V23.6 (UX-6): the other line is dimmed, not grey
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


# Start is not cut off wherever the window has room for it. The width of the
# row differs between systems (fonts), so it is measured, and a larger font
# stands for the wider one of Windows.
_FIT = _WINDOW.replace('ui_main.register_qml_types()', """font = app.font()
font.setPointSizeF(font.pointSizeF() * SCALE)
app.setFont(font)
ui_main.register_qml_types()""") + r'''
def right_of(item):
    return item.mapToItem(win.contentItem(), QtCore.QPointF(item.property('width'), 0)).x()

button, bands = named('scanButton')[0], named('bandsButton')[0]
cut = []
for width in range(1500, 690, -20):
    win.setWidth(width)
    pump(0.15)
    # room for the compact button: its word, plus separator and spacing
    need = button.property('implicitContentWidth') + 12 + 32
    if right_of(bands) + need <= width and right_of(button) > width:
        cut.append((width, right_of(button)))
assert not cut, cut
# a window wide enough with any font: the tools are back and Start is wide
win.setWidth(3000)
pump(0.5)
row = button.parentItem()
seen = [(n, row.property(n)) for n in ('width', 'leftEnd', 'startNeed')]
assert named('exportButton')[0].property('visible') and button.property('width') >= 116, (
    seen, button.property('width'))
print('child ok', flush=True)
'''


@pytest.mark.parametrize('scale', [1.0, 1.35, 2.2])
def test_start_button_is_not_cut_off(tmpdir, scale):
    _child('SCALE = %r\n' % scale + _FIT, tmpdir)
