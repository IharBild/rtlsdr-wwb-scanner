"""Entry point of the portable build (tools/portable/wwb_scanner.spec).

Same as wwb_scanner-ui; wwb_scanner.ui.launch.run sees the frozen build and
keeps the data next to the exe (wwb_scanner/portable.py)."""
import os
import sys


def qt_folders(base):
    """Where Qt looks for its plugins and QML modules inside the build. 30.12.2026: the run-time hooks of
    PyInstaller, which did this, are Apache-2.0 and are left out (contents.py)."""
    for qt in (os.path.join(base, 'PySide6', 'Qt'), os.path.join(base, 'PySide6')):
        plugins, qml = os.path.join(qt, 'plugins'), os.path.join(qt, 'qml')
        if os.path.isdir(plugins):
            return {'QT_PLUGIN_PATH': plugins, 'QML_IMPORT_PATH': qml, 'QML2_IMPORT_PATH': qml}
    return {}


if getattr(sys, 'frozen', False):
    # set, not added to: folders of another Qt on this computer must not get in
    os.environ.update(qt_folders(getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))))

if __name__ == '__main__':
    from wwb_scanner.ui.launch import run
    sys.exit(run())
