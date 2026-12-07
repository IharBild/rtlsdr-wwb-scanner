"""07.12.2026 (owner): Inter and JetBrains Mono travel with the program (SIL OFL 1.1)."""
import os

from tests.test_v2215_window import _child, _WINDOW

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = os.path.join(ROOT, 'wwb_scanner', 'ui', 'pyside', 'fonts')


def _read(name):
    with open(os.path.join(ROOT, name), encoding='utf-8') as f:
        return f.read()


def test_fonts_are_packaged_with_their_licences():
    names = sorted(os.listdir(FONTS))
    assert names == ['Inter-Bold.ttf', 'Inter-Regular.ttf', 'JetBrainsMono-Bold.ttf',
                     'JetBrainsMono-Regular.ttf', 'OFL-Inter.txt', 'OFL-JetBrainsMono.txt']
    assert 'ui/pyside/fonts/*' in _read('setup.cfg')
    assert 'wwb_scanner/ui/pyside/fonts' in _read('MANIFEST.in')


_CODE = _WINDOW + r'''
from wwb_scanner.ui.pyside.qt import QtGui
assert QtGui.QGuiApplication.font().family() == 'Inter', QtGui.QGuiApplication.font().family()
assert js('Qt.fontFamilies().indexOf("JetBrains Mono") >= 0') is True
# the letters of the five languages are in both fonts
for family in ('Inter', 'JetBrains Mono'):
    metrics = QtGui.QRawFont.fromFont(QtGui.QFont(family, 10))
    assert metrics.familyName().startswith(family), metrics.familyName()
    for char in 'ЁўіїєґЎłąęśźżćńóŻ':
        assert metrics.supportsCharacter(ord(char)), (family, char)
print('child ok', flush=True)
'''


def test_the_window_uses_the_fonts(tmpdir):
    _child(_CODE, tmpdir)


def test_theme_prefers_jetbrains_mono_for_numbers():
    assert "'JetBrains Mono'" in _read(os.path.join('wwb_scanner', 'ui', 'pyside', 'qml', 'Theme.qml'))
