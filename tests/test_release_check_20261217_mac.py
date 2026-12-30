"""Checks of 17.12.2026 before the release: what can be checked about the Mac without one."""
import os
import struct
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORTABLE = os.path.join(ROOT, 'tools', 'portable')
needs_repo = pytest.mark.skipif(not os.path.isdir(PORTABLE), reason='only in the repository')


def _text(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as fh:
        return fh.read()


# ---------------------------------------------------------------- the menu bar

def test_the_menu_stays_in_the_window_on_a_mac(monkeypatch):
    """Since Qt 6.8 a QML MenuBar becomes the native one on macOS and its background is not drawn:
    the chip of the receiver stands there. CI never showed it (no native menu without a screen)."""
    qt = pytest.importorskip('wwb_scanner.ui.pyside.qt')
    calls = []
    monkeypatch.setattr(qt.QtCore.QCoreApplication, 'setAttribute', staticmethod(lambda *a: calls.append(a)))
    names = qt.QtCore.Qt.ApplicationAttribute
    assert qt.menus_in_window('darwin') is True
    assert (names.AA_DontUseNativeMenuBar, True) in calls
    assert (names.AA_DontUseNativeMenuWindows, True) in calls
    calls.clear()
    assert qt.menus_in_window('win32') is False and qt.menus_in_window('linux') is False
    assert calls == []


@needs_repo
def test_the_attribute_is_set_before_the_application():
    source = _text('wwb_scanner', 'ui', 'pyside', 'main.py')
    body = source[source.index('def run('):]
    assert body.index('qt.menus_in_window()') < body.index('QApplication(argv)')


# ---------------------------------------------------------------- no sleep during a scan

class _Process(object):
    def __init__(self, args, **kw):
        self.args, self.code = args, None
        _Process.made.append(self)

    def poll(self):
        return self.code

    def terminate(self):
        self.code = -15

    def wait(self, timeout=None):
        return self.code


def test_a_scan_keeps_a_mac_awake(monkeypatch):
    from wwb_scanner.scanner import main as m
    _Process.made = []
    monkeypatch.setattr(m.sys, 'platform', 'darwin')
    monkeypatch.setattr(m.subprocess, 'Popen', _Process)
    assert m.keep_awake(True) is True and m.keep_awake(True) is True
    assert len(_Process.made) == 1                                      # one helper, not one per pass
    helper = _Process.made[0]
    assert helper.args == ['/usr/bin/caffeinate', '-i', '-w', str(os.getpid())]
    assert helper.poll() is None
    assert m.keep_awake(False) is True and helper.poll() is not None
    assert m.keep_awake(False) is True                                  # nothing to end: no error


def test_a_mac_without_caffeinate_scans_all_the_same(monkeypatch):
    from wwb_scanner.scanner import main as m

    def missing(*args, **kw):
        raise FileNotFoundError('caffeinate')
    monkeypatch.setattr(m.sys, 'platform', 'darwin')
    monkeypatch.setattr(m.subprocess, 'Popen', missing)
    assert m.keep_awake(True) is False


# ---------------------------------------------------------------- the macOS the app needs

def _macho(cpu, minimum, command=0x32):
    value = (minimum[0] << 16) | (minimum[1] << 8)
    load = (struct.pack('<IIIIII', 0x32, 24, 1, value, value, 0) if command == 0x32
            else struct.pack('<IIII', 0x24, 16, value, value))
    other = struct.pack('<IIII', 0x1d, 16, 0, 0)
    return struct.pack('<IIIIIIII', 0xfeedfacf, cpu, 0, 6, 2, len(load) + 16, 0, 0) + other + load


@pytest.fixture
def build_macos():
    if not os.path.isdir(PORTABLE):
        pytest.skip('only in the repository')
    sys.path.insert(0, PORTABLE)
    try:
        import build_macos as module
    finally:
        sys.path.remove(PORTABLE)
    return module


def test_the_needed_macos_is_read_from_the_library(build_macos, tmpdir):
    thin = tmpdir.join('thin')
    thin.write_binary(_macho(0x0100000c, (14, 4)))
    assert build_macos.macho_min_macos(str(thin), 'arm64') == (14, 4)
    assert build_macos.macho_min_macos(str(thin), 'x86_64') is None
    intel, arm = _macho(0x01000007, (13, 0), command=0x24), _macho(0x0100000c, (14, 4))
    head = struct.pack('>II', 0xcafebabe, 2)
    head += struct.pack('>IIIII', 0x01000007, 3, 64, len(intel), 0)
    head += struct.pack('>IIIII', 0x0100000c, 0, 64 + len(intel), len(arm), 0)
    app = tmpdir.mkdir('WWB Scanner.app').mkdir('QtCore.framework').mkdir('Versions').mkdir('A')
    app.join('QtCore').write_binary(head.ljust(64, b'\0') + intel + arm)
    assert build_macos.qt_min_macos(str(tmpdir.join('WWB Scanner.app')), 'x86_64') == (13, 0)
    assert build_macos.qt_min_macos(str(tmpdir.join('WWB Scanner.app')), 'arm64') == (14, 4)


def test_a_python_too_new_for_the_app_is_found_and_the_label_of_pyside_is_not_believed(build_macos, tmpdir):
    """30.12.2026: the first trial build stopped at libshiboken6, which says 26.0 and runs on macOS 15."""
    frameworks = tmpdir.mkdir('WWB Scanner.app').mkdir('Contents').mkdir('Frameworks')
    frameworks.mkdir('shiboken6').join('libshiboken6.dylib').write_binary(_macho(0x0100000c, (26, 0)))
    frameworks.mkdir('PySide6').join('QtCore.abi3.so').write_binary(_macho(0x0100000c, (26, 0)))
    frameworks.mkdir('numpy').join('core.so').write_binary(_macho(0x0100000c, (14, 0)))
    app = str(tmpdir.join('WWB Scanner.app'))
    assert build_macos.newest_need(app, 'arm64') == ((14, 0), os.path.join('Contents', 'Frameworks', 'numpy', 'core.so'))
    frameworks.join('Python').write_binary(_macho(0x0100000c, (15, 0)))
    assert build_macos.newest_need(app, 'arm64')[0] == (15, 0)


@needs_repo
def test_every_text_names_the_same_oldest_macos(build_macos):
    need = build_macos.MIN_MACOS
    assert "os.environ['WWB_MIN_MACOS']" in _text('tools', 'portable', 'wwb_scanner.spec')
    assert '(%s or newer' % need in _text('tools', 'portable', 'README_MACOS.txt')
    assert 'macOS %s or newer' % need in _text('docs', 'INSTALL.md')
    script = _text('install-macos.sh')
    assert 'macOS %s or newer is needed' % need in script
    assert '<key>LSMinimumSystemVersion</key><string>%s</string>' % need in script


# ---------------------------------------------------------------- a release without a Mac

@needs_repo
def test_runs_that_got_no_mac_are_started_again():
    retry = _text('.github', 'workflows', 'retry-macos.yml')
    for workflow in ('portable.yml', 'v4-fixes.yml'):
        name = _text('.github', 'workflows', workflow).splitlines()[0].split('name: ', 1)[1]
        assert '"%s"' % name in retry, name
    assert 'run_attempt < 10' in retry and 'runner_name' in retry and '/rerun' in retry
    assert 'actions: write' in retry


@needs_repo
def test_the_files_of_a_release_can_be_made_later():
    wf = _text('.github', 'workflows', 'portable.yml')
    assert 'release_tag:' in wf
    assert wf.count("ref: ${{ inputs.release_tag || github.sha }}") == 3         # the programs, their source code
    assert wf.count("if: github.event_name == 'release' || inputs.release_tag != ''") == 4
