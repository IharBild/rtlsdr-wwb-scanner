"""Short test run: the total, the names of failed tests and the end of the
first tracebacks.

    python tools/check.py --fast     stop at the first failure, skip slow tests
    python tools/check.py --full     all tests and then the window checks (tools/qa_ui.py): only this run
                                     means "done"; add --no-ui to leave the window checks out
    add --verbose                    print everything pytest prints
    add paths                        run these instead of tests/

The exit code is the one of pytest.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOWN_TRACEBACKS = 5
TRACEBACK_LINES = 15
SUMMARY = re.compile(r'(\d+ (passed|failed|errors?|skipped|deselected|xfailed|xpassed)|no tests ran)'
                     r'.* in [\d.]+s')


def failures(report):
    """[(test, text)] of the failed tests and errors of a JUnit report."""
    found = []
    for case in ET.parse(report).getroot().iter('testcase'):
        for node in list(case):
            if node.tag in ('failure', 'error'):
                where = case.get('file') or case.get('classname') or ''
                name = '%s::%s' % (where, case.get('name')) if where else case.get('name')
                found.append((name, node.text or node.get('message') or ''))
                break
    return found


def summary_line(output):
    for line in reversed(output.splitlines()):
        if SUMMARY.search(line):
            return line.strip('= ')
    return None


def run_ui(command=None, cwd=ROOT):
    """The window checks (V23.4, expert review QA-1: --full did not run qa_ui, and U39 was red for three
    days). Returns (ok, failed, exit code, the FAIL lines)."""
    command = command or [sys.executable, os.path.join(ROOT, 'tools', 'qa_ui.py')]
    run = subprocess.run(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         env=dict(os.environ, QT_QPA_PLATFORM=os.environ.get('QT_QPA_PLATFORM', 'offscreen')))
    lines = run.stdout.decode('utf-8', 'replace').splitlines()
    ok = sum(1 for l in lines if re.match(r'^\S+\s+OK\s', l))
    bad = [l for l in lines if re.match(r'^\S+\s+FAIL\s', l)]
    return ok, len(bad), run.returncode, bad


def main(argv=None, ui_command=None, tests_dir=None):
    parser = argparse.ArgumentParser(description='Short test run.')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--fast', action='store_true', help='-x, without slow tests')
    mode.add_argument('--full', action='store_true', help='all tests')
    parser.add_argument('--no-ui', action='store_true', help='--full without the window checks')
    parser.add_argument('--verbose', action='store_true', help='print the output of pytest')
    parser.add_argument('paths', nargs='*', help='tests to run (default: tests)')
    args = parser.parse_args(argv)

    paths = [os.path.abspath(p) for p in args.paths] or [tests_dir or 'tests']
    command = [sys.executable, '-m', 'pytest', '--tb=short', '-o', 'junit_family=xunit1',
               '-o', 'faulthandler_timeout=900']       # V23.4: a hung test prints the stacks of its threads
    if args.fast:
        command += ['-x', '-m', 'not slow']
    if args.verbose:
        return subprocess.call(command + paths, cwd=ROOT)

    with tempfile.TemporaryDirectory() as tmp:
        report = os.path.join(tmp, 'report.xml')
        run = subprocess.run(command + ['-q', '--junitxml', report] + paths, cwd=ROOT,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        output = run.stdout.decode('utf-8', 'replace')
        total = summary_line(output)
        found = failures(report) if os.path.isfile(report) else []

    for name, _ in found:
        _print('FAILED %s' % name)
    for name, text in found[:SHOWN_TRACEBACKS]:
        _print('\n--- %s' % name)
        _print('\n'.join(text.rstrip().splitlines()[-TRACEBACK_LINES:]))
    if total is None:                      # pytest stopped before its summary (crash, usage)
        _print('\n'.join(output.rstrip().splitlines()[-TRACEBACK_LINES:]))
        _print('pytest gave no summary line (exit code %d)' % run.returncode)
    else:
        _print(total)
    code = run.returncode
    if args.full and not args.paths and not args.no_ui:
        ok, failed, ui_code, bad = run_ui(ui_command)
        for line in bad:
            _print(line[:200])
        _print('qa_ui: %d OK, %d FAIL%s' % (ok, failed, '' if ui_code == 0 else ' (exit code %d)' % ui_code))
        code = code or ui_code or (1 if failed else 0)
    return code


def _print(text):
    """print() that survives a console without the characters (Windows cp1251)."""
    encoding = sys.stdout.encoding or 'utf-8'
    print(text.encode(encoding, 'replace').decode(encoding))


if __name__ == '__main__':
    sys.exit(main())
