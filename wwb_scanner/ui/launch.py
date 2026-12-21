"""Entry point of the program window (wwb_scanner-ui).

V21.3: a clear message instead of a traceback when there is no Qt binding.
V22.0: the window runs on PySide6 (Python 3.11+).
V22.5: --version, --selftest; the portable build (wwb_scanner/portable.py).
"""
import sys

NO_QT_EN = (
    'The program window needs PySide6; it does not load for this Python (%(py)s): %(why)s\n'
    'Install it into this environment:  python -m pip install "PySide6-Essentials>=6.8" "PySide6-Addons>=6.8"\n'
    '(or reinstall the scanner: pip installs it with the program)\n'
)
NO_QT = NO_QT_EN + (
    '\n'
    'Окну программы нужен PySide6; для этого Python (%(py)s) он не загружается.\n'
    'Установите в это окружение:  python -m pip install "PySide6-Essentials>=6.8" "PySide6-Addons>=6.8"\n'
    '(или переустановите программу: pip поставит его вместе с ней)\n'
)

USAGE = (
    'usage: wwb_scanner-ui [--version] [--selftest [FILE]] [--make-shortcut [--console]] [--help]\n'
    '  without options      open the program window\n'
    '  --version            print the version and exit\n'
    '  --selftest [FILE]    load the window, check the dongle library, write a report, close\n'
    '  --make-shortcut      Windows: a shortcut with the program icon on the desktop and in the Start menu\n'
    '                       (--console: one that opens with a console window for the messages)\n'
    '  -h, --help           this text\n'
)
# options of Qt itself that are passed on to it (each takes a value)
QT_OPTIONS = ('-platform', '-style')


def qt_problem():
    """None when the Qt binding loads, else the reason (text)."""
    try:
        from wwb_scanner.ui.pyside import qt  # noqa: F401
    except ImportError as exc:
        return str(exc)
    return None


def version():
    try:
        from importlib import metadata
        return metadata.version('rtlsdr-wwb-scanner')
    except Exception:
        return 'unknown'


def parse_args(args):
    """The options after the program name. Returns (options, arguments for Qt).
    ValueError for an option that is not known (V22.14, audit ui-01: it
    opened the window)."""
    opts = dict(help=False, version=False, selftest=None, make_shortcut=False, console=False)
    rest = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in ('-h', '--help'):
            opts['help'] = True
        elif a == '--version':
            opts['version'] = True
        elif a == '--make-shortcut':
            opts['make_shortcut'] = True
        elif a == '--console':
            opts['console'] = True
        elif a == '--selftest' or a.startswith('--selftest='):
            if opts['selftest'] is not None:
                raise ValueError('--selftest is given twice')
            if '=' in a:
                opts['selftest'] = a.split('=', 1)[1]
            elif i + 1 < len(args) and not args[i + 1].startswith('-'):
                i += 1
                opts['selftest'] = args[i]
            else:
                opts['selftest'] = ''
        elif a in QT_OPTIONS and i + 1 < len(args):
            rest += [a, args[i + 1]]
            i += 1
        elif a.startswith('-'):
            raise ValueError('unknown option %s' % a)
        else:
            rest.append(a)
        i += 1
    return opts, rest


def _say(stream, text, ascii_text=None):
    """Write to a console that may not exist or may not have the letters
    (V22.14, audit ui-06: Russian text on a cp1252 console was a traceback)."""
    if stream is None:
        return
    try:
        try:
            stream.write(text)
        except UnicodeError:
            enc = getattr(stream, 'encoding', None) or 'ascii'
            text = text if ascii_text is None else ascii_text
            stream.write(text.encode(enc, 'replace').decode(enc))
        stream.flush()
    except (OSError, ValueError):
        pass


def run(argv=None):
    """``wwb_scanner-ui`` / ``wwb_scanner.exe``.

    V22.5:
      --version            print the version and exit
      --selftest [FILE]    load the window, check the dongle library, write a
                           report (default: logs/selftest.txt in the data
                           folder), close; exit code 0 when all is right
    V22.14: --help prints this and exits (code 0); an unknown option exits
    with code 2 without opening the window.
    """
    argv = list(sys.argv if argv is None else argv)
    # V22.5: the portable build keeps its data next to the exe (portable.py)
    from wwb_scanner import portable
    portable.setup()
    try:
        opts, qt_args = parse_args(argv[1:])
    except ValueError as exc:
        _say(sys.stderr, '%s\n%s' % (exc, USAGE))
        return 2
    if opts['help']:
        _say(sys.stdout, USAGE)
        return 0
    if opts['version']:
        _say(sys.stdout, 'rtlsdr-wwb-scanner %s\n' % version())
        return 0
    if opts['make_shortcut']:
        from wwb_scanner import shortcut
        return shortcut.make(console=opts['console'])
    why = qt_problem()
    if why is not None:
        info = {'py': '%d.%d' % sys.version_info[:2], 'why': why}
        _say(sys.stderr, NO_QT % info, NO_QT_EN % info)
        return 1
    from wwb_scanner.ui.pyside import main
    return main.run(argv[:1] + qt_args, selftest=opts['selftest'])


if __name__ == '__main__':
    sys.exit(run())
