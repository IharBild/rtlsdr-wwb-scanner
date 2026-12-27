"""Deep test of 27.12.2026, S-1: a scan name, zone or venue of a foreign file was drawn as rich text, and
"<img src=http://...>" in it made the program contact the author of the file. Every Text and Label says how it
reads its text; a control whose text comes from a file passes it through root-independent ``replace``."""
import glob
import io
import os
import re

from wwb_scanner.ui.pyside import __file__ as ui

QML = os.path.join(os.path.dirname(ui), 'qml')
RICH = {'InfoTip.qml', 'ManualDialog.qml'}      # their markup is the program's own, escaped or shipped


def read(path):
    with io.open(path, encoding='utf-8') as f:
        return f.read()


def block(text, start):
    """The body of the block whose brace ends at ``start``, without its child blocks."""
    depth, i, own = 1, start, []
    while depth:
        c = text[i]
        depth += {'{': 1, '}': -1}.get(c, 0)
        if depth == 1:
            own.append(c)
        i += 1
    return ''.join(own)


def test_every_text_and_label_is_plain():
    rich = []
    for path in sorted(glob.glob(os.path.join(QML, '**', '*.qml'), recursive=True)):
        if os.path.basename(path) in RICH:
            continue
        text = read(path)
        for match in re.finditer(r'\b(?:Text|Label)\s*\{', text):
            if 'textFormat: Text.PlainText' not in block(text, match.end()):
                rich.append('%s:%d' % (os.path.basename(path), text[:match.start()].count('\n') + 1))
    assert rich == []


def test_controls_with_foreign_text_take_out_the_markup():
    """A tool tip and a check box have no textFormat: "<" is replaced before they get the text."""
    for name, line in (('ChartSelectDelegate.qml', 'ToolTip.text: (nameLabel.truncated'),
                       ('ImportListDialog.qml', 'text: root.groups[index] ?'),
                       ('main.qml', 'ToolTip.text: (text + ')):
        found = [l for l in read(os.path.join(QML, name)).splitlines() if line in l]
        assert len(found) == 1 and ".replace(/</g, '\\u2039')" in found[0], name
