"""Audit P-2: thousands of free ranges (a threshold in the noise) do not hold the window: the list shows the first
500 and says how many more there are, Copy has all of them, and the graph paints the 500 widest (never more than
is free)."""
from test_v2215_window import _child, _WINDOW

import numpy as np

from wwb_scanner import coordination as C


def _comb(n):
    """``n`` free ranges of different widths between signals."""
    f, y = [], []
    for i in range(n):
        free = 3 + i % 4                         # points of 25 kHz
        y += [-100.] * free + [-40.] * 2
    f = 470. + .025 * np.arange(len(y))
    return f, np.array(y)


def test_without_a_limit_all_are_listed():
    f, y = _comb(700)
    text = C.report(f, y, -80., .025)
    assert len([l for l in text.split('\n') if l[:1].isdigit()]) == 700 and 'more' not in text


def test_with_a_limit_the_rest_is_counted():
    f, y = _comb(700)
    text = C.report(f, y, -80., .025, max_ranges=500)
    assert 'Below the threshold, 700 range(s), MHz:' in text
    assert len([l for l in text.split('\n') if l[:1].isdigit()]) == 500
    assert 'And 200 more range(s): Copy and Save for WWB have all of them.' in text


_WIN = _WINDOW + r'''
import numpy as np
from wwb_scanner.scan_objects import Spectrum
from wwb_scanner.ui.pyside.aids import ScanAids
f, y = [], []
for i in range(700):
    free = 3 + i % 4
    y += [-100.] * free + [-40.] * 2
f, y = 470. + .025 * np.arange(len(y)), np.array(y)
sp = Spectrum()
sp.add_sample_set(frequency=f, dbFS=y)
aids = ScanAids()
spans = aids.freeSpans(sp, -80., 25., '')
assert len(spans) == 500 and spans == sorted(spans)
assert min(hi - lo for lo, hi in spans) >= .09          # the narrowest ones are left out, none is joined
assert all(a[1] < b[0] for a, b in zip(spans, spans[1:]))
text = aids.report(sp, -80., 25., '', '')
assert 'And 200 more' in text and len([l for l in text.split('\n') if l[:1].isdigit()]) == 500
full = aids.fullReport(sp, -80., 25., '', '')
assert len([l for l in full.split('\n') if l[:1].isdigit()]) == 700
print('child ok', flush=True)
'''


def test_the_window_gets_500_and_copy_gets_all(tmpdir):
    _child(_WIN, tmpdir)
