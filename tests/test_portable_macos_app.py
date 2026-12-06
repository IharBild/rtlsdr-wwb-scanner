"""V23.2: the macOS app (.app in a .dmg, tools/portable, built by PyInstaller in CI).

Nothing here runs on a Mac or builds the app: the checks cover the program's own rules for the
frozen macOS app and read the build files. What the build does is checked by the CI job
"macOS app" (.github/workflows/portable.yml).
"""
import io
import os
import sys

import pytest

from wwb_scanner import dllpath, paths, portable

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PORTABLE = os.path.join(ROOT, 'tools', 'portable')
needs_repo = pytest.mark.skipif(not os.path.isdir(PORTABLE),
                                reason='repository layout only (the qa-kit has no build files)')


def _text(*parts):
    with io.open(os.path.join(ROOT, *parts), encoding='utf-8') as f:
        return f.read()


@pytest.fixture
def fresh(monkeypatch):
    monkeypatch.setattr(portable, '_state', {'portable': None, 'data': None, 'why': None})
    monkeypatch.delenv(paths.ENV_VAR, raising=False)
    yield
    paths.set_data_dir(None)


def _frozen_app(monkeypatch, tmpdir):
    """The layout of the app: WWB Scanner.app/Contents/MacOS/wwb_scanner."""
    exe = tmpdir.ensure('WWB Scanner.app', 'Contents', 'MacOS', 'wwb_scanner')
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(sys, 'executable', str(exe))
    monkeypatch.setattr(sys, 'platform', 'darwin')
    monkeypatch.setenv('HOME', str(tmpdir.join('home')))
    monkeypatch.setenv('USERPROFILE', str(tmpdir.join('home')))     # Windows runs these tests too
    return str(tmpdir.join('WWB Scanner.app'))


# ------------------------------------------------------ data stay out of the app

def test_the_mac_app_keeps_its_data_in_the_home_folder_not_in_the_bundle(fresh, monkeypatch, tmpdir):
    bundle = _frozen_app(monkeypatch, tmpdir)
    data = portable.setup()
    assert data == paths.data_dir()
    assert not data.startswith(bundle)                  # a bundle is signed and is replaced on update
    assert data == os.path.join(str(tmpdir.join('home')), 'wwb_scanner_data')
    assert not os.path.exists(os.path.join(bundle, 'Contents', 'MacOS', 'data'))
    assert portable.is_portable()                       # it is still the frozen program
    assert 'macOS' in portable.note()


def test_the_users_data_folder_still_wins_in_the_mac_app(fresh, monkeypatch, tmpdir):
    _frozen_app(monkeypatch, tmpdir)
    monkeypatch.setenv(paths.ENV_VAR, str(tmpdir.join('mine')))
    assert portable.setup() == str(tmpdir.join('mine'))
    assert 'WWB_SCANNER_DATA' in portable.note()


def test_the_windows_portable_build_is_unchanged(fresh, monkeypatch, tmpdir):
    exe = tmpdir.ensure('WWB-Scanner', 'wwb_scanner.exe')
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(sys, 'executable', str(exe))
    monkeypatch.setattr(sys, 'platform', 'win32')
    assert portable.setup() == os.path.join(os.path.dirname(str(exe)), 'data')
    assert portable.note() is None


def test_a_frozen_program_outside_an_app_bundle_keeps_its_data_next_to_it(fresh, monkeypatch, tmpdir):
    """The rule is about the .app layout, not about macOS alone (the tests of V22.5 run on a Mac)."""
    exe = tmpdir.ensure('WWB-Scanner', 'wwb_scanner')
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(sys, 'executable', str(exe))
    monkeypatch.setattr(sys, 'platform', 'darwin')
    assert not portable.in_mac_app()
    assert portable.setup() == os.path.join(os.path.dirname(str(exe)), 'data')


# ----------------------------------------------- the dongle library inside the app

def test_the_library_inside_the_app_is_found_when_prefix_does_not_hold_it(monkeypatch, tmpdir):
    """PyInstaller: the files are in sys._MEIPASS (Contents/Frameworks in the app)."""
    inside = tmpdir.ensure('meipass', 'lib', 'rtlsdr-scanner', 'librtlsdr.dylib')
    monkeypatch.setattr(dllpath.sys, 'platform', 'darwin')
    monkeypatch.setattr(dllpath.sys, 'prefix', str(tmpdir.join('elsewhere')))
    monkeypatch.setattr(dllpath.sys, '_MEIPASS', str(tmpdir.join('meipass')), raising=False)
    for name in ('rtlsdr.librtlsdr', 'pyrtlsdrlib'):
        monkeypatch.setitem(sys.modules, name, None)
        monkeypatch.delitem(sys.modules, name)
    assert dllpath.prepare() == str(inside.dirpath())


# ------------------------------------------------------------- the build files

@needs_repo
def test_the_spec_makes_a_bundle_on_macos_and_takes_the_library_from_the_build():
    spec = _text('tools', 'portable', 'wwb_scanner.spec')
    assert "sys.platform == 'darwin'" in spec
    assert 'BUNDLE(' in spec and 'WWB Scanner.app' in spec
    assert 'WWB_DRIVER_LIB' in spec and 'lib/rtlsdr-scanner' in spec
    assert 'NSHighResolutionCapable' in spec
    assert 'AppIcon.icns' in spec


@needs_repo
def test_build_script_signs_checks_and_makes_a_dmg():
    script = _text('tools', 'portable', 'build_macos.py')
    for needed in ('codesign', '--selftest', 'hdiutil', 'lipo', '.sha256', 'LICENSE'):
        assert needed in script, needed
    sys.path.insert(0, PORTABLE)
    try:
        import build_macos
    finally:
        sys.path.remove(PORTABLE)
    assert build_macos.dmg_name('23.2.0', 'arm64') == 'WWB-Scanner-23.2.0-mac-arm64.dmg'
    assert build_macos.dmg_name('23.2.0', 'x86_64') == 'WWB-Scanner-23.2.0-mac-intel.dmg'


@needs_repo
def test_the_readme_in_the_dmg_says_how_to_open_an_unsigned_app():
    readme = _text('tools', 'portable', 'README_MACOS.txt')
    assert 'xattr -dr com.apple.quarantine' in readme
    assert 'Applications' in readme
    assert 'DC' in readme                               # no DC voltage on the antenna cable
    assert 'wwb_scanner_data' in readme


@needs_repo
def test_ci_builds_the_app_on_both_kinds_of_mac_and_keeps_the_dmg():
    wf = _text('.github', 'workflows', 'portable.yml')
    assert 'macos-latest' in wf and 'macos-15-intel' in wf
    assert 'build_macos.py' in wf
    assert '.dmg' in wf and 'upload-artifact' in wf


@needs_repo
def test_the_window_picks_the_mac_monospace_font_for_qt6_and_qt5_names():
    """Qt 6 reports Qt.platform.os as "macos" ("osx" in Qt 5); the first CI run on a Mac
    showed Qt's warning about the missing family "Monospace" in the self-test."""
    qml = _text('wwb_scanner', 'ui', 'pyside', 'qml', 'main.qml')
    line = [l for l in qml.splitlines() if 'property string monoFont' in l][0]
    assert "'macos'" in line and "'osx'" in line and "'Menlo'" in line


def test_the_selftest_does_not_count_qts_font_warnings_of_the_offscreen_platform():
    pytest.importorskip('wwb_scanner.ui.pyside.qt')
    from wwb_scanner.ui import selftest
    assert selftest.is_offscreen_font_warning(
        'WARNING: Populating font family aliases took 104 ms. Replace uses of missing font '
        'family "Monospace" with one that exists to avoid this cost.')
    assert selftest.is_offscreen_font_warning('QFontDatabase: Cannot find font directory')
    assert not selftest.is_offscreen_font_warning('main.qml:5:1: Type Foo unavailable')
