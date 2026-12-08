"""Layout grid (08.12.2026): 8 px for the placing, 4 px inside a control.

The window was laid out by eye (button heights 23, 24, 27, 38; gaps 5, 6, 12),
so the elements did not stand on common lines. Now every size and gap is a
multiple of 4, controls are 32 high, Start/Stop 40, the left edge of the left
group is on the 8 px grid, and View > Layout grid draws it over the window.
"""
import re
from pathlib import Path

import wwb_scanner
from tests.test_v2215_window import _child, _WINDOW

QML = Path(wwb_scanner.__file__).resolve().parent / 'ui' / 'pyside' / 'qml'


def _text(name):
    return (QML / name).read_text(encoding='utf-8')


def test_theme_grid_tokens_are_multiples_of_four():
    src = _text('Theme.qml')
    values = {k: int(v) for k, v in re.findall(
        r'readonly property int (half|unit|gap|margin|ctl|ctlLarge|bar):\s*(\d+)', src)}
    assert set(values) == {'half', 'unit', 'gap', 'margin', 'ctl', 'ctlLarge', 'bar'}
    assert values['half'] == 4 and values['unit'] == 8
    assert all(v % 4 == 0 for v in values.values()), values
    assert values['gap'] % 8 == 0 and values['margin'] % 8 == 0 and values['bar'] % 8 == 0


def test_fixed_sizes_in_the_bars_are_on_the_grid():
    for name in ('ScanControls.qml', 'GraphHViewControls.qml'):
        for key, num in re.findall(r'Layout\.(preferredHeight|leftMargin|rightMargin|preferredWidth):\s*(\d+)\b',
                                   _text(name)):
            assert int(num) % 4 == 0, (name, key, num)


def test_numbers_of_the_top_bar_are_centred_in_their_fields():
    src = _text('NumberInput.qml')
    assert 'root.fieldHeight > 0 ? Text.AlignHCenter : Text.AlignLeft' in src
    assert "placeholderText: root.nameInside && root.showHint ? lbl.text : ''" in src


def test_grid_overlay_is_off_by_default_and_has_a_menu_item():
    src = _text('main.qml')
    assert "objectName: 'layoutGrid'" in src and 'Layout &grid' in src
    assert 'visible: false' in _text('GridOverlay.qml') and 'enabled: false' in _text('GridOverlay.qml')


_GRID = _WINDOW + r'''
win.setWidth(1366); win.setHeight(768)
pump(0.8)
controls = named('scanControls')[0]
kinds = ('Button', 'ComboBox', 'TextField')

def rows(root):
    out = []
    for i in below(root):
        cls = i.metaObject().className()
        if not any(k in cls for k in kinds) or 'Background' in cls or 'Panel' in cls:
            continue
        if not i.property('visible') or not i.property('width'):
            continue
        p = i.mapToScene(QtCore.QPointF(0, 0))
        out.append((cls, i.objectName(), round(p.x()), round(p.y()), round(i.property('width')), round(i.property('height'))))
    return out

head = [r for r in rows(controls) if not r[0].startswith('QQuick')]
assert len(head) >= 8, head
for cls, name, x, y, w, h in head:
    assert h % 4 == 0 and w % 4 == 0, (name, cls, w, h)
    if name != 'scanButton':
        assert h == 32, (name, h)
assert round(named('scanVerdict')[0].property('height')) % 8 == 0, named('scanVerdict')[0].property('height')
top = {r[3] for r in head if r[1] != 'scanButton'}
assert len(top) == 1, top                       # one line for every control of the row
start = [r for r in head if r[1] == 'scanButton'][0]
assert start[5] == 40
assert start[3] + 20 == [r for r in head if r[1] == 'presetCombo'][0][3] + 16, start   # centred on it
left = [r for r in head if r[2] < 520]
assert all(r[2] % 8 == 0 for r in left), left

# the switches of the graph stand in the top bar now, as tall as the other tools
win.setWidth(1700); pump(0.6)                     # they need room; in a narrow window they go first
for name in ('ruleToggle', 'spurToggle'):
    item = named(name)[0]
    assert round(item.property('height')) == 32 and round(item.property('width')) % 8 == 0, name
    assert round(item.mapToScene(QtCore.QPointF(0, 0)).y()) == min(top), name
# the arrow of the graph row is on the 16 px line like everything left
arrows = [i for i in below(win.contentItem()) if i.metaObject().className().startswith('RoundButton')]
assert min(round(i.mapToScene(QtCore.QPointF(0, 0)).x()) for i in arrows) == 16
win.setWidth(1366); pump(0.4)

# hot keys: every one is used once
import collections
keys = [str(o.property('shortcut')) for o in win.findChildren(QtCore.QObject)
        if o.metaObject().indexOfProperty('shortcut') >= 0 and str(o.property('shortcut')) not in ('', 'None')]
for want in ('F5', 'Ctrl+B', 'Ctrl+D', 'Ctrl+,', 'Ctrl+E', 'Ctrl+1', 'Ctrl+2', 'Ctrl+0', 'Ctrl+-', 'Ctrl+Left', 'Ctrl+Right'):
    assert any(want in k for k in keys), (want, keys)
dup = [k for k, n in collections.Counter(keys).items() if n > 1]
assert not dup, dup

# the bar of the scan is as long as the plot and does not change with the text
controls.setProperty('scanRunning', True)
controls.setProperty('progress', 0.13)
pump(0.5)
row = named('scanProgressRow')[0]
bar = [i for i in below(row) if i.metaObject().className().startswith('ProgressBar')][0]
w1 = round(bar.property('width'))

assert w1 > 300 and round(row.property('trackWidth')) == w1
for note, prog in (('~1 min 20 s left', 0.5), ('~5 s left', 0.99), ('', 0.0)):
    controls.setProperty('progress', prog); controls.setProperty('timeLeft', note); pump(0.3)
    assert round(bar.property('width')) == w1 and round(bar.property('x')) == round(row.property('trackX')), note
controls.setProperty('scanRunning', False)

# View > Layout grid: nothing is drawn until it is on
grid = named('layoutGrid')[0]
assert not grid.property('visible')
assert len([i for i in below(grid)]) <= 2           # the two repeaters, no lines
grid.setProperty('visible', True); pump(0.5)
assert len([i for i in below(grid)]) > 100
grid.setProperty('visible', False); pump(0.3)
print('child ok', flush=True)
'''


def test_controls_stand_on_the_grid(tmpdir):
    _child(_GRID, tmpdir)
