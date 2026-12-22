"""V23.6 (expert review UX-15): "Suggest gain", "Check the frequency scale" and "Reset to tested values" read as plain
text; they have the edge and the fill of the other buttons (ButtonOutline)."""
import re
from pathlib import Path

QML = Path(__file__).resolve().parents[1] / 'wwb_scanner' / 'ui' / 'pyside' / 'qml' / 'ScanControlsDialog.qml'


def test_the_three_buttons_have_an_edge():
    src = QML.read_text(encoding='utf-8')
    for ident in ('suggestGainBtn', 'checkScaleBtn', 'resetButton'):
        assert re.search(r'background:\s*ButtonOutline\s*\{\s*control:\s*%s\s*\}' % ident, src), ident
