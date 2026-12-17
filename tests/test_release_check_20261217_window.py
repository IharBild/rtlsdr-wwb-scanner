"""Checks of 17.12.2026 before the release: faults of the window found by opening every dialog in five
languages, two themes and three sizes."""
from test_v2215_window import _child, _WINDOW

_TOOLS = _WINDOW + r'''
def ev(obj, code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(obj), obj, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value[0] if isinstance(value, tuple) else value
def language(code):
    ev(win, "language.select('%s')" % code)
    pump(0.4)
def drawn(name):
    return [i for i in below(win.contentItem()) if i.objectName() == name]
'''

_EXPORT = _TOOLS + r'''
dialog = named('exportFormatDialog')[0]
for code in ('eng', 'rus', 'pol', 'ukr', 'bel'):
    language(code)
    ev(dialog, 'open()')
    pump(0.6)
    cards = {}
    for key in ('sdb3', 'sdb2', 'sdb', 'wsm', 'csv', 'npz'):
        card = [i for i in below(dialog.property('contentItem')) if i.objectName() == 'exportFormat_' + key][0]
        p = card.mapToScene(QtCore.QPointF(0, 0))
        cards[key] = (p.x(), p.y(), card.width(), card.height())
    left = min(c[0] for c in cards.values())
    right = max(c[0] + c[2] for c in cards.values())
    assert right - left <= dialog.property('width') + 1, (code, cards)       # nothing leaves the dialog
    rows = sorted({round(c[1]) for c in cards.values()})
    assert len(rows) == 4, (code, cards)                                     # 2 + 2 + 1 cards and the raw data
    assert all(b - a >= 56 for a, b in zip(rows, rows[1:])), (code, rows)     # none on another
    ev(dialog, 'close()')
    pump(0.2)
print('child ok', flush=True)
'''


def test_cards_of_the_export_dialog_stay_apart_in_every_language(tmpdir):
    """The width of a card followed its content and the content followed the card: where a note took two
    lines (Russian, Ukrainian, Belarusian, Polish) that never settled and the cards fell together."""
    _child(_EXPORT, tmpdir)


_BUTTONS = _TOOLS + r'''
want = {'rus': ('ОК', 'Отмена', 'Закрыть', 'Да'), 'pol': ('OK', 'Anuluj', 'Zamknij', 'Tak'),
        'ukr': ('ОК', 'Скасувати', 'Закрити', 'Так'), 'bel': ('ОК', 'Скасаваць', 'Закрыць', 'Так'),
        'eng': ('OK', 'Cancel', 'Close', 'Yes')}
rename, manual, delete = named('renameScanDialog')[0], named('manualDialog')[0], named('deleteScanDialog')[0]
scan = named('scanControlsDialog')[0]
for code, words in want.items():
    language(code)
    got = (ev(rename, 'standardButton(Dialog.Ok).text'), ev(rename, 'standardButton(Dialog.Cancel).text'),
           ev(manual, 'standardButton(Dialog.Close).text'), ev(delete, 'standardButton(Dialog.Yes).text'))
    assert got == words, (code, got)
# the buttons come back after the list of buttons changed, and a dialog with words of its own keeps them
ev(delete, 'standardButtons = Dialog.Cancel'); ev(delete, 'standardButtons = Dialog.Yes | Dialog.Cancel')
assert ev(delete, 'standardButton(Dialog.Yes).text') == 'Yes'
assert ev(scan, 'standardButton(Dialog.Ok).text').endswith('Apply settings')
print('child ok', flush=True)
'''


def test_dialog_buttons_speak_the_language_of_the_window(tmpdir):
    """The words came from Qt: none in Belarusian, none in the portable builds (they leave the .qm files
    of Qt out), and they did not follow a change of the language."""
    _child(_BUTTONS, tmpdir)


_SMALL = _TOOLS + r'''
win.setWidth(960); win.setHeight(600)
chip = [i for i in below(win.property('menuBar')) if i.objectName() == 'receiverChip'][0]
ev(chip, "name = 'R828D'")                  # no receiver in this test
for code in ('eng', 'rus', 'pol', 'ukr', 'bel'):
    language(code)
    hints = named('keyHints')[0]
    assert not hints.property('truncated'), (code, hints.property('text'))
    start, bands = drawn('emptyStart')[0], drawn('emptyBands')[0]
    a, b = start.mapToScene(QtCore.QPointF(0, 0)), bands.mapToScene(QtCore.QPointF(0, 0))
    assert abs(a.y() - b.y()) < 1 and b.x() >= a.x() + start.width(), code       # side by side
    unit = 'dB' if code in ('eng', 'pol') else 'дБ'
    assert chip.property('text').endswith(unit), (code, chip.property('text'))
print('child ok', flush=True)
'''


def test_smallest_window_in_every_language(tmpdir):
    _child(_SMALL, tmpdir)


_MARKS = _TOOLS + r'''
def item(title):
    for menu in win.findChildren(QtCore.QObject):
        if menu.metaObject().indexOfMethod('itemAt(int)') < 0 or menu.metaObject().indexOfProperty('cascade') < 0:
            continue
        for n in range(int(menu.property('count') or 0)):
            found = ev(menu, 'itemAt(%d)' % n)
            if found is not None and str(found.property('text') or '') == title:
                return found
    raise AssertionError(title)
for title in ('Russian (RUS)', 'Polish (POL)'):
    for _ in range(3):                  # the same choice again and again: the mark stays
        ev(item(title), 'click()')
        pump(0.2)
        assert item(title).property('checked'), title
assert not item('Russian (RUS)').property('checked')
ev(win, "language.select('eng')"); pump(0.2)
for title in ('Passes: 3', 'Passes: 5'):
    for _ in range(3):
        ev(item(title), 'click()')
        pump(0.2)
        assert item(title).property('checked'), title
assert not item('Passes: 3').property('checked')
print('child ok', flush=True)
'''


def test_the_chosen_item_of_a_menu_keeps_its_mark_when_clicked_again(tmpdir):
    _child(_MARKS, tmpdir)


_PRESETS = _TOOLS + r'''
controls = named('presetCombo')[0]           # an object inside ScanControls.qml: sees its names
for stored in ('null', '[1, null, "x"]', '{"a": 1}', 'abc', '[[1, 2, 3], [600, 500], ["a", "b"]]'):
    ev(controls, 'presetSettings.custom = %s' % json.dumps(stored))
    ev(controls, 'loadCustom()')
    assert ev(controls, 'customPresets.length') == 0, stored
ev(controls, "presetSettings.custom = '[[500, 510]]'"); ev(controls, 'loadCustom()')
assert ev(controls, 'customPresets.length') == 1
# the step of the points for a window size no field lets through (damaged settings): no gigabytes
si = [o for o in win.findChildren(QtCore.QObject) if o.metaObject().indexOfMethod('getFreqResolution(int,double)') >= 0][0]
assert si.getFreqResolution(1215752191, 2400.) < 1e-3
assert abs(si.getFreqResolution(96, 2400.) - 0.025) < 1e-9
print('child ok', flush=True)
'''


def test_damaged_settings_of_the_window(tmpdir):
    _child(_PRESETS, tmpdir)


_KEYS = _TOOLS + r'''
comp = QtQml.QQmlComponent(engine, QtCore.QUrl.fromLocalFile(str(ui_main.QML_PATH / 'Theme.qml')))
theme = comp.create()
assert theme is not None, comp.errorString()
text = 'F5: Start/Stop \u00b7 Ctrl +/\u2212: Zoom \u00b7 Ctrl+0: Reset view'
theme.setProperty('mac', False)
assert ev(theme, 'keys(%s)' % json.dumps(text)) == text
theme.setProperty('mac', True)
assert ev(theme, 'keys(%s)' % json.dumps(text)) == 'F5: Start/Stop \u00b7 \u2318 +/\u2212: Zoom \u00b7 \u23180: Reset view'
print('child ok', flush=True)
'''


def test_key_hints_name_the_keys_of_a_mac(tmpdir):
    _child(_KEYS, tmpdir)


_FREE = _TOOLS + r'''
import numpy as np
from wwb_scanner.scan_objects.spectrum import Spectrum
from wwb_scanner.ui.pyside.aids import ScanAids
sp = Spectrum()
f = np.arange(470000, 480001, 25) / 1000.
level = np.full(f.size, -100.); level[200] = -40.
sp.add_sample_set(frequency=f, dbFS=level)
aids = ScanAids()
for code, rule, khz in (('rus', 'Без лицензии', 'кГц)'), ('pol', 'Bez licencji', 'kHz)'),
                        ('ukr', 'Без ліцензії', 'кГц)'), ('bel', 'Без ліцэнзіі', 'кГц)'),
                        ('eng', 'Licence-free', 'kHz)')):
    language(code)
    text = aids.report(sp, -84., 200, 'PL', '')
    lines = [l for l in text.split('\n') if l.startswith('47')]
    assert len(lines) == 2 and all(khz + '  ' + rule in l for l in lines), (code, text)
print('child ok', flush=True)
'''


def test_list_of_free_ranges_names_the_rules_in_the_language_of_the_window(tmpdir):
    _child(_FREE, tmpdir)


_CLAMP = _TOOLS + r'''
# 17.12.2026 (expert review GFX-1): a band from 0 MHz (or far outside the axis) was made 585 000 px wide and its
# hatching painted over all of that
js("regRegions = [{lo: 0, hi: 600, status: 'no', color: '#d64545', label: 'Mobile network'},"
   " {lo: 600, hi: 650, status: 'free', color: '#2e9e5b', label: 'Free'},"
   " {lo: 700, hi: 900000, status: 'no', color: '#d64545', label: 'Far away'}]")
js('showRegulation = true')
axis = win.findChildren(QtCore.QObject, 'plotAxisX')[0]
def axis_to(lo, hi):
    axis.setProperty('min', lo); axis.setProperty('max', hi)
    pump(0.5)
axis_to(0.0, 1.0)
axis_to(470.0, 700.0)
strip = [i for i in below(win.contentItem()) if i.objectName() == 'regBandItem']
assert len(strip) == 3, len(strip)
parent_width = strip[0].parentItem().width()
assert parent_width > 100, parent_width
for item in strip:
    if item.property('visible'):
        assert item.x() >= -0.01 and item.x() + item.width() <= parent_width + 0.01, (item.x(), item.width(), parent_width)
        assert item.width() <= parent_width + 0.01
print('child ok', flush=True)
'''


def test_bands_wider_than_the_screen_are_cut_to_the_part_that_is_seen(tmpdir):
    _child(_CLAMP, tmpdir)


_PLAQUE = _TOOLS + r'''
# 17.12.2026 (expert review UX-2a): the plate at the cursor showed the level of the scan that was selected before
# until the mouse moved
crosshair = named('crosshairArea')[0]
timed = [o for o in win.findChildren(QtCore.QObject)
         if o.metaObject().indexOfProperty('point') >= 0 and o.metaObject().indexOfMethod('setPoint(QVariant)') >= 0]
assert timed, 'timedMouse not found'
timed = timed[0]
timed.setProperty('point', QtCore.QPointF(300, 300))      # where the mouse was last seen
ev(crosshair, 'setData(Qt.point(50, 50), Qt.point(600, -80))')
assert ev(crosshair, 'dataValue.y') == -80
# another scan is chosen: the plate is made again from the new scan (a timer of the readout starts) ...
js('activeSpectrum = {}')
assert timed.property('running'), 'the plate is not asked to refresh after the selected scan changed'
# ... and when no scan is selected any more the old level does not stay
js('activeSpectrum = null')
assert not timed.property('running')
assert ev(crosshair, 'dataValue.x') < 0, ev(crosshair, 'dataValue.x')
print('child ok', flush=True)
'''


def test_the_plate_at_the_cursor_follows_the_selected_scan(tmpdir):
    _child(_PLAQUE, tmpdir)
