"""V23.6 (expert review UX-13): a control that shows only a symbol (a cross, a dots mark, plus, minus, an arrow) has an
Accessible.name that says what it does, so a screen reader and the tests can tell it from the others; the gain
spin box and the plot have names too."""
import re
from pathlib import Path

QML = Path(__file__).resolve().parents[1] / 'wwb_scanner' / 'ui' / 'pyside' / 'qml'


def _blocks(src, head):
    for m in re.finditer(head + r'\s*\{', src):
        depth, i = 1, m.end()
        while depth and i < len(src):
            depth += {'{': 1, '}': -1}.get(src[i], 0)
            i += 1
        yield src[m.start():i]


def test_symbol_only_buttons_have_a_name():
    bad = []
    for p in sorted(QML.glob('*.qml')):
        src = p.read_text(encoding='utf-8')
        for head in ('ToolButton', 'Button'):
            for b in _blocks(src, r'(?<![\w.])' + head):
                m = re.search(r"^\s*text:\s*(['\"])(.*?)\1\s*(?://.*)?$", b, re.M)
                if m and not re.search(r'[A-Za-z]{2}', m.group(2)) and 'Accessible.name' not in b:
                    bad.append((p.name, m.group(2)))
    assert not bad, bad


def test_gain_box_and_plot_are_named():
    src = (QML / 'DeviceConfigPopup.qml').read_text(encoding='utf-8')
    i = src.index('id: gainSelect')
    assert 'Accessible.name' in src[i:i + 400]
    g = (QML / 'Graph.qml').read_text(encoding='utf-8')
    assert re.search(r'Accessible\.name:\s*qsTr\("Spectrum plot', g)
