"""Four remarks from the owner's laptop (07.12): the highlight with a hidden
selected scan, the title of the message window, cut off menu items, spur marks
while a scan runs."""
import pytest

from test_v2215_window import _child, _WINDOW

_CODE = _WINDOW + r'''
def load(name, level):
    with open(name, 'w') as f:
        f.write(''.join('%.3f,%.1f\n' % (470 + 0.025 * i, level - i % 7) for i in range(400)))
    js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath(name)).toString()))
    pump(1.2)

# 1: a hidden selected scan must not leave every line grey
load('a.csv', -90)
first = js('activeSpectrum.color.toString()')
load('b.csv', -80)
other = 'spectrumGraphs[0].series.color.toString()'
assert js(other) == js('spectrumGraphs[0].drawColor.toString()') and len(js(other)) == 9, js(other)   # V23.6 (UX-6): own colour, dimmed
js('spectrumGraphs[1].graphVisible = false')
pump(0.3)
assert js(other) == first, js(other)
js('spectrumGraphs[1].graphVisible = true')
pump(0.3)
assert js(other) == js('spectrumGraphs[0].drawColor.toString()') and len(js(other)) == 9, js(other)   # V23.6 (UX-6): own colour, dimmed

# 2: the window shows the last message, whatever it is about
assert named('reportDialog')[0].property('title') == 'Last message'

# 4: no marks of the fixed list while a scan runs that will hide the spurs
count = 'spurMarkModel().length'
js('activeSpectrum = ({spursCleaned: false, scanner: {running: true, scanConfig: {cleanSpurs: true}}})')
assert js(count) == 0, js(count)
js('showHiddenSpurs = true')
assert js(count) == 16
js('showHiddenSpurs = false')
js('activeSpectrum = ({spursCleaned: false, scanner: {running: true, scanConfig: {cleanSpurs: false}}})')
assert js(count) == 16
js('activeSpectrum = ({spursCleaned: false, scanner: null})')
assert js(count) == 16
print('child ok', flush=True)
'''


def test_remarks_of_the_laptop_check(tmpdir):
    _child(_CODE, tmpdir)


# 3: no item of the top menus is cut off, in any language, with wider fonts too
_MENUS = _WINDOW.replace('ui_main.register_qml_types()', """font = app.font()
font.setPointSizeF(font.pointSizeF() * SCALE)
app.setFont(font)
ui_main.register_qml_types()""") + r'''
def top(code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(win), win, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value

win.setWidth(1400)
cut = []
for code in ('eng', 'rus', 'pol', 'ukr', 'bel'):
    top("language.select('%s')" % code)
    pump(0.5)
    for m in range(int(top('menuBar.count'))):
        top('menuBar.menuAt(%d).open()' % m)
        pump(0.4)
        for i in range(int(top('menuBar.menuAt(%d).count' % m))):
            item = 'menuBar.menuAt(%d).itemAt(%d)' % (m, i)
            need = top('%s.implicitContentWidth + %s.leftPadding + %s.rightPadding' % (item, item, item))
            if top(item + '.width') + 0.5 < need:
                cut.append((code, top(item + '.text'), top(item + '.width'), need))
        top('menuBar.menuAt(%d).close()' % m)
        pump(0.2)
top("language.select('eng')")
pump(0.3)
assert not cut, cut
print('child ok', flush=True)
'''


@pytest.mark.parametrize('scale', [1.0, 1.6])
def test_menu_items_are_not_cut_off(tmpdir, scale):
    _child('SCALE = %r\n' % scale + _MENUS, tmpdir)
