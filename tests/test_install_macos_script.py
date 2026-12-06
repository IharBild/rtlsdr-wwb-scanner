"""V23.2: one-command installer for macOS (install-macos.sh), Apple silicon and Intel.

Nothing here runs on a Mac: the checks read the script and the CMake file. What the
script does on a real Mac is checked by the CI job "Installer (macOS)".
"""
import io
import os
import re
import shutil
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(ROOT, 'install-macos.sh')
CMAKE = os.path.join(ROOT, 'drivers', 'rtlsdr-scanner-v8', 'CMakeLists.txt')
ICON = os.path.join(ROOT, 'tools', 'macos', 'AppIcon.icns')

pytestmark = pytest.mark.skipif(not os.path.isdir(os.path.join(ROOT, 'drivers')),
                                reason='repository layout only (the qa-kit has no installer)')


def _text(path):
    with io.open(path, encoding='utf-8') as f:
        return f.read()


def _code(path):
    """The file without comment lines."""
    return '\n'.join(l for l in _text(path).splitlines() if not l.lstrip().startswith('#'))


@pytest.mark.skipif(sys.platform == 'win32' or not shutil.which('bash'),
                    reason='no real bash (on Windows `bash` is the WSL stub)')
def test_script_is_valid_bash():
    r = subprocess.run(['bash', '-n', SCRIPT], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       universal_newlines=True)
    assert r.returncode == 0, r.stdout


def test_script_stops_on_errors_and_asks_for_no_admin_rights():
    text = _text(SCRIPT)
    code = _code(SCRIPT)
    assert text.startswith('#!/bin/bash')
    assert re.search(r'^set -euo pipefail$', text, re.M)
    assert not re.search(r'\bsudo\b', code)          # everything stays in the user's folders
    assert not re.search(r'\bbrew\b', code)          # Homebrew is not needed


def test_script_handles_both_architectures_and_checks_what_it_downloads():
    code = _code(SCRIPT)
    assert 'arm64' in code and 'x86_64' in code
    assert 'xcode-select' in code                    # the compiler comes with Command Line Tools
    # libusb is the same release as in the Windows DLL, pinned by checksum
    assert 'LIBUSB_VERSION=1.0.30' in code
    assert re.search(r'LIBUSB_SHA256=[0-9a-f]{64}\b', code)
    assert 'shasum -a 256' in code


def test_script_links_libusb_statically_and_proves_it():
    code = _code(SCRIPT)
    assert '--disable-shared' in code and '--enable-static' in code
    assert '-DLIBUSB_ROOT=' in code
    assert 'otool -L' in code                        # no library outside the system is needed


def test_script_can_be_rerun_and_undone():
    code = _code(SCRIPT)
    assert '--uninstall' in code
    assert 'wwb_scanner_data' in code                # said to stay untouched on uninstall
    assert 'wwb_scanner-ui --selftest' in code or '--selftest' in code


def test_cmake_can_use_a_static_libusb_without_pkg_config():
    cmake = _text(CMAKE)
    assert 'LIBUSB_ROOT' in cmake
    assert 'libusb-1.0.a' in cmake
    for framework in ('IOKit', 'CoreFoundation', 'Security'):
        assert framework in cmake                    # what libusb needs on macOS
    assert 'pkg_check_modules' in cmake              # the system libusb path stays


def test_app_icon_is_an_icns_file():
    with open(ICON, 'rb') as f:
        head = f.read(8)
    assert head[:4] == b'icns'
    assert int.from_bytes(head[4:8], 'big') == os.path.getsize(ICON)
