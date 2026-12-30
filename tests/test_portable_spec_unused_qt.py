"""What goes into the portable builds (tools/portable/contents.py): nothing under a licence that GPL v2 does not
allow beside it (30.12.2026), and everything the window needs (21.12.2026, measured in a full run of tools/qa_ui.py
under LD_DEBUG)."""
import os
import re
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORTABLE = os.path.join(ROOT, 'tools', 'portable')
QML = os.path.join(ROOT, 'wwb_scanner', 'ui', 'pyside', 'qml')

if not os.path.isdir(PORTABLE):                     # qa-kit: no repository files
    pytest.skip('repository layout only', allow_module_level=True)


def _module(name):
    sys.path.insert(0, PORTABLE)
    try:
        return __import__(name)
    finally:
        sys.path.remove(PORTABLE)


contents, licences = _module('contents'), _module('licences')


def _names(library):
    """The file of a Qt library in the wheels of the three systems."""
    return ['PySide6/Qt6%s.dll' % library, 'PySide6/Qt/lib/libQt6%s.so.6' % library,
            'PySide6/Qt/lib/Qt%s.framework/Versions/A/Qt%s' % (library, library),
            'PySide6/Qt/lib/Qt%s.framework/Resources' % library]


def test_the_program_imports_nothing_that_is_left_out():
    bad = []
    for name in os.listdir(QML):
        if name.endswith('.qml'):
            for line in open(os.path.join(QML, name), encoding='utf-8'):
                m = re.match(r'\s*import\s+(Qt[A-Za-z0-9_.]*)', line)
                if m and not contents.keep('PySide6/Qt/qml/%s/qmldir' % m.group(1).replace('.', '/')):
                    bad.append((name, m.group(1)))
    assert not bad


def test_the_file_dialog_fallback_keeps_what_it_imports():
    """Qt Quick Dialogs (quickimpl FileDialog.qml / FolderDialog.qml) import Qt.labs.folderlistmodel when no native
    dialog is used."""
    assert contents.keep('PySide6/qml/Qt/labs/folderlistmodel/qmldir')
    assert all(map(contents.keep, _names('LabsFolderListModel')))


def test_the_libraries_the_window_loads_stay():
    needed = ['Core', 'DBus', 'Gui', 'Network', 'OpenGL', 'Qml', 'QmlCore',
              'QmlMeta', 'QmlModels', 'QmlWorkerScript', 'Quick', 'QuickControls2', 'QuickControls2Basic',
              'QuickControls2BasicStyleImpl', 'QuickControls2Fusion', 'QuickControls2FusionStyleImpl',
              'QuickControls2Impl', 'QuickDialogs2', 'QuickDialogs2QuickImpl', 'QuickDialogs2Utils', 'QuickLayouts',
              'QuickTemplates2', 'Svg', 'Widgets', 'LabsFolderListModel']
    assert not [n for lib in needed for n in _names(lib) if not contents.keep(n)]


@pytest.mark.parametrize('library', [
    # GPL v3 only (doc.qt.io/qt-6/licensing.html)
    'Charts', 'ChartsQml', 'Graphs', 'GraphsWidgets', 'DataVisualization', 'Quick3D', 'Quick3DPhysics',
    'VirtualKeyboard', 'VirtualKeyboardQml', 'QuickTimeline', 'QuickTimelineBlendTrees', 'WaylandCompositor', 'Lottie',
    'HttpServer', 'NetworkAuth', 'QmlCompiler',
    # not used
    'Multimedia', 'Location', 'WebEngineCore', 'Pdf', 'ShaderTools', 'QuickShapes', 'QuickEffects', 'QuickVectorImage',
    'StateMachine', 'QuickTest', 'Sql', 'QmlXmlListModel', 'LabsPlatform', 'LabsSettings',
    'SomethingNewInQt7'])
def test_other_libraries_of_qt_stay_out(library):
    assert not [n for n in _names(library) if contents.keep(n)]


@pytest.mark.parametrize('path', [
    'PySide6/Qt/qml/QtGraphs2D/impl/libqtgraphs2dimplplugin.so', 'PySide6/qml/QtCharts/qmldir',
    'PySide6/qml/QtQuick/VirtualKeyboard/qmldir', 'PySide6/Qt/qml/QtQuick/Timeline/qmldir',
    'PySide6/Qt/plugins/platforminputcontexts/libqtvirtualkeyboardplugin.so',
    'PySide6/plugins/platforminputcontexts/qtvirtualkeyboardplugin.dll',
    'PySide6/Qt/plugins/tls/libqopensslbackend.so', 'PySide6/plugins/vectorimageformats/qlottievectorimage.dll',
    'libssl-3.dll', 'libcrypto-3.dll', 'PySide6/libcrypto-3-x64.dll', 'libssl.so.3', 'libcrypto.3.dylib',
    'libssl.dylib', '_ssl.pyd', 'python3.15/lib-dynload/_hashlib.cpython-315-darwin.so',
    'rtlsdr/__init__.py', 'pyrtlsdr-0.5.2.dist-info/METADATA', 'PySide6\\opengl32sw.dll'])
def test_what_gpl2_does_not_allow_stays_out(path):
    assert contents.why_not(path)


@pytest.mark.parametrize('path', [
    'PySide6/QtCore.abi3.so', 'PySide6/QtQuick.pyd', 'PySide6/Qt/plugins/platforms/libqcocoa.dylib',
    'PySide6/plugins/platforms/qwindows.dll', 'PySide6/plugins/imageformats/qico.dll', 'rtlsdr.dll', 'Scripts/airspy.dll',
    'lib/rtlsdr-scanner/librtlsdr.dylib', 'wwb_scanner/ui/pyside/qml/PlotView.qml', 'python315.dll',
    'PySide6/qml/QtQuick/Controls/Fusion/Button.qml', 'PySide6/Qt/qml/QtQml/Models/qmldir', 'PySide6/Qt/qml/jsroot.qmltypes',
    'PySide6/translations/qtbase_pl.qm', '_socket.pyd', 'usb-driver/wwb_usb_driver.exe'])
def test_what_the_program_needs_stays(path):
    assert contents.why_not(path) == ''


def test_a_finished_program_is_looked_through(tmp_path):
    for name, data in (('_internal/PySide6/Qt6Core.dll', b''), ('_internal/PySide6/Qt6Charts.dll', b''),
                       ('_internal/python315.dll', b'no crypto here'), ('app/libpython3.15.dylib', b'..OpenSSL 3.5.9 29 Sep 2026..')):
        p = tmp_path.joinpath(*name.split('/'))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    found = sorted(contents.problems(str(tmp_path)))
    assert [f.split(':')[0] for f in found] == ['_internal/PySide6/Qt6Charts.dll', 'app/libpython3.15.dylib']


def test_links_to_left_out_libraries_stay_out():
    """macOS: PyInstaller makes a link with the short name for every library in a framework."""
    lib = 'PySide6/Qt/lib/Qt%s.framework/Versions/A/Qt%s'
    assert not contents.keep_entry(('QtPdf', lib % ('Pdf', 'Pdf'), 'SYMLINK'))
    assert not contents.keep_entry(('PySide6/QtCharts', '../' + lib % ('Charts', 'Charts'), 'SYMLINK'))
    assert contents.keep_entry(('QtCore', lib % ('Core', 'Core'), 'SYMLINK'))
    assert contents.keep_entry(('PySide6/Qt/lib/QtCore.framework/Versions/Current', 'A', 'SYMLINK'))
    assert contents.keep_entry(('Python', 'Python.framework/Versions/3.15/Python', 'SYMLINK'))
    assert contents.keep_entry(('QtCore', '/home/me/rtlsdr/QtCore', 'BINARY'))          # only a link has a target


@pytest.mark.skipif(sys.platform == 'win32', reason='links')
def test_a_link_to_nothing_stops_the_build(tmp_path):
    (tmp_path / 'there').write_text('x')
    os.symlink('there', str(tmp_path / 'good'))
    os.symlink('PySide6/Qt/lib/gone', str(tmp_path / 'QtPdf'))
    assert contents.problems(str(tmp_path)) == [
        'QtPdf: link to a file that is not there (PySide6/Qt/lib/gone)']


def test_the_run_time_hooks_of_pyinstaller_stay_out():
    assert contents.is_runtime_hook('pyi_rth_pyside6') and contents.is_runtime_hook('_pyi_rth_utils.qt')
    assert not contents.is_runtime_hook('pyiboot01_bootstrap') and not contents.is_runtime_hook('launcher')
    with open(os.path.join(PORTABLE, 'wwb_scanner.spec'), encoding='utf-8') as f:
        spec = f.read()
    assert spec.count('contents.is_runtime_hook') == 2 and spec.count('contents.keep_entry') == 2


def test_the_launcher_does_what_the_qt_hook_did(tmp_path):
    launcher = _module('launcher')
    assert launcher.qt_folders(str(tmp_path)) == {}
    (tmp_path / 'PySide6' / 'plugins').mkdir(parents=True)                      # Windows
    assert launcher.qt_folders(str(tmp_path))['QT_PLUGIN_PATH'] == str(tmp_path / 'PySide6' / 'plugins')
    (tmp_path / 'PySide6' / 'Qt' / 'plugins').mkdir(parents=True)               # Linux, macOS
    got = launcher.qt_folders(str(tmp_path))
    assert got['QT_PLUGIN_PATH'] == str(tmp_path / 'PySide6' / 'Qt' / 'plugins')
    assert got['QML_IMPORT_PATH'] == got['QML2_IMPORT_PATH'] == str(tmp_path / 'PySide6' / 'Qt' / 'qml')


# ------------------------------------------------------- licences and sources

def test_every_text_the_notices_name_goes_into_the_build(tmp_path, monkeypatch):
    fake = tmp_path / 'text.txt'
    fake.write_text('licence')
    monkeypatch.setattr(licences, 'python_licence', lambda: str(fake))
    monkeypatch.setattr(licences, 'of_package', lambda package: [(package + '-LICENSE.txt', str(fake))])
    with open(licences.FILES['THIRD-PARTY-NOTICES.txt'], encoding='utf-8') as f:
        notices = f.read()
    names = licences.write(str(tmp_path / 'out'), windows=True)
    assert sorted(os.listdir(str(tmp_path / 'out'))) == names
    named = set(re.findall(r'\b(?:COPYING|LICENSE)\.[\w.-]*\w|\b[\w.-]+\.txt\b', notices))
    missing = named - set(names) - {'THIRD-PARTY-NOTICES.txt'}
    assert named and not missing, missing
    for words in ('Matthew Reid', 'Qt Company', 'Python Software Foundation', 'NumPy', 'Batard', 'Stoatworks'):
        assert words in notices, words


def test_the_licence_texts_of_the_installed_packages_are_found():
    pytest.importorskip('numpy')
    assert any('license' in name.lower() for name, _ in licences.of_package('numpy'))
    with pytest.raises(Exception):
        licences.of_package('no-such-package-here')


def test_the_sources_are_those_of_the_parts_in_the_build():
    sources = _module('collect_sources')
    with open(os.path.join(ROOT, 'constraints.txt'), encoding='utf-8') as f:
        assert 'pyside6-essentials==%s ;' % sources.QT in f.read()
    revisions = {name: rev for name, _, rev in sources.SOURCES}
    assert all(re.fullmatch('[0-9a-f]{40}', r) for r in revisions.values())
    for script, names in (('rtlsdr-scanner-v10/source/build_all.sh', ('rtl-sdr-blog', 'libusb')),
                          ('winusb-helper/build_all.sh', ('libwdi',))):
        with open(os.path.join(ROOT, 'drivers', *script.split('/')), encoding='utf-8') as f:
            text = f.read()
        for name in names:
            assert revisions[name] in text, (script, name)
