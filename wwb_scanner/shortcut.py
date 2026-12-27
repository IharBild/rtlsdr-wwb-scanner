"""V23.6: a shortcut "WWB Scanner" with the program icon, for a program installed with pip on Windows.

The .exe files that pip makes in ``Scripts`` carry the icon of Python and nothing in the package can change that. A
shortcut can carry any icon: ``wwb_scanner-ui --make-shortcut`` puts one on the desktop and in the Start menu, with the
icon the window uses (``ui/pyside/icons/antenna.ico``). The portable build and the macOS app have the icon in the program.
"""
import base64
import os
import re
import subprocess
import sys

NAME = 'WWB Scanner'
ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ui', 'pyside', 'icons', 'antenna.ico')


def _q(text):
    """A string literal of PowerShell: single quotes, a quote inside is doubled. PowerShell ends such a
    string at the curly quotes too (E-5): all five are doubled."""
    return "'" + re.sub("(['\u2018\u2019\u201a\u201b])", r"\1\1", str(text)) + "'"


def powershell_script(target, icon, workdir, description, arguments=''):
    """The PowerShell text that makes the shortcut on the desktop and in the Start menu."""
    lines = [
        '$ws = New-Object -ComObject WScript.Shell',
        "foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {",
        "  $lnk = $ws.CreateShortcut((Join-Path $dir '%s.lnk'))" % NAME,
        '  $lnk.TargetPath = %s' % _q(target),
    ]
    if arguments:
        lines.append('  $lnk.Arguments = %s' % _q(arguments))
    lines += [
        '  $lnk.WorkingDirectory = %s' % _q(workdir),
        '  $lnk.IconLocation = %s' % _q(str(icon) + ',0'),
        '  $lnk.Description = %s' % _q(description),
        '  $lnk.Save()',
        '}',
    ]
    return '\n'.join(lines) + '\n'


def encode_command(script):
    """The form ``powershell -EncodedCommand`` takes: UTF-16 little endian in base64 (no quoting problems)."""
    return base64.b64encode(script.encode('utf-16-le')).decode('ascii')


def target_of(console):
    """(program, arguments): the exe of pip next to this Python, else ``pythonw -m wwb_scanner.ui.launch``."""
    scripts = os.path.dirname(os.path.abspath(sys.executable))
    exe = os.path.join(scripts, 'wwb_scanner-ui.exe' if console else 'wwb_scanner-window.exe')
    if not os.path.isfile(exe):
        exe = os.path.join(scripts, 'Scripts', 'wwb_scanner-ui.exe' if console else 'wwb_scanner-window.exe')
    if os.path.isfile(exe):
        return exe, ''
    py = os.path.join(scripts, 'python.exe' if console else 'pythonw.exe')
    return py, '-m wwb_scanner.ui.launch'


def make(console=False):
    """Makes the shortcut; returns the exit code (0 when made)."""
    if sys.platform != 'win32':
        sys.stderr.write('--make-shortcut is for Windows. The macOS app ("WWB Scanner.app", from the .dmg or '
                         'install-macos.sh) and the portable Windows build already have the icon.\n')
        return 2
    target, arguments = target_of(console)
    script = powershell_script(target, ICON, os.path.dirname(target), 'WWB Scanner', arguments)
    try:
        done = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                               '-EncodedCommand', encode_command(script)],
                              capture_output=True, text=True, errors='replace', timeout=60)
    except (OSError, subprocess.SubprocessError) as exc:
        sys.stderr.write('could not run PowerShell: %s\n' % exc)
        return 1
    if done.returncode != 0:
        sys.stderr.write('the shortcut was not made: %s\n' % (done.stderr.strip() or done.returncode))
        return 1
    sys.stdout.write('Shortcut "%s" made on the desktop and in the Start menu (%s).\n'
                     % (NAME, 'with a console window' if console else 'without a console window'))
    return 0
