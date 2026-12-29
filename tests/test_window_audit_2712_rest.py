"""29.12.2026, the rest of the audit of the windows of 27.12: Free ranges does not open over the side panel and
can be moved by its head (D7); frames around the fields (D8); the "i" marks work from the keyboard (D10);
groups in the View menu (D12); no "other scans" in the legend (D14); translated presets with the limit of the
receiver (D15); one head for Free ranges, My frequencies and the manual (D16)."""
from test_window_audit_2712 import HEAD, _child

COMMON = r'''
from PySide6.QtTest import QTest
def menu_texts(n):
    return [js('menuBar.menuAt(%d).itemAt(%d).toString()' % (n, i)) for i in range(int(js('menuBar.menuAt(%d).count' % n)))]
def visible(name):
    return [o for o in items(name) if o.isVisible()]
def point(item, x, y):
    return item.mapToScene(QtCore.QPointF(x, y)).toPoint()
with open('scan.csv', 'w') as f:
    for i in range(401):
        f.write('%.3f,%.1f\n' % (500 + 0.025 * i, -50 if i == 200 else -100))
url = json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('scan.csv')).toString())
win.setWidth(1400); win.setHeight(900); pump(0.5)
'''

FREE = COMMON + r'''
js('chartWrapper.loadFromFile(%s)' % url); pump(1.0)
js('freeDialog.open()'); pump(1.0)
panel = items('sidePanel')[0]
left_of_panel = panel.mapToScene(QtCore.QPointF(0, 0)).x()
assert js('freeDialog.x + freeDialog.width') <= left_of_panel + 0.5, (js('freeDialog.x + freeDialog.width'), left_of_panel)
(handle,) = visible('dialogDrag')
before = (js('freeDialog.x'), js('freeDialog.y'))
start = point(handle, 40, handle.height() / 2)
QTest.mousePress(win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, start); pump(0.1)
for step in (1, 2, 3, 4):
    QTest.mouseMove(win, start + QtCore.QPoint(-20 * step, -15 * step)); pump(0.1)
QTest.mouseRelease(win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, start + QtCore.QPoint(-80, -60)); pump(0.3)
after = (js('freeDialog.x'), js('freeDialog.y'))
assert after[0] < before[0] - 40 and after[1] < before[1] - 30, (before, after)
assert visible('dialogClose') and visible('fieldFrame'), 'head and frames'
(cross,) = visible('dialogClose')
QTest.mouseClick(win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, point(cross, 16, 16)); pump(0.6)
assert not js('freeDialog.opened')
js('ownDialog.open()'); pump(1.0)
assert len(visible('dialogClose')) == 1 and len(visible('fieldFrame')) >= 2, len(visible('fieldFrame'))
js('ownDialog.reject()'); pump(0.6)
js('manualDialog.open()'); pump(1.0)
assert len(visible('dialogClose')) == 1
print('child ok', flush=True)
'''

KEYS = COMMON + r'''
js('scanControlsDialog.open()'); pump(1.0)
mark = visible('infoMark')[0]
assert mark.property('activeFocusOnTab') and not mark.property('shown')
mark.forceActiveFocus(); pump(0.3)
QTest.keyClick(win, QtCore.Qt.Key_Space); pump(0.5)
assert mark.property('shown')
QTest.keyClick(win, QtCore.Qt.Key_Space); pump(0.5)
assert not mark.property('shown')
print('child ok', flush=True)
'''

VIEW = COMMON + r'''
view = [n for n in range(int(js('menuBar.count'))) if js('menuBar.menuAt(%d).title' % n) == '&View'][0]
kinds = menu_texts(view)
assert sum('MenuSeparator' in k for k in kinds) >= 3, kinds
js('chartWrapper.loadFromFile(%s)' % url); pump(0.7)
js('chartWrapper.loadFromFile(%s)' % url); pump(0.7)
def texts(root):
    out, todo = [], [root]
    while todo:
        it = todo.pop()
        if it.isVisible() and isinstance(it.property('text'), str):
            out.append(it.property('text'))
        todo.extend(it.childItems())
    return out
assert 'other scans' not in texts(win.contentItem())
print('child ok', flush=True)
'''

PRESETS = COMMON + r'''
from wwb_scanner.ui.pyside.device_config import DeviceInfo
(combo,) = visible('presetCombo')
def upper():
    combo.setProperty('currentIndex', 4)      # "All ..."
    combo.activated.emit(4); pump(0.4)
    return js('scanConfig.startFreq'), js('scanConfig.endFreq'), combo.property('currentText')
assert upper() == (30.0, 1766.0, 'All 30-1766'), upper()
d = DeviceInfo(); d.driver = 'airspy'; d.gains = [0.0, 15.0]; d.device_index, d.device_serial = 0, 'x'
js('device_config').setProperty('device', d); pump(0.6)
assert upper() == (30.0, 1700.0, 'All 30-1700'), upper()
js('language.select("rus")'); pump(0.6)
assert upper()[2] == 'Всё 30-1700', upper()
js('language.select("eng")'); pump(0.3)
print('child ok', flush=True)
'''


def test_free_ranges_beside_the_panel_and_the_heads_of_the_windows(tmpdir):
    _child(HEAD % 'en' + FREE, tmpdir)


def test_the_help_marks_work_from_the_keyboard(tmpdir):
    _child(HEAD % 'en' + KEYS, tmpdir)


def test_view_menu_groups_and_legend(tmpdir):
    _child(HEAD % 'en' + VIEW, tmpdir)


def test_presets_are_translated_and_end_where_the_receiver_ends(tmpdir):
    _child(HEAD % 'en' + PRESETS, tmpdir)
