"""V23.6: the shortcut "WWB Scanner" with the program icon (the .exe that pip makes in Scripts has the icon of Python)."""
import base64
import sys

import pytest

from wwb_scanner import shortcut
from wwb_scanner.ui import launch


def test_script_sets_target_icon_and_both_folders():
    text = shortcut.powershell_script(r'C:\v\Scripts\wwb_scanner-window.exe', r'C:\v\icons\antenna.ico', r'C:\v\Scripts',
                                      'WWB Scanner')
    assert "$lnk.TargetPath = 'C:\\v\\Scripts\\wwb_scanner-window.exe'" in text
    assert "$lnk.IconLocation = 'C:\\v\\icons\\antenna.ico,0'" in text
    assert "GetFolderPath('Desktop')" in text and "GetFolderPath('Programs')" in text
    assert "'WWB Scanner.lnk'" in text


def test_script_doubles_single_quotes_in_paths():
    text = shortcut.powershell_script(r"C:\O'Neil\x.exe", r"C:\O'Neil\b.ico", r"C:\O'Neil", 'WWB Scanner')
    assert "C:\\O''Neil\\x.exe" in text and "O'Neil" not in text.replace("O''Neil", '')


def test_encoded_command_is_utf16_base64():
    enc = shortcut.encode_command('Write-Output "żółć"')
    assert base64.b64decode(enc).decode('utf-16-le') == 'Write-Output "żółć"'


@pytest.mark.skipif(sys.platform == 'win32', reason='checks the answer of the other systems')
def test_other_systems_say_what_to_use(capsys):
    assert shortcut.make(console=False) == 2
    assert 'Windows' in capsys.readouterr().err


def test_option_is_known_to_the_launcher():
    opts, rest = launch.parse_args(['--make-shortcut'])
    assert opts['make_shortcut'] and not opts['console'] and rest == []
    opts, _ = launch.parse_args(['--make-shortcut', '--console'])
    assert opts['make_shortcut'] and opts['console']
    assert '--make-shortcut' in launch.USAGE
