"""V23.2: build "WWB Scanner.app" and a .dmg for macOS (Apple silicon or Intel).

    python tools/portable/build_macos.py --driver-lib PATH/librtlsdr.dylib [--out DIST]

Run it on the kind of Mac the app is for: numpy and the dongle library are built for one
architecture, so there is one .dmg for arm64 and one for Intel (made on their own CI runners).
Needs: the scanner installed in this Python (pip install .), pyinstaller, the dongle library
made by drivers/rtlsdr-scanner-v8/CMakeLists.txt (install-macos.sh makes it in
<WWB-Scanner folder>/venv/lib/rtlsdr-scanner/).

Makes DIST/WWB Scanner.app, DIST/WWB-Scanner-<version>-mac-<arm64|intel>.dmg and its .sha256,
signs the app ad hoc (a signature without an Apple Developer ID: the app is NOT notarized, so
macOS asks the user once; see README_MACOS.txt), and runs the app's own --selftest.
Exit code 0 when the build passed.
"""
import argparse
import hashlib
import os
import platform
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import contents  # noqa: E402
import licences  # noqa: E402

APP_NAME = 'WWB Scanner.app'
LIBUSB_LICENSE = os.path.join(ROOT, 'drivers', 'rtlsdr-scanner-v8', 'source',
                              'COPYING.libusb.LGPL-2.1')


# The oldest macOS the app runs on: what the Qt libraries inside are built for (PySide6 6.12: 14.4; Qt
# itself refuses to start on an older one). Info.plist says it, so macOS shows its own clear message
# there. 17.12.2026: it said 11.0, and on macOS 11-14.3 the app would just have crashed.
MIN_MACOS = '14.4'


def macho_min_macos(path, machine):
    """(major, minor) of the macOS a Mach-O file is built for, for one architecture
    ('arm64', 'x86_64'); None when the file has no such part."""
    cpu = {'arm64': 0x0100000c, 'x86_64': 0x01000007}[machine]
    with open(path, 'rb') as fh:
        data = fh.read()
    if struct.unpack_from('>I', data)[0] == 0xcafebabe:              # several architectures in one file
        count = struct.unpack_from('>I', data, 4)[0]
        starts = [struct.unpack_from('>IIIII', data, 8 + 20 * i)[2] for i in range(count)]
    else:
        starts = [0]
    for start in starts:
        magic, kind, _, _, commands = struct.unpack_from('<IIIII', data, start)
        if magic != 0xfeedfacf or kind != cpu:
            continue
        at = start + 32
        for _ in range(commands):
            command, size = struct.unpack_from('<II', data, at)
            if command in (0x32, 0x24):             # LC_BUILD_VERSION, LC_VERSION_MIN_MACOSX
                value = struct.unpack_from('<I', data, at + (12 if command == 0x32 else 8))[0]
                return value >> 16, (value >> 8) & 255
            at += size
    return None


def qt_min_macos(app, machine):
    """The macOS QtCore inside the app needs."""
    for folder, _, names in os.walk(app):
        if 'QtCore' in names and 'QtCore.framework' in folder:
            return macho_min_macos(os.path.join(folder, 'QtCore'), machine)
    return None


def newest_need(app, machine):
    """((major, minor), file) of the binary inside the app that needs the newest macOS. 30.12.2026: the Python of
    the build is not the one of install-macos.sh any more, and it must run on the same Macs as Qt. PySide6 and
    shiboken6 are left out: their Python side says 26.0 in 6.12.0 and 6.12.1 but runs on older ones (all tests
    passed on macOS 15); what Qt needs is asked of QtCore (qt_min_macos)."""
    worst = (None, None)
    for folder, _, names in os.walk(app):
        if {'PySide6', 'shiboken6'} & set(os.path.relpath(folder, app).split(os.sep)):
            continue
        for name in names:
            path = os.path.join(folder, name)
            if os.path.islink(path):
                continue
            with open(path, 'rb') as fh:
                if fh.read(4) not in (b'\xca\xfe\xba\xbe', b'\xcf\xfa\xed\xfe'):
                    continue
            try:
                need = macho_min_macos(path, machine)
            except (struct.error, IndexError):
                continue
            if need is not None and (worst[0] is None or need > worst[0]):
                worst = (need, os.path.relpath(path, app))
    return worst


def run(cmd, **kw):
    print('>', ' '.join(cmd), flush=True)
    return subprocess.run(cmd, **kw)


def output(cmd):
    return subprocess.check_output(cmd, text=True).strip()


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def arch_label(machine=None):
    """The name of the architecture in the file name."""
    return {'arm64': 'arm64', 'aarch64': 'arm64', 'x86_64': 'intel'}.get(machine or platform.machine(), machine)


def dmg_name(version, machine=None):
    return 'WWB-Scanner-%s-mac-%s.dmg' % (version, arch_label(machine))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(ROOT, 'dist'))
    ap.add_argument('--driver-lib', required=True, help='librtlsdr.dylib built for this Mac')
    args = ap.parse_args(argv)
    if sys.platform != 'darwin':
        print('This builds the macOS app and runs only on a Mac.', file=sys.stderr)
        return 2

    from importlib import metadata
    ver = metadata.version('rtlsdr-wwb-scanner')
    machine = platform.machine()
    out = os.path.abspath(args.out)
    app = os.path.join(out, APP_NAME)
    lib = os.path.abspath(args.driver_lib)
    if not os.path.isfile(lib):
        print('no dongle library at %s' % lib, file=sys.stderr)
        return 2
    if machine not in output(['lipo', '-archs', lib]).split():
        print('the dongle library is not built for %s: %s' % (machine, output(['lipo', '-archs', lib])),
              file=sys.stderr)
        return 2
    if os.path.isdir(app):
        shutil.rmtree(app)

    env = dict(os.environ, WWB_DRIVER_LIB=lib, WWB_VERSION=ver, WWB_MIN_MACOS=MIN_MACOS)
    r = run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--distpath', out,
             '--workpath', os.path.join(out, 'build'), os.path.join(HERE, 'wwb_scanner.spec')], env=env)
    if r.returncode:
        return r.returncode
    if not os.path.isdir(app):
        print('PyInstaller did not make %s' % app, file=sys.stderr)
        return 1

    # licenses go with the program (GPL v2; libusb is LGPL-2.1 and is inside the dongle library)
    res = os.path.join(app, 'Contents', 'Resources')
    os.makedirs(res, exist_ok=True)
    shutil.copy2(os.path.join(ROOT, 'LICENSE'), os.path.join(res, 'LICENSE'))
    shutil.copy2(LIBUSB_LICENSE, os.path.join(res, os.path.basename(LIBUSB_LICENSE)))
    # 30.12.2026: notices and licence texts of every part; nothing that GPL v2 does not allow beside it
    print('licenses: %s' % ', '.join(licences.write(os.path.join(res, 'licenses'), windows=False)))
    wrong = contents.problems(app)
    if wrong:
        print('These files may not go into the app (contents.py):\n  ' + '\n  '.join(wrong), file=sys.stderr)
        return 1
    exe = os.path.join(app, 'Contents', 'MacOS', 'wwb_scanner')
    archs = output(['lipo', '-archs', exe]).split()
    print('architectures of the program: %s' % ' '.join(archs))
    if machine not in archs:
        print('the program is not built for %s' % machine, file=sys.stderr)
        return 1

    needs = qt_min_macos(app, machine)
    print('Qt inside needs macOS %s; Info.plist says %s' % ('%d.%d' % needs if needs else '?', MIN_MACOS))
    if needs is None or needs > tuple(int(n) for n in MIN_MACOS.split('.')):
        print('set MIN_MACOS in this file (and the texts: README_MACOS.txt, docs/INSTALL.md) to what Qt needs',
              file=sys.stderr)
        return 1

    need, which = newest_need(app, machine)
    print('the newest macOS any other file inside needs: %s (%s)' % (need and '%d.%d' % need, which))
    if need is not None and need > tuple(int(n) for n in MIN_MACOS.split('.')):
        print('this file does not run on macOS %s: %s' % (MIN_MACOS, which), file=sys.stderr)
        return 1

    # one signature over the whole bundle after the last file was added; "-" = ad hoc
    run(['codesign', '--force', '--deep', '--sign', '-', app], check=True)
    run(['codesign', '--verify', '--deep', '--strict', '--verbose=2', app], check=True)

    # the app's own self-test, as a user starts it, with a temporary data folder
    tmp = tempfile.mkdtemp(prefix='wwb_selftest_')
    report = os.path.join(out, 'selftest_build.txt')
    env = dict(os.environ, WWB_SCANNER_DATA=tmp)
    env.setdefault('QT_QPA_PLATFORM', 'offscreen')
    r = run([exe, '--selftest', report], env=env, timeout=300)
    text = open(report, encoding='utf-8').read() if os.path.exists(report) else '(no report)'
    print(text)
    shutil.rmtree(tmp, ignore_errors=True)
    selftest_ok = r.returncode == 0
    size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(app) for f in fs
               if not os.path.islink(os.path.join(d, f)))
    print('app: %s, %.0f MB, selftest %s' % (app, size / 1e6, 'passed' if selftest_ok else 'FAILED'))
    if not selftest_ok:
        return 1

    # the disk image: the app, a shortcut to Applications, the reading before the first start
    stage = tempfile.mkdtemp(prefix='wwb_dmg_')
    try:
        run(['ditto', app, os.path.join(stage, APP_NAME)], check=True)     # keeps symlinks and signature
        os.symlink('/Applications', os.path.join(stage, 'Applications'))
        shutil.copy2(os.path.join(HERE, 'README_MACOS.txt'), os.path.join(stage, 'READ ME FIRST.txt'))
        shutil.copy2(os.path.join(ROOT, 'LICENSE'), os.path.join(stage, 'LICENSE'))
        shutil.copytree(os.path.join(res, 'licenses'), os.path.join(stage, 'licenses'))
        dmg = os.path.join(out, dmg_name(ver, machine))
        if os.path.exists(dmg):
            os.remove(dmg)
        run(['hdiutil', 'create', '-volname', 'WWB Scanner', '-srcfolder', stage, '-ov',
             '-format', 'UDZO', '-fs', 'HFS+', dmg], check=True)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    digest = sha256_of(dmg)
    with open(dmg + '.sha256', 'w', encoding='ascii', newline='\n') as fh:
        fh.write('%s  %s\n' % (digest, os.path.basename(dmg)))
    print('dmg: %s, %.0f MB\nsha256: %s' % (dmg, os.path.getsize(dmg) / 1e6, digest))
    return 0


if __name__ == '__main__':
    sys.exit(main())
