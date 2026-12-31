"""The source code that belongs to a release (GPL v2, section 3): one archive with this program and with the
parts of others in the builds that are under the GPL or the LGPL, at the exact revisions.

    python tools/portable/collect_sources.py [--out DIST]

Needs git and the network (about 200 MB of downloads). Makes DIST/WWB-Scanner-<version>-sources.tar.gz and its
.sha256. portable.yml runs it for a release and attaches the files next to the downloads."""
import argparse
import hashlib
import io
import os
import re
import subprocess
import sys
import tarfile
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))

# The Qt of constraints.txt (tests check it). (name, repository, revision)
QT = '6.12.1'
SOURCES = (
    ('qtbase', 'https://github.com/qt/qtbase', '5af1a37e31a869cd6eb8a73d82e2c71a450e6634'),
    ('qtdeclarative', 'https://github.com/qt/qtdeclarative', '935c3c01bc74fee3b8725ae502cd67bb99e3b7e2'),
    ('qtsvg', 'https://github.com/qt/qtsvg', 'ce2d9787bf7c6e4d9ab79b33b99ebbcfec7aef00'),
    ('qtimageformats', 'https://github.com/qt/qtimageformats', '032f617fbb10c3116e1cf23b630974f9f729efd1'),
    ('qttranslations', 'https://github.com/qt/qttranslations', '201bdab42f65751f1392b38a5f64ecccc9a0657d'),
    ('pyside-setup', 'https://github.com/qtproject/pyside-pyside-setup', '64a6b68ee0c82fe10e73235113f6362593c33a9a'),
    # the patches for it are in drivers/ of this program
    ('rtl-sdr-blog', 'https://github.com/rtlsdrblog/rtl-sdr-blog', 'aed0ea19f3a273370a13c9009b96313c75d54c7b'),
    ('libusb', 'https://github.com/libusb/libusb', '87a55632db62c9bdc58cd31d3ccfa673f1bb017f'),
    ('libwdi', 'https://github.com/pbatard/libwdi', '30df0c0e051b0132c4b9ebed8c054bc8eb3aaaec'),
)
README = '''Source code of WWB Scanner %(version)s
%(line)s
rtlsdr-wwb-scanner.tar.gz  this program (revision %(revision)s); how the Windows and macOS programs are made:
                           tools/portable/build.py, tools/portable/build_macos.py, .github/workflows/portable.yml
The others are parts of those programs, unchanged unless said otherwise:
%(others)s
rtl-sdr-blog and libusb become the dongle library with the patches and scripts in drivers/rtlsdr-scanner-v10/source
(Windows) and drivers/rtlsdr-scanner-v8 (macOS) of this program, libwdi becomes wwb_usb_driver.exe with
drivers/winusb-helper. Licences: licenses/THIRD-PARTY-NOTICES.txt in the program.
'''


def git(*args, cwd=None):
    return subprocess.check_output(('git',) + args, cwd=cwd, text=True).strip()


def version():
    with io.open(os.path.join(ROOT, 'setup.cfg'), encoding='utf-8') as f:
        return re.search(r'^version = (\S+)$', f.read(), re.M).group(1)


def snapshot(name, url, revision, folder):
    """The files of one revision as <folder>/<name>.tar.gz."""
    work = os.path.join(folder, 'git-' + name)
    os.makedirs(work)
    git('init', '-q', cwd=work)
    git('fetch', '-q', '--depth', '1', url, revision, cwd=work)
    if git('rev-parse', 'FETCH_HEAD^{commit}', cwd=work) != revision:
        raise RuntimeError('%s: got another revision than %s' % (url, revision))
    path = os.path.join(folder, name + '.tar.gz')
    git('archive', '--format=tar.gz', '--prefix=%s/' % name, '-o', path, revision, cwd=work)
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', default=os.path.join(ROOT, 'dist'))
    args = ap.parse_args(argv)
    ver, out = version(), os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    top = 'WWB-Scanner-%s-sources' % ver
    target = os.path.join(out, top + '.tar.gz')
    with tempfile.TemporaryDirectory(prefix='wwb_sources_') as tmp:
        revision = git('rev-parse', 'HEAD', cwd=ROOT)
        own = os.path.join(tmp, 'rtlsdr-wwb-scanner.tar.gz')
        git('archive', '--format=tar.gz', '--prefix=rtlsdr-wwb-scanner/', '-o', own, 'HEAD', cwd=ROOT)
        files = [own]
        for name, url, rev in SOURCES:
            print('%s %s' % (name, rev), flush=True)
            files.append(snapshot(name, url, rev, tmp))
        title = 'Source code of WWB Scanner %s' % ver
        text = README % {'version': ver, 'line': '=' * len(title), 'revision': revision,
                         'others': '\n'.join('  %-22s %s  %s' % (n + '.tar.gz', u, r) for n, u, r in SOURCES)}
        with tarfile.open(target, 'w:gz', compresslevel=1) as tar:      # the parts are compressed already
            info = tarfile.TarInfo(top + '/README.txt')
            info.size = len(text.encode('utf-8'))
            tar.addfile(info, io.BytesIO(text.encode('utf-8')))
            for path in files:
                tar.add(path, top + '/' + os.path.basename(path))
    h = hashlib.sha256()
    with open(target, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    with open(target + '.sha256', 'w', encoding='ascii', newline='\n') as f:
        f.write('%s  %s\n' % (h.hexdigest(), os.path.basename(target)))
    print('%s, %.0f MB' % (target, os.path.getsize(target) / 1e6))
    return 0


if __name__ == '__main__':
    sys.exit(main())
