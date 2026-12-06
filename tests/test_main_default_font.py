"""V23 stage 9: on macOS a Qt platform may name a default font that does not
exist there ("Sans Serif", seen with the offscreen platform in CI); Qt then
warns while the window loads. The program picks an existing family."""
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SCRIPT = r'''
import sys
from wwb_scanner.ui.pyside import qt, main as M
app = qt.QApplication([])
f = qt.QtGui.QGuiApplication.font()
f.setFamily(sys.argv[2])
qt.QtGui.QGuiApplication.setFont(f)
size = f.pointSizeF()
sys.platform = sys.argv[1]
M.apply_default_font()
g = qt.QtGui.QGuiApplication.font()
print('FONT', g.family(), g.pointSizeF() == size)
'''


@pytest.mark.parametrize('platform,family,expected', [
    ('darwin', 'Sans Serif', 'Helvetica'),
    ('darwin', 'Courier', 'Courier'),
    ('linux', 'Sans Serif', 'Sans Serif'),
    ('win32', 'Sans Serif', 'Sans Serif'),
])
def test_main_default_font_only_replaces_the_missing_one_on_macos(platform, family, expected):
    pytest.importorskip('wwb_scanner.ui.pyside.qt')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen')
    r = subprocess.run([sys.executable, '-c', SCRIPT, platform, family], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=120)
    assert 'FONT %s True' % expected in r.stdout, r.stdout + r.stderr[-2000:]


def test_main_qml_names_no_font_that_macos_lacks():
    with open(os.path.join(ROOT, 'wwb_scanner', 'ui', 'pyside', 'qml', 'main.qml'),
              encoding='utf-8') as f:
        text = f.read()
    # V23.2: Qt 6 says "macos", Qt 5 said "osx" (source-reading string changed, same rule)
    assert "(Qt.platform.os === 'macos' || Qt.platform.os === 'osx') ? 'Menlo' : 'monospace'" in text
    assert "font.family: 'monospace'" not in text
