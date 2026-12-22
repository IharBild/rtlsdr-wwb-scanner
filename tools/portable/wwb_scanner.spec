# -*- mode: python -*-
# V22.5: the portable build (plan of 18.11.2026, stage 4). Run through
# tools/portable/build.py, which also adds the dongle library, the rtl tools,
# the README and makes the zip.
import os
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

HERE = os.path.abspath(SPECPATH)

datas = collect_data_files('wwb_scanner')            # QML, band lists, gain profile
datas += copy_metadata('rtlsdr-wwb-scanner')         # --version, selftest
hidden = collect_submodules('wwb_scanner')           # file handlers etc. are imported lazily
# QtCharts: ui/pyside/graph.py loads the chart types before QML uses them
# V23.2 (macOS app): the dongle library goes in through PyInstaller, so that it is signed with
# the rest of the bundle; it lands in <bundle>/Contents/Frameworks/lib/rtlsdr-scanner, where
# wwb_scanner/dllpath.py looks (sys._MEIPASS). build_macos.py sets WWB_DRIVER_LIB.
driver = []
if sys.platform == 'darwin' and os.environ.get('WWB_DRIVER_LIB'):
    driver = [(os.environ['WWB_DRIVER_LIB'], 'lib/rtlsdr-scanner')]
hidden += ['rtlsdr', 'PySide6.QtCharts', 'PySide6.QtQuickControls2']

a = Analysis(
    [os.path.join(HERE, 'launcher.py')],
    pathex=[],
    binaries=driver,
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    runtime_hooks=[],
    excludes=['tkinter', 'matplotlib', 'IPython', 'pytest', 'PySide6.QtWebEngineCore',
              'PySide6.QtWebEngineWidgets', 'PySide6.QtWebEngineQuick', 'PySide6.Qt3DCore',
              'PySide6.QtMultimedia', 'PySide6.QtPdf', 'PySide6.QtDesigner',
              # V22.6: not used by the program (size report of 18.11). PySide6.QtOpenGL
              # and QtCharts stay: QtQuick and QtCharts need them
              'scipy', 'PySide6.QtOpenGLWidgets'],
    noarchive=False,
)
# PyInstaller takes Qt's whole QML folder and, with it, the libraries of
# modules the program never uses (3D, Graphs, Location, Multimedia, Web...):
# ~450 MB more. The window imports only QtQuick (Controls with the Fusion
# style, Layouts, Dialogs), QtCharts and its own modules; --selftest compiles
# every QML file of the program, so a missing module shows in the build.
import re
UNUSED_QML = ('Qt3D', 'Qt5Compat', 'QtDataVisualization', 'QtGraphs', 'QtLocation', 'QtMultimedia',
              'QtPositioning', 'QtQuick3D', 'QtRemoteObjects', 'QtScxml', 'QtSensors', 'QtTest',
              'QtTextToSpeech', 'QtWebChannel', 'QtWebSockets', 'QtWebView', 'QtWebEngine',
              'QtQuick/Particles', 'QtQuick/Scene2D', 'QtQuick/Scene3D', 'QtQuick/Timeline',
              'QtQuick/VirtualKeyboard', 'QtQuick/LocalStorage', 'QtQuick/VectorImage',
              'QtQuick/Controls/Imagine', 'QtQuick/Controls/Material', 'QtQuick/Controls/Universal',
              'QtQuick/Controls/FluentWinUI3', 'QtQuick/Controls/designer',
              # 21.12.2026: not loaded in a full run of tools/qa_ui.py and not imported by any QML file of the program or
              # of the Qt Quick pieces it uses (Shapes: only Basic/SelectionRectangle.qml, which the program does not
              # use; Effects: only FluentWinUI3). Qt/labs/folderlistmodel STAYS: the file dialog fallback of
              # Qt Quick Dialogs imports it (tests/test_portable_spec_unused_qt.py)
              'QtQuick/Shapes', 'QtQuick/Effects', 'QtQml/StateMachine', 'QtQml/XmlListModel', 'QtQml/DesignSupport',
              'Qt/labs/animation', 'Qt/labs/assetdownloader', 'Qt/labs/platform', 'Qt/labs/qmlmodels',
              'Qt/labs/settings', 'Qt/labs/sharedimage', 'Qt/labs/synchronizer', 'Qt/labs/wavefrontmesh',
              'Qt/labs/StyleKit')
UNUSED_LIB = re.compile(r'Qt6(Quick3D|3D|Graphs|DataVisualization|Location|Multimedia|Positioning|'
                        r'RemoteObjects|Scxml|Sensors|Test|TextToSpeech|WebChannel|WebSockets|WebView|'
                        r'WebEngine|QuickParticles|QuickTimeline|VirtualKeyboard|ShaderTools|Pdf|'
                        r'StateMachine|QuickShapes|QuickEffects|QuickTest|Sql|QuickVectorImage|QmlXmlListModel|QmlDesignSupport|'
                        r'Labs(?!FolderListModel)|'
                        r'Core5Compat|SpatialAudio|QuickControls2(Imagine|Material|'
                        r'Universal|FluentWinUI3))', re.I)
# the Qt texts of the languages of the window that have them (tests check this against i18n._QT_LOCALE)
KEEP_QT_TEXTS = re.compile(r'^qtbase_(ru|pl|uk)\.qm$')
UNUSED_QML_RE = re.compile(r'(^|/)qml/(%s)(/|$)' % '|'.join(re.escape(m) for m in UNUSED_QML))


# V22.6: software OpenGL (Qt Quick draws with Direct3D 11 on Windows; without
# a working GPU Windows itself falls back to WARP) and Qt's TLS with its own
# copy of OpenSSL (Qt does not go to the network here; Python keeps its own
# libssl-3 / libcrypto-3 for HTTPS): 20.6 + ~8 MB
UNUSED_FILES = {'opengl32sw.dll', 'libssl-3-x64.dll', 'libcrypto-3-x64.dll'}


def used(entry):
    dest = entry[0].replace('\\', '/')
    name = dest.rsplit('/', 1)[-1]
    # 21.12.2026: qmltooling = the QML debugger and profiler plugins (not needed in a program that is not debugged)
    if name.lower() in UNUSED_FILES or '/plugins/tls/' in '/' + dest or '/plugins/qmltooling/' in '/' + dest:
        return False
    if UNUSED_QML_RE.search(dest):
        return False
    if UNUSED_LIB.search(name):
        return False
    if '/translations/' in '/' + dest and dest.endswith('.qm'):
        # 17.12.2026 (expert review ARCH-8): the texts of Qt itself that the program loads
        # (ui/pyside/i18n.py _QT_LOCALE: OK / Cancel / Yes of the standard buttons, file dialogs);
        # the others (about 290 files) are not read
        return bool(KEEP_QT_TEXTS.search(name))
    return True


dropped = len(a.binaries) + len(a.datas)
a.binaries = [b for b in a.binaries if used(b)]
a.datas = [d for d in a.datas if used(d)]
print('wwb_scanner.spec: %d unused Qt files left out' % (dropped - len(a.binaries) - len(a.datas)))

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='wwb_scanner',
    console=False,              # a window program; console output goes to data/logs/console.txt
    disable_windowed_traceback=False,
    upx=False,
    # V22.14: the program icon, the same file the window uses
    icon=(None if sys.platform == 'darwin' else
          os.path.join(HERE, '..', '..', 'wwb_scanner', 'ui', 'pyside', 'icons', 'antenna.ico')),
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='WWB-Scanner')

if sys.platform == 'darwin':
    # V23.2: WWB Scanner.app (tools/portable/build_macos.py makes the .dmg). Ad-hoc signed by
    # PyInstaller and again by build_macos.py; not notarized (needs an Apple Developer account).
    app = BUNDLE(
        coll,
        name='WWB Scanner.app',
        icon=os.path.join(HERE, '..', 'macos', 'AppIcon.icns'),
        bundle_identifier='io.github.iharbild.wwb-scanner',
        info_plist={
            'CFBundleName': 'WWB Scanner',
            'CFBundleDisplayName': 'WWB Scanner',
            'CFBundleShortVersionString': os.environ.get('WWB_VERSION', '0'),
            'LSMinimumSystemVersion': os.environ['WWB_MIN_MACOS'],      # build_macos.MIN_MACOS
            'NSHighResolutionCapable': True,
        },
    )
