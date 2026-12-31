# -*- mode: python -*-
# V22.5: the portable build (plan of 18.11.2026, stage 4). Run through
# tools/portable/build.py, which also adds the dongle library, the rtl tools,
# the README and makes the zip.
import os
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

HERE = os.path.abspath(SPECPATH)
sys.path.insert(0, HERE)
import contents                                      # what may go into the build, and why
import msvc                                          # Visual C++: the library of the system

datas = collect_data_files('wwb_scanner')            # QML, band lists, gain profile
datas += copy_metadata('rtlsdr-wwb-scanner')         # --version, selftest
hidden = collect_submodules('wwb_scanner')           # file handlers etc. are imported lazily
# V23.2 (macOS app): the dongle library goes in through PyInstaller, so that it is signed with
# the rest of the bundle; it lands in <bundle>/Contents/Frameworks/lib/rtlsdr-scanner, where
# wwb_scanner/dllpath.py looks (sys._MEIPASS). build_macos.py sets WWB_DRIVER_LIB.
driver = []
if sys.platform == 'darwin' and os.environ.get('WWB_DRIVER_LIB'):
    driver = [(os.environ['WWB_DRIVER_LIB'], 'lib/rtlsdr-scanner')]
hidden += ['PySide6.QtQuickControls2']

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
              # V22.6: not used by the program (size report of 18.11)
              'scipy', 'PySide6.QtOpenGLWidgets', *contents.EXCLUDED_MODULES],
    noarchive=False,
)
# PyInstaller takes Qt's whole QML folder and, with it, the libraries of modules the program never uses:
# ~450 MB more, some of them under GPL v3 only. contents.py says what stays; --selftest compiles every QML
# file of the program, so a missing module shows in the build.
dropped = len(a.binaries) + len(a.datas)
a.binaries = [b for b in a.binaries if contents.keep_entry(b)]
a.datas = [d for d in a.datas if contents.keep_entry(d)]
if sys.platform == 'win32':
    a.binaries = msvc.use_system_names(a.binaries, os.path.join(workpath, 'visual_cpp'))
print('wwb_scanner.spec: %d files left out' % (dropped - len(a.binaries) - len(a.datas)))
# launcher.py does the little the run-time hooks did for this program
a.scripts = [s for s in a.scripts if not contents.is_runtime_hook(s[0])]
a.pure = [m for m in a.pure if not contents.is_runtime_hook(m[0])]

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
