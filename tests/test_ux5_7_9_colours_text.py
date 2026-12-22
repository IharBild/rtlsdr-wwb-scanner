"""V23.6 (expert review UX-5, UX-7, UX-9): the colours of the country rules can be told apart by people with a colour
vision deficiency, narrow segments carry a mark, nothing is set smaller than 9 pt, the size of the text can be chosen,
the edge of a control has 3:1 against its surroundings."""
import os
import re

import pytest

from colour_science import de2000, hex2rgb, lin, min_pair, sim
from wwb_scanner import bands

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
QML = os.path.join(ROOT, 'wwb_scanner', 'ui', 'pyside', 'qml')


def _qml(name):
    with open(os.path.join(QML, name), encoding='utf-8') as f:
        return f.read()


def test_rule_colours_differ_for_every_kind_of_colour_vision():
    cols = [bands.STATUS[k][2] for k in ('free', 'light', 'allowed', 'licence', 'limited', 'no', 'unknown')]
    got = min_pair(cols)
    # the colours that were there before this change: 8.8 / 3.6 / 4.2 / 7.5
    assert got['normal'][0] >= 12, got
    assert got['protan'][0] >= 9, got
    assert got['deutan'][0] >= 9, got
    assert got['tritan'][0] >= 9, got


def test_not_allowed_stays_red_and_free_stays_green():
    r, g, b = hex2rgb(bands.STATUS['no'][2])
    assert r > g * 2 and r > b * 2
    r, g, b = hex2rgb(bands.STATUS['free'][2])
    assert g > r and g > b


def test_narrow_segments_carry_a_mark():
    text = _qml('Graph.qml')
    assert "objectName: 'regShort'" in text and 'function statusMark' in text
    for status in ("free", "light", "allowed", "licence", "limited", "no"):
        assert re.search(r"%s\s*:\s*'(?:[^'\\]|\\u[0-9a-f]{4})'" % status, text[text.index('function statusMark'):][:600]), status


def _hex_of(theme, name, dark):
    m = re.search(r'readonly property color %s: dark \? "(#\w{6})" : "(#\w{6})"' % name, theme)
    assert m, name
    return m.group(1 if dark else 2)


def _contrast(a, b):
    def y(h):
        r, g, bl = lin(hex2rgb(h))
        return 0.2126 * r + 0.7152 * g + 0.0722 * bl
    hi, lo = max(y(a), y(b)), min(y(a), y(b))
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize('dark', [True, False])
def test_edge_of_a_control_has_three_to_one(dark):
    theme = _qml('Theme.qml')
    edge = _hex_of(theme, 'controlBorder', dark)
    for surface in ('bg', 'panel', 'raised', 'high', 'card'):
        assert _contrast(edge, _hex_of(theme, surface, dark)) >= 3.0, (surface, edge)


def test_controls_use_the_edge_token():
    for name in ('ButtonOutline.qml', 'ZoomPill.qml', 'NumberInput.qml'):
        assert 'controlBorder' in _qml(name), name


def test_no_text_is_smaller_than_nine_points():
    small = []
    for name in sorted(os.listdir(QML)):
        if not name.endswith('.qml'):
            continue
        for n, line in enumerate(_qml(name).splitlines(), 1):
            for m in re.finditer(r'pointSize:\s*(?:(?:TextSize|tsz)\.pt\()?(\d+(?:\.\d+)?)', line):
                if float(m.group(1)) < 9:
                    small.append('%s:%d' % (name, n))
    assert not small, small
