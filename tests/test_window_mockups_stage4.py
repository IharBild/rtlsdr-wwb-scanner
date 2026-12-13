"""Stitch mockups, stage 4: the colours of the design system "RF Spectrum Precision" in the window:
tokens, readable traces, the action colours, and comparison trace B drawn dashed in violet."""
import os
import re

from test_ux_review_0712 import contrast
from test_v2215_window import _child, _WINDOW

QML = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   'wwb_scanner', 'ui', 'pyside', 'qml')


def _text(name):
    with open(os.path.join(QML, name), encoding='utf-8') as f:
        return f.read()


def _token(name):
    m = re.search(r'property color %s: (?:dark \? "(#\w{6})" : "(#\w{6})"|"(#\w{6})")' % name, _text('Theme.qml'))
    assert m, name
    return (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(3))


def test_tokens_are_the_ones_of_the_design_system():
    assert _token('bg')[0] == '#0a0f12'         # surface-container-lowest: the plot
    assert _token('panel')[0] == '#0f1418'      # background
    assert _token('card')[0] == '#171c20'       # surface-container-low
    assert _token('text')[0] == '#dee3e8' and _token('text')[1] == '#171c20'
    assert _token('accent') == ('#38bdf8', '#00668a')
    assert _token('cta') == ('#2563eb', '#2563eb') and _token('danger') == ('#dc2626', '#dc2626')
    assert _token('traceCompareA')[0] == '#64748b' and _token('traceCompareB')[0] == '#a78bfa'
    assert _token('traceSpur')[0] == '#8a939b'


def test_the_colours_read_in_both_themes():
    for i, (plot, window) in enumerate((('bg', 'panel'), ('bg', 'panel'))):
        bg, panel = _token(plot)[i], _token(window)[i]
        for name in ('text', 'muted', 'accent', 'warning', 'ok', 'error'):
            assert contrast(_token(name)[i], panel) >= 4.5, (name, i)
            assert contrast(_token(name)[i], bg) >= 4.5, (name, i)
        assert contrast(_token('outline')[i], panel) >= 3, i
    for name in ('cta', 'danger'):                        # white text on the action colours
        assert contrast('#ffffff', _token(name)[0]) >= 4.5, name
    # a trace needs 3:1 against the plot
    assert contrast('#38bdf8', _token('bg')[0]) >= 3 and contrast('#a78bfa', _token('bg')[0]) >= 3
    assert contrast('#64748b', _token('bg')[0]) >= 3
    assert contrast('#00668a', '#ffffff') >= 3 and contrast('#64748b', '#ffffff') >= 3
    assert contrast('#6b4bb8', '#ffffff') >= 3


def test_no_old_blue_or_red_of_the_actions_is_left():
    for name in ('ScanControls.qml', 'PrimaryBackground.qml', 'StartGuide.qml'):
        src = _text(name)
        assert '#1f6feb' not in src and '#b83b3b' not in src, name


_CODE = _WINDOW + r'''
def load(name, level):
    with open(name, 'w') as f:
        f.write(''.join('%.3f,%.1f\n' % (470 + 0.025 * i, level - i % 7) for i in range(400)))
    js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath(name)).toString()))
    pump(1.2)

load('a.csv', -100); load('b.csv', -95); load('c.csv', -90)
colours = [js('spectrumGraphs[%d].series.color.toString()' % i) for i in range(3)]
styles = [js('spectrumGraphs[%d].series.style' % i) for i in range(3)]
# c is selected; of the other two the first is slate and solid, the second violet and dashed
assert colours == ['#64748b', '#a78bfa', '#38bdf8'], colours
DASH = 2        # Qt.DashLine
assert styles[1] == DASH and styles[0] != DASH and styles[2] != DASH, styles
print('child ok', flush=True)
'''


def test_the_second_other_scan_is_violet_and_dashed(tmpdir):
    _child(_CODE, tmpdir)
