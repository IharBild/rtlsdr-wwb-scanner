"""V23.6 (expert review UX-8, part): the resolution of Scan settings is told in kHz (an operator thinks in RBW of kHz),
not as "0.025 MHz"."""
from pathlib import Path

QML = Path(__file__).resolve().parents[1] / 'wwb_scanner' / 'ui' / 'pyside' / 'qml' / 'ScanControlsDialog.qml'


def test_resolution_label_is_in_khz():
    src = QML.read_text(encoding='utf-8')
    assert 'qsTr("Resolution: %1 kHz")' in src
    assert 'Resolution: \\n%1 MHz' not in src
