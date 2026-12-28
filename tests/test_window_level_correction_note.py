"""Deep test of 27.12.2026, W-3: the level correction of an earlier event was applied to the next export without
a word - only the number in its box showed it."""
from test_window_scan_aids import _WINDOW_AIDS
from test_v2214_window import _child

HEAD = _WINDOW_AIDS[:_WINDOW_AIDS.index('# a scan 500-510 MHz')]

BODY = r'''
def note():
    n = win.findChild(QtCore.QObject, 'levelOffsetNote')
    return n.property('text') if n.property('visible') else '-'

js('exportFormatDialog.open()'); pump(0.6)
js("exportFormatDialog.selected = 'Shure WWB 7 (*.sdb3)'"); pump(0.2)
print('note', 'zero', note(), flush=True)
js('exportFormatDialog.levelOffset = -34'); pump(0.2)
print('note', 'wwb', note(), flush=True)
js("exportFormatDialog.selected = 'Sennheiser WSM CSV (*.csv)'"); pump(0.2)
print('note', 'wsm', note(), flush=True)
print('END', flush=True)
'''

EXPECT = """note zero -
note wwb The levels in this file will be shifted by -34 dB
note wsm The level correction is not used for this format
END"""


def test_the_export_dialog_says_what_the_correction_does(tmpdir):
    r = _child(HEAD + BODY, tmpdir)
    got = [l for l in r.stdout.splitlines() if l.split(' ')[0] in ('note', 'END')]
    assert got == EXPECT.splitlines(), (got, r.stderr[-3000:])
