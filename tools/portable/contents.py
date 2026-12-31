"""What may go into the portable builds (30.12.2026). WWB Scanner is under GPL v2 only, so nothing in a build
may be under a licence that GPL v2 does not allow beside it:

* parts of Qt that exist only under GPL v3 (Charts, Graphs, Virtual Keyboard, Quick Timeline, Wayland
  Compositor, Lottie ...). The rest of Qt can be used under GPL v2;
* OpenSSL 3 and the run-time hooks of PyInstaller (Apache License 2.0);
* pyrtlsdr (GPL v3);
* the run-time library of Microsoft Visual C++: GPL v2 lets a program use it, but not bring it (msvc.py).

wwb_scanner.spec leaves them out with ``keep()``; build.py and build_macos.py look through the finished
program with ``problems()`` and stop when something is there after all. The list of the Qt libraries says what
is allowed, not what is forbidden: a library that a later Qt adds stays out until somebody has looked at it."""
import os
import re

import msvc

# Libraries of qtbase, qtdeclarative, qtsvg and qtwayland (client) that the program or the parts of Qt Quick it
# uses need: LGPL v3, GPL v2 or GPL v3, as the user of Qt chooses.
QT_LIBRARIES = frozenset('''
    Core Gui Widgets Network DBus Concurrent OpenGL Svg
    Qml QmlCore QmlMeta QmlModels QmlWorkerScript QmlNetwork QmlLocalStorage
    Quick QuickTemplates2 QuickLayouts QuickControls2 QuickControls2Impl QuickControls2Native
    QuickControls2Basic QuickControls2BasicStyleImpl QuickControls2Fusion QuickControls2FusionStyleImpl
    QuickControls2WindowsStyleImpl QuickControls2MacOSStyleImpl
    QuickDialogs2 QuickDialogs2QuickImpl QuickDialogs2Utils LabsFolderListModel
    XcbQpa EglFSDeviceIntegration EglFsKmsSupport EglFsKmsGbmSupport WaylandClient WlShellIntegration
'''.split())

# folders of QML modules: a module is kept when its first folder is allowed and none of UNUSED_QML holds it
QML_FOLDERS = ('QtQuick', 'QtQml', 'QtCore', 'QtNetwork', 'Qt')
# not used by any QML file of the program or of the parts of Qt Quick it uses (21.12.2026: checked in a full run
# of tools/qa_ui.py). Qt/labs/folderlistmodel STAYS: the file dialog fallback of Qt Quick Dialogs imports it
UNUSED_QML = ('QtQuick/Particles', 'QtQuick/Scene2D', 'QtQuick/Scene3D', 'QtQuick/Timeline', 'QtQuick/Pdf',
              'QtQuick/VirtualKeyboard', 'QtQuick/LocalStorage', 'QtQuick/VectorImage', 'QtQuick/Shapes',
              'QtQuick/Effects', 'QtQuick/tooling',
              'QtQuick/Controls/Imagine', 'QtQuick/Controls/Material', 'QtQuick/Controls/Universal',
              'QtQuick/Controls/FluentWinUI3', 'QtQuick/Controls/designer',
              'QtQml/StateMachine', 'QtQml/XmlListModel', 'QtQml/DesignSupport',
              'Qt/labs/animation', 'Qt/labs/assetdownloader', 'Qt/labs/lottieqt', 'Qt/labs/platform',
              'Qt/labs/qmlmodels', 'Qt/labs/settings', 'Qt/labs/sharedimage', 'Qt/labs/synchronizer',
              'Qt/labs/wavefrontmesh', 'Qt/labs/StyleKit')
# folders of plugins: TLS (OpenSSL), the QML debugger, databases, the ones for Qt Designer, Lottie pictures, the
# server side of Wayland
UNUSED_PLUGINS = ('tls', 'qmltooling', 'sqldrivers', 'designer', 'vectorimageformats', 'printsupport',
                  'wayland-graphics-integration-server')
# the texts of Qt itself in the languages of the window (tests check this against i18n._QT_LOCALE)
KEEP_QT_TEXTS = re.compile(r'^qtbase_(ru|pl|uk)\.qm$')
# software OpenGL (Qt Quick draws with Direct3D 11; without a working GPU Windows itself falls back to WARP)
UNUSED_FILES = {'opengl32sw.dll'}
# modules of Python: the program does not go to the network and makes no checksums at run time; hashlib and
# random work without _hashlib
EXCLUDED_MODULES = ('ssl', '_ssl', '_hashlib', 'rtlsdr')

# the library of Visual C++ and the C library of Windows 10 and later (also under the names NumPy gives them)
_MICROSOFT = re.compile(r'^(msvc[pr]|vcruntime|concrt|vcomp|vcamp|vccorlib|mfcm?)\d+.*\.dll$|^ucrtbased?\.dll$|'
                        r'^api-ms-win-.*\.dll$|^d3dcompiler_\d+\.dll$', re.I)
_OPENSSL = re.compile(r'^(lib)?(ssl|crypto)([-.]\d.*)?\.(dll|so|dylib)|^_(ssl|hashlib)\b', re.I)
_OPENSSL_INSIDE = re.compile(rb'OpenSSL [1-9]\.\d+\.\d+')
_QT_FILE = re.compile(r'^(?:lib)?Qt6?(?P<name>[A-Z]\w*?)(?:_debug)?(?:\.dll|\.so(?:\.\d+)*|\.\d*\.?dylib)$')
_QT_FRAMEWORK = re.compile(r'(?:^|/)Qt(?P<name>[A-Z]\w*)\.framework(?:/|$)')
_PYTHON_LIBRARY = re.compile(r'^(libpython3.*|python3\d+\.dll|Python)$')


def qt_library(path):
    """'Charts' for Qt6Charts.dll, libQt6Charts.so.6 and QtCharts.framework/...; None for any other file (also
    for the Python side, QtCore.abi3.so, QtCore.pyd)."""
    path = path.replace('\\', '/')
    m = _QT_FRAMEWORK.search(path)
    if m is None and '.abi3.' not in path:
        m = _QT_FILE.match(path.rsplit('/', 1)[-1])
    return m.group('name') if m else None


def why_not(path):
    """Why this file of a build has to stay out ('' when it may stay)."""
    path = path.replace('\\', '/')
    name = path.rsplit('/', 1)[-1]
    if _OPENSSL.match(name):
        return 'OpenSSL (Apache-2.0)'
    if _MICROSOFT.match(name):
        return 'library of Microsoft: comes with Windows or the Visual C++ Redistributable (msvc.py)'
    if 'virtualkeyboard' in name.lower():
        return 'Qt Virtual Keyboard (GPL-3.0)'
    library = qt_library(path)
    if library is not None and library not in QT_LIBRARIES:
        return 'Qt library that is not in the list'
    if name.lower() in UNUSED_FILES:
        return 'not used'
    if '/translations/' in '/' + path and name.endswith('.qm') and not KEEP_QT_TEXTS.match(name):
        return 'texts of Qt in other languages'
    m = re.search(r'(?:^|/)plugins/([^/]+)/', path)
    if m and 'PySide6' in path and m.group(1) in UNUSED_PLUGINS:
        return 'plugin that is not used'
    m = re.search(r'(?:^|/)PySide6/(?:Qt/)?qml/(.+)', path)
    if m:
        inside = m.group(1)
        if '/' in inside and inside.split('/')[0] not in QML_FOLDERS:
            return 'QML module that is not used'
        if any(inside == q or inside.startswith(q + '/') for q in UNUSED_QML):
            return 'QML module that is not used'
    if re.search(r'(^|/)(rtlsdr|pyrtlsdr-[^/]*)/', path):
        return 'pyrtlsdr (GPL-3.0)'
    return ''


def keep(path):
    return not why_not(path)


def keep_entry(entry):
    """The same for an entry (name, source, kind) of PyInstaller. For a link the source is its target: on macOS
    QtPdf is a link to PySide6/Qt/lib/QtPdf.framework/..., and without its target it breaks the signature of the
    app (found by the second trial build, 30.12.2026)."""
    name, source, kind = entry
    if not keep(name):
        return False
    if kind != 'SYMLINK':
        return True
    folder = os.path.dirname(name.replace('\\', '/'))
    return keep(os.path.normpath(os.path.join(folder, source)))


def is_runtime_hook(name):
    """The run-time hooks of PyInstaller and their helper: Apache-2.0 (its COPYING.txt; the rest of what
    PyInstaller puts into a program is GPL v2 or later with an exception for any program)."""
    return name.startswith(('pyi_rth', '_pyi_rth'))


def problems(folder):
    """Files of a finished program that may not be there: ``['path: reason']``."""
    out = []
    for where, _, names in os.walk(folder):
        for name in names:
            full = os.path.join(where, name)
            path = os.path.relpath(full, folder).replace('\\', '/')
            reason = why_not(path)
            if reason:
                out.append('%s: %s' % (path, reason))
            elif os.path.islink(full) and not os.path.exists(full):
                out.append('%s: link to a file that is not there (%s)' % (path, os.readlink(full)))
            elif _PYTHON_LIBRARY.match(name) and not os.path.islink(full):
                with open(full, 'rb') as fh:            # some builds of Python have OpenSSL built in
                    if _OPENSSL_INSIDE.search(fh.read()):
                        out.append('%s: OpenSSL (Apache-2.0) is built into this Python' % path)
            elif name.lower().endswith(('.pyd', '.dll')):
                with open(full, 'rb') as fh:
                    if msvc.asks_for_renamed(fh.read()):
                        out.append('%s: asks for a renamed Visual C++ library that is not in the build' % path)
    return out
