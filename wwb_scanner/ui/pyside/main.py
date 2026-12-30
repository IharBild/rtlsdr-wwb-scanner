# Copyright (c) 2019-2021 Matthew Reid. Changed since 2026-11-04 by IharBild and contributors, see CHANGELOG.md.
# SPDX-License-Identifier: GPL-2.0-only
import os
import sys
from pathlib import Path

from wwb_scanner import crash_trace, log_config
# V22.0: the log file is opened in run() (data folder known then), not on import
log_config.setup(use_console=True, use_file=False)

import logging
logger = logging.getLogger()

from wwb_scanner.ui.pyside import qt
from wwb_scanner.ui.pyside.qt import QtCore, QtGui, QtQml, QApplication

from wwb_scanner.ui.pyside import get_resource_filename
from wwb_scanner.ui.pyside import device_config, graph, scanner

def apply_style():
    """Fusion style for Qt Quick Controls 2: compact desktop controls that
    take all colours from the window palette (main.qml, dark/light).
    QQuickStyle affects only Controls 2; the QT_QUICK_CONTROLS_STYLE variable
    is also read by Controls 1 (file dialogs), which has no Fusion and warns.
    A style given in QT_QUICK_CONTROLS_STYLE wins."""
    apply_default_font()
    apply_fonts()
    if os.environ.get('QT_QUICK_CONTROLS_STYLE'):
        return
    if not qt.set_quick_style('Fusion'):
        os.environ['QT_QUICK_CONTROLS_STYLE'] = 'Fusion'

FONT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fonts')


def apply_fonts():
    """Inter for the window and JetBrains Mono for numbers (Theme.qml), both
    shipped with the program (SIL OFL 1.1, fonts/OFL-*.txt). A file that can
    not be loaded leaves the font of the system."""
    loaded = set()
    for name in sorted(os.listdir(FONT_PATH) if os.path.isdir(FONT_PATH) else []):
        if not name.endswith('.ttf'):
            continue
        ident = QtGui.QFontDatabase.addApplicationFont(os.path.join(FONT_PATH, name))
        if ident < 0:
            logging.getLogger(__name__).warning('font %s could not be loaded', name)
        else:
            loaded.update(QtGui.QFontDatabase.applicationFontFamilies(ident))
    if 'Inter' in loaded:
        font = QtGui.QGuiApplication.font()
        font.setFamily('Inter')
        QtGui.QGuiApplication.setFont(font)


def apply_default_font():
    """V23: on macOS the default font of a Qt platform may be a name that does
    not exist there ("Sans Serif": the offscreen platform in CI); Qt warns
    about it when the window loads. Only that case is changed."""
    if sys.platform != 'darwin':
        return
    font = QtGui.QGuiApplication.font()
    if font.family() == 'Sans Serif':
        font.setFamily('Helvetica')
        QtGui.QGuiApplication.setFont(font)

def register_qml_types():
    from wwb_scanner.ui.pyside import textsize
    textsize.register_qml_types()
    from wwb_scanner.ui.pyside import status
    status.register_qml_types()
    device_config.register_qml_types()
    graph.register_qml_types()
    from wwb_scanner.ui.pyside import plot_item
    plot_item.register_qml_types()
    scanner.register_qml_types()
    from wwb_scanner.ui.pyside import bands_qt
    bands_qt.register_qml_types()
    from wwb_scanner.ui.pyside import aids
    aids.register_qml_types()
    from wwb_scanner.ui.pyside import hatch_item
    hatch_item.register_qml_types()
    from wwb_scanner.ui.pyside import usb_driver_qt
    usb_driver_qt.register_qml_types()
    from wwb_scanner.ui.pyside import i18n
    i18n.register_qml_types()

QML_PATH = get_resource_filename('qml')
# V22.14: the program icon (the antenna; the .svg next to it is the source; V23.6: brighter, was "bars")
ICON_PATH = get_resource_filename('icons') / 'antenna.ico'
APP_ID = 'rtlsdr-wwb-scanner.wwb_scanner'


def apply_icon(app):
    """Window and taskbar icon. On Windows a program started by Python also
    needs its own application id, or the taskbar shows the icon of Python."""
    if sys.platform == 'win32':
        try:
            import ctypes
            set_id = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
            set_id.argtypes = [ctypes.c_wchar_p]
            set_id.restype = ctypes.c_long
            set_id(APP_ID)
        except Exception:
            logger.debug('application id not set', exc_info=True)
    icon = QtGui.QIcon(str(ICON_PATH))
    if not ICON_PATH.is_file() or icon.isNull():
        logger.warning('the program icon %s was not loaded', ICON_PATH)
        return False
    app.setWindowIcon(icon)
    return True

ORG_NAME = 'rtlsdr-wwb-scanner'
APP_NAME = 'wwb_scanner'


def version_label(version):
    """'23.0.0' -> 'V23.0', '23.1.2' -> 'V23.1.2' (V23.1: the title of the window).
    Anything that is not a plain release number (an uninstalled copy gives
    'unknown', a development build '23.0.0.dev1') gives '' or is kept as it is:
    a number must never be made up."""
    text = str(version or '').strip()
    parts = text.split('.')
    if not text or text == 'unknown' or not all(p.isdigit() for p in parts[:3]) or len(parts) < 2:
        return ''
    if len(parts) == 3 and parts[2] == '0':
        parts = parts[:2]
    return 'V' + '.'.join(parts)


def _program_version():
    try:
        import wwb_scanner
        return wwb_scanner.__version__
    except Exception:
        return None


def set_app_version(app, version=None):
    """Put the version of the installed package on the application; the
    window shows it after its name (``Qt.application.version`` in main.qml)."""
    if version is None:
        import wwb_scanner
        version = wwb_scanner.__version__
    # "no version" is one space, not '': Qt on Windows and macOS replaces an
    # empty (null) version by the version of the executable (python.exe says
    # "3.13.x"), and the title would show that as the program's version
    app.setApplicationVersion(version_label(version) or ' ')


def setup_settings(org=ORG_NAME, app_name=APP_NAME, migrate=None):
    """V22.0 (audit 16.11, item 1): the window settings (scan and device
    settings, presets, bands, theme, folders) in an INI file in the data
    folder (wwb_scanner/paths.py), not in the Windows registry: they move
    with the data folder (portable program on a USB stick, second PC) and
    the future web interface can read them.

    The first time, everything the earlier versions stored in the registry
    (Linux: ~/.config) is copied into the file; the registry is not changed,
    so an earlier version still finds its settings. Call after the
    organization and application names are set and before QML is loaded.
    Returns the path of the INI file.

    V22.5: the portable build does not copy (``migrate`` None: copy unless
    portable): a USB stick should not take the settings of each PC."""
    from wwb_scanner import paths
    if migrate is None:
        from wwb_scanner import portable
        migrate = not portable.is_portable()
    S = QtCore.QSettings
    S.setPath(S.Format.IniFormat, S.Scope.UserScope, paths.data_dir(create=True))
    S.setDefaultFormat(S.Format.IniFormat)
    ini = S(S.Format.IniFormat, S.Scope.UserScope, org, app_name)
    path = os.path.normpath(ini.fileName())     # Qt gives / on Windows too
    if migrate and not ini.allKeys():
        native = S(S.Format.NativeFormat, S.Scope.UserScope, org, app_name)
        keys = [k for k in native.allKeys()]
        if keys:
            for k in keys:
                ini.setValue(k, native.value(k))
            ini.sync()
            logger.info('window settings copied from %s to %s (%d values)',
                        os.path.normpath(native.fileName()), path, len(keys))
    return path


def show_window(win):
    """14.12.2026: the window of main.qml is visible from the start (``visible: true``) and puts back its
    saved place and state in Component.onCompleted. A later ``win.show()`` took a maximized window back to
    the ordinary state, so it always opened small. Show it only if it is not shown yet."""
    if not win.isVisible():
        win.show()


def install_error_hooks():
    """V18.1: an error nobody caught (in a button handler, a file dialog,
    a background thread) used to show only in the console, or nowhere.
    Now it goes to the status line, the error dialog and the log file."""
    import logging
    import threading
    log = logging.getLogger('wwb_scanner.ui')
    old = sys.excepthook

    def hook(etype, value, tb):
        if issubclass(etype, KeyboardInterrupt):
            return old(etype, value, tb)
        try:
            log.error('Unexpected error: %s: %s (details in the log file)', etype.__name__, value,
                      exc_info=(etype, value, tb))
        except Exception:
            old(etype, value, tb)
    sys.excepthook = hook
    if getattr(threading, 'excepthook', None) is not None:      # Python 3.8+
        def thook(args):
            hook(args.exc_type, args.exc_value, args.exc_traceback)
        setattr(threading, 'excepthook', thook)
    if getattr(sys, 'unraisablehook', None) is not None:
        # 17.12.2026 (expert review ARCH-2): an error inside a destructor or a callback of C code (ctypes, Qt)
        # was printed to a stderr that a windowed exe does not have
        def unraisable(args):
            exc = args.exc_value
            log.error('Error that could not be raised (%s): %s: %s', args.err_msg or 'in a callback',
                      type(exc).__name__ if exc is not None else '?', exc,
                      exc_info=(args.exc_type, exc, args.exc_traceback) if exc is not None else None)
        sys.unraisablehook = unraisable

def on_app_quit():
    """V22.8 (external audit A5): a scan still running when the window
    closes is stopped and waited for (scanner.shutdown_all). Only when its
    thread hangs in a USB call does the process end at once: Qt would end it
    anyway (a thread destroyed while running, 0xC0000409), and closing the
    dongle under that call could corrupt memory."""
    logger.info('exiting application')
    try:
        ok = scanner.shutdown_all()
    except Exception:
        logger.exception('stopping the scan at exit')
        ok = False
    if not ok:
        logger.error('exiting with a scan thread still in a USB call: the dongle is left open; '
                     'unplug it and plug it back in')
        exit_now(1)
    crash_trace.mark_clean_exit()           # the next start does not report a crash (after a hung USB call it does)


def exit_now(code):
    """End the process without Python's clean-up (see on_app_quit)."""
    try:
        logging.shutdown()
    except Exception:
        pass
    os._exit(code)

def get_qmsg_levelname(mode):
    return qt.msg_level_name(mode)

def qt_message_handler(mode, context, message):
    levelname = get_qmsg_levelname(mode)
    if levelname is None:
        return
    lvl = getattr(logging, levelname)
    fn = QtCore.QUrl(context.file)
    try:                         # V18.1 (audit 3.5): empty or qrc: path
        p = Path(fn.toLocalFile()).relative_to(QML_PATH)
        name = '.'.join(p.parts)
    except ValueError:
        name = 'qml'
    _logger = logging.getLogger(name)
    _logger.log(lvl, message)
    if lvl >= logging.WARNING:
        QML_PROBLEMS.append('%s: %s' % (levelname, message))

QML_PROBLEMS = []       # V22.5: QML warnings and errors (selftest)

def run(argv=None, selftest=None):
    """The window. V22.5: ``selftest`` (a file name, or '' for the default)
    loads the window, writes a report and closes (selftest.py)."""
    if argv is None:
        argv = sys.argv
    log_config.add_file_handler()
    logger.info('starting application (%s)', qt.version_text())
    # 17.12.2026 (expert review ARCH-2): the stacks of a crash that Python can not report, and a note at the next
    # start when the last run did not end normally
    crash_trace.enable(version=_program_version())
    from wwb_scanner.ui.pyside import graphics_choice
    chosen = graphics_choice.apply(argv)    # --graphics=d3d11|opengl|software|warp (V23.4)
    if chosen:
        logger.info('graphics back end asked for: %s', chosen)
    qt.menus_in_window()                    # macOS; before QApplication
    app = QApplication(argv)
    install_error_hooks()
    instance_lock = None
    if selftest is None:
        # V23.4 (expert review ARCH-9): one copy at a time (the settings, the log and the dongle are shared)
        from wwb_scanner.ui.pyside import single_instance
        from wwb_scanner import paths
        instance_lock = single_instance.acquire(str(paths.data_dir(create=True)))
        if instance_lock is None:
            logger.error('The program is already running (look for its window or in the task manager). '
                         'A second copy would share the settings and the dongle.')
            return 1
    apply_style()
    app.setOrganizationName(ORG_NAME)
    app.setApplicationName(APP_NAME)
    set_app_version(app)
    apply_icon(app)
    from wwb_scanner.ui.pyside import textsize
    textsize.install_saved(app)      # V23.6 (UX-7)
    logger.info('window settings: %s', setup_settings())
    app.aboutToQuit.connect(on_app_quit)
    QtCore.qInstallMessageHandler(qt_message_handler)
    engine = QtQml.QQmlApplicationEngine()
    engine.setBaseUrl(str(QML_PATH))
    engine.addImportPath(str(QML_PATH))
    engine.addImportPath(qt.compat_qml_dir(QML_PATH))     # WwbCompat module
    register_qml_types()
    qml_main = QML_PATH / 'main.qml'
    # V23.1: the language of the window (View > Language); the saved one is loaded here
    from wwb_scanner.ui.pyside import i18n
    i18n.install_saved(app)
    engine.load(str(qml_main))
    if selftest is not None:
        from wwb_scanner.ui import selftest as st
        return st.finish(app, engine, selftest, QML_PROBLEMS)
    roots = engine.rootObjects()
    if not roots:                   # V22.14 (ui-05): was an IndexError
        logger.error('The window did not load (see the messages above and the log file). '
                     'Reinstall the program.')
        return 1
    win = roots[0]
    show_window(win)
    # 14.12.2026: a window that does not redraw for a while leaves a line with the place it is stuck in
    from wwb_scanner.ui.pyside.stall_watch import (StallWatch, RenderProbe, render_probe_wanted,
                                                   log_graphics_api)
    # 17.12.2026 (expert review ARCH-1): no Python code in the render thread of a normal run; the probe of the
    # slow phase of a frame only with WWB_RENDER_PROBE=1, the graphics API is logged from the GUI thread
    graphics_log = log_graphics_api(win)
    probe = RenderProbe(win) if render_probe_wanted() else None
    watch = StallWatch()
    QtCore.QTimer.singleShot(0, watch.start)        # from inside the event loop: the GUI thread
    app.aboutToQuit.connect(watch.stop)
    sys.exit(qt.exec_app(app))

if __name__ == '__main__':
    run()
