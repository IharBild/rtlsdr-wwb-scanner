"""V23.6 (expert review UX-8): every window of the program is an AppDialog (one frame, one dimming of the window behind
it, Esc closes), and the titles of the settings groups are in sentence case."""
import re
from pathlib import Path

QML = Path(__file__).resolve().parents[1] / 'wwb_scanner' / 'ui' / 'pyside' / 'qml'


def test_no_plain_dialog_is_left():
    bad = []
    for p in sorted(QML.glob('*.qml')):
        if p.name == 'AppDialog.qml':
            continue
        for n, line in enumerate(p.read_text(encoding='utf-8').splitlines(), 1):
            if re.match(r'^\s*Dialog\s*\{', line):
                bad.append((p.name, n))
    assert not bad, bad


def test_the_frame_dims_and_closes_with_escape():
    src = (QML / 'AppDialog.qml').read_text(encoding='utf-8')
    assert 'dim: true' in src and 'Popup.CloseOnEscape' in src and 'Overlay.modal' in src
    m = re.search(r'Overlay\.modal:\s*Rectangle\s*\{\s*color:\s*frame\.dark\s*\?\s*"#([0-9a-f]{2})', src)
    assert m and int(m.group(1), 16) >= 0x80, 'the window behind a dark theme dialog is dimmed visibly'


def test_group_titles_are_sentence_case():
    src = (QML / 'ScanControlsDialog.qml').read_text(encoding='utf-8')
    titles = re.findall(r'title:\s*qsTr\("([^"]+)"\)', src)
    caps = [t for t in titles if re.search(r'\s[A-Z][a-z]', t)]
    assert not caps, caps


def test_labels_of_scan_settings_are_sentence_case():
    src = (QML / 'ScanControlsDialog.qml').read_text(encoding='utf-8')
    names = re.findall(r'name:\s*qsTr\("([^"]+)"\)', src)
    assert names and not [n for n in names if re.search(r'\s[A-Z][a-z]', n)], names
    assert 'capital(currentText)' in src        # "Hann", not "hann"
