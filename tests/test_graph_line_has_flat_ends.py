"""Freeze at the start and the end of a scan (owner, 16.12.2026; lab: the real window at scale x2, software
rendering, 3.. curves): a curve is drawn with square line ends by default. Flat ends cost less to stroke
(the pauses at the start and the end of a scan were about a third shorter) and look the same on a line of
1-2 px. Only the view."""
from tests.test_v2215_window import _WINDOW, _child

_CODE = _WINDOW + r'''
for live in ('false', 'true'):
    js('addModel({isLive: %s}, function(o) {})' % live)
pump(0.5)
caps = [js('spectrumGraphs[%d].series.capStyle' % i) for i in range(2)]
flat = js('Qt.FlatCap')
assert caps == [flat, flat], (caps, flat)        # the default is Qt.SquareCap
print('child ok', flush=True)
'''


def test_curves_are_drawn_with_flat_line_ends(tmpdir):
    _child(_CODE, tmpdir)
