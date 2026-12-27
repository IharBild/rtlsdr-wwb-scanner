"""Deep test of 27.12.2026, W-5 and W-6: what is typed into a whole-number box of the window is what is taken.
"3,5" dB became 35, "87.5" kHz became 875, a threshold typed without its minus ("95") became +50: all free."""
from test_window_scan_aids import _WINDOW_AIDS
from test_v2214_window import _child

HEAD = _WINDOW_AIDS[:_WINDOW_AIDS.index('# a scan 500-510 MHz')]

BODY = r'''
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

def typed(box, text):
    js(box + '.contentItem.forceActiveFocus()')
    js(box + '.contentItem.selectAll()')
    pump(0.1)
    for c in text:
        QTest.keyClick(win, c)
    QTest.keyClick(win, Qt.Key_Return)
    pump(0.2)
    return js(box + '.value'), js(box + '.contentItem.text')

js('exportFormatDialog.open()'); pump(0.6)
for text in ('3,5', '-3.5', '12'):
    print('offset', text, typed('exportFormatDialog.offsetField', text), flush=True)
js('exportFormatDialog.close()'); pump(0.4)
js('freeDialog.open()'); pump(0.6)
for text in ('95', '-87,6', '-100'):
    print('threshold', text, typed('freeDialog.thresholdField', text)[0], js('freeDialog.threshold'), flush=True)
for text in ('1000', '87,5'):
    print('width', text, typed('freeDialog.widthField', text), flush=True)
print('END', flush=True)
'''

EXPECT = """offset 3,5 (4, '4')
offset -3.5 (-3, '-3')
offset 12 (12, '12')
threshold 95 -95 -95.0
threshold -87,6 -88 -88.0
threshold -100 -100 -100.0
width 1000 (1000, '1000')
width 87,5 (88, '88')
END"""


def test_a_typed_number_is_taken_as_written(tmpdir):
    r = _child(HEAD + BODY, tmpdir)
    got = [l for l in r.stdout.splitlines() if l.split(' ')[0] in ('offset', 'threshold', 'width', 'END')]
    assert got == EXPECT.splitlines(), (got, r.stderr[-3000:])
