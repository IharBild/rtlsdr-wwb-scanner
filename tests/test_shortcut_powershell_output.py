"""--make-shortcut reads what PowerShell prints. A Russian Windows prints in cp866; in UTF-8 mode
(the default of Python 3.15) decoding that was a traceback instead of the message."""
import subprocess
import sys

from wwb_scanner import shortcut


def test_output_in_another_code_page_is_a_message(monkeypatch, capsys):
    real_run = subprocess.run

    def powershell(cmd, **kw):
        child = 'import sys; sys.stderr.buffer.write(bytes([0xae, 0xe8, 0xa8, 0xa1])); sys.exit(1)'
        return real_run([sys.executable, '-c', child], **kw)

    monkeypatch.setattr(shortcut.subprocess, 'run', powershell)
    monkeypatch.setattr(shortcut.sys, 'platform', 'win32')
    code = shortcut.make()
    monkeypatch.undo()
    assert code == 1
    assert 'the shortcut was not made' in capsys.readouterr().err
