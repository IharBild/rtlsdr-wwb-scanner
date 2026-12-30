"""The folder ``licenses`` of the portable builds: THIRD-PARTY-NOTICES.txt and the texts it names. The texts of
Python, NumPy and PyInstaller are taken from the Python that makes the build, so they fit the versions inside."""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
FONTS = os.path.join(ROOT, 'wwb_scanner', 'ui', 'pyside', 'fonts')
DRIVERS = os.path.join(ROOT, 'drivers')

FILES = {
    'THIRD-PARTY-NOTICES.txt': os.path.join(HERE, 'licenses', 'THIRD-PARTY-NOTICES.txt'),
    'MIT-Stoatworks-wsm-wwb-bridge.txt': os.path.join(HERE, 'licenses', 'MIT-Stoatworks-wsm-wwb-bridge.txt'),
    'GPL-2.0-only.txt': os.path.join(ROOT, 'LICENSE'),
    'COPYING.libusb.LGPL-2.1': os.path.join(DRIVERS, 'rtlsdr-scanner-v8', 'source', 'COPYING.libusb.LGPL-2.1'),
    'OFL-Inter.txt': os.path.join(FONTS, 'OFL-Inter.txt'),
    'OFL-JetBrainsMono.txt': os.path.join(FONTS, 'OFL-JetBrainsMono.txt'),
}
WINDOWS_FILES = {
    'LICENSE.libairspy': os.path.join(DRIVERS, 'libairspy', 'LICENSE.libairspy'),
    'COPYING.libwdi.LGPL-3.0': os.path.join(DRIVERS, 'winusb-helper', 'COPYING.libwdi.LGPL-3.0'),
    'COPYING.GPL-3.0': os.path.join(DRIVERS, 'winusb-helper', 'COPYING.GPL-3.0'),
    'mingw-w64-winpthreads.txt': os.path.join(HERE, 'licenses', 'mingw-w64-winpthreads.txt'),
}


def python_licence():
    version = 'python%d.%d' % sys.version_info[:2]
    for base in (sys.base_prefix, os.path.dirname(os.__file__), os.path.join(sys.base_prefix, 'lib', version)):
        for name in ('LICENSE.txt', 'LICENSE'):
            path = os.path.join(base, name)
            if os.path.isfile(path):
                return path
    raise FileNotFoundError('the licence text of Python was not found under %s' % sys.base_prefix)


def of_package(package, words=('license', 'copying')):
    """[(name, path)] of the licence texts an installed package came with."""
    from importlib import metadata
    out = []
    for f in metadata.files(package) or ():
        path = str(f).replace('\\', '/')
        folder, _, name = path.rpartition('/')
        if '.dist-info' in folder and name.lower().startswith(words):
            inside = folder.partition('.dist-info')[2].strip('/')
            inside = inside[len('licenses'):].strip('/') if inside.startswith('licenses') else inside
            label = '-'.join([package] + ([inside.replace('/', '-')] if inside else []) + [name])
            out.append((label if label.endswith('.txt') else label + '.txt', str(f.locate())))
    if not out:
        raise FileNotFoundError('%s came without a licence text' % package)
    return out


def write(folder, windows=None):
    """Fill ``folder`` and return the names. Raises when a text is missing: no build without them."""
    windows = sys.platform == 'win32' if windows is None else windows
    os.makedirs(folder, exist_ok=True)
    files = dict(FILES, **(WINDOWS_FILES if windows else {}))
    files['Python-LICENSE.txt'] = python_licence()
    files.update(of_package('numpy'))
    files['PyInstaller-COPYING.txt'] = of_package('pyinstaller')[0][1]
    for name, path in files.items():
        shutil.copyfile(path, os.path.join(folder, name))
    return sorted(files)
