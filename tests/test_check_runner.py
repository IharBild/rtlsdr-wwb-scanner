"""tools/check.py: the short test run used between changes (V23, stage 0)."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CHECK = os.path.join(os.path.dirname(HERE), 'tools', 'check.py')


def _run(folder, *args):
    return subprocess.run([sys.executable, CHECK] + list(args) + [str(folder)],
                          capture_output=True, text=True, timeout=120)


def _write(folder, text):
    folder.join('test_sample.py').write_text(text, encoding='utf-8')


def test_check_runner_passing_run_prints_the_total(tmpdir):
    _write(tmpdir, 'def test_a():\n    print("NOISE" * 100)\n')
    r = _run(tmpdir, '--full')
    assert r.returncode == 0, r.stdout + r.stderr
    assert '1 passed' in r.stdout
    assert 'NOISE' not in r.stdout
    assert len(r.stdout.splitlines()) <= 3


def test_check_runner_failures_are_named_and_cut(tmpdir):
    body = ''.join('def test_bad_%d():\n    assert [0] * 3 == [%d] * 3, "boom"\n' % (i, i + 1)
                   for i in range(7))
    _write(tmpdir, body + 'def test_good():\n    pass\n')
    r = _run(tmpdir, '--full')
    assert r.returncode == 1
    assert '7 failed' in r.stdout and '1 passed' in r.stdout
    for i in range(7):
        assert 'test_bad_%d' % i in r.stdout          # every failed test is named
    shown = r.stdout.rstrip().rsplit('\n', 1)[0]       # without the line of the total
    blocks = shown.split('\n--- ')[1:]
    assert len(blocks) == 5                            # tracebacks of the first five
    assert all(len(b.strip().splitlines()) <= 16 for b in blocks)


def test_check_runner_fast_stops_at_the_first_failure_and_skips_slow(tmpdir):
    _write(tmpdir, 'import pytest\n'
                   '@pytest.mark.slow\ndef test_slow():\n    assert False\n'
                   'def test_one():\n    assert False\n'
                   'def test_two():\n    assert False\n')
    r = _run(tmpdir, '--fast')
    assert r.returncode == 1
    assert '1 failed' in r.stdout and '1 deselected' in r.stdout
    assert 'test_slow' not in r.stdout and 'test_two' not in r.stdout


def test_check_runner_collection_error_is_shown(tmpdir):
    _write(tmpdir, 'import no_such_module_here\n')
    r = _run(tmpdir, '--full')
    assert r.returncode != 0
    assert 'no_such_module_here' in r.stdout
    assert 'error' in r.stdout.lower()


def test_check_runner_no_tests_is_not_a_success(tmpdir):
    r = _run(tmpdir, '--full')
    assert r.returncode == 5                           # the code of pytest
    assert 'no tests ran' in r.stdout


def test_check_runner_verbose_shows_the_output_of_pytest(tmpdir):
    _write(tmpdir, 'def test_a():\n    pass\n')
    r = _run(tmpdir, '--full', '--verbose')
    assert r.returncode == 0
    assert 'rootdir' in r.stdout


def test_check_runner_needs_a_mode(tmpdir):
    r = _run(tmpdir)
    assert r.returncode == 2
    assert '--full' in r.stderr


def _slow_list():
    with open(os.path.join(HERE, 'slow_tests.txt'), encoding='utf-8') as fh:
        return [line.strip() for line in fh if line.strip() and not line.startswith('#')]


def test_check_runner_slow_list_names_existing_tests():
    names = _slow_list()
    assert names
    for name in names:
        path, function = name.split('::')
        with open(os.path.join(os.path.dirname(HERE), path), encoding='utf-8') as fh:
            assert 'def %s(' % function.split('[')[0] in fh.read(), name


def test_check_runner_slow_list_gets_the_marker():
    names = _slow_list()
    root = os.path.dirname(HERE)
    files = sorted({n.split('::')[0] for n in names})
    r = subprocess.run([sys.executable, '-m', 'pytest', '--collect-only', '-q', '-m', 'slow',
                        '--strict-markers', '-p', 'no:cacheprovider'] + files,
                       cwd=root, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    got = {line.strip() for line in r.stdout.splitlines() if '::' in line}
    assert got == set(names)


def _check_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location('wwb_check_tool', CHECK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# --- V23.4 (expert review QA-1): "done" includes the window checks ----------------------------------------------

def _fake_ui(tmpdir, lines, code):
    script = tmpdir.join('fake_ui.py')
    script.write('import sys\n' + ''.join('print(%r)\n' % l for l in lines) + 'sys.exit(%d)\n' % code)
    return [sys.executable, str(script)]


def test_check_runner_full_run_also_runs_the_window_checks(tmpdir, capsys):
    check = _check_module()
    _write(tmpdir, 'def test_a():\n    pass\n')
    ui = _fake_ui(tmpdir, ['U1 OK  a', 'U2 OK  b'], 0)
    assert check.main(['--full'], ui_command=ui, tests_dir=str(tmpdir)) == 0
    assert 'qa_ui: 2 OK, 0 FAIL' in capsys.readouterr().out


def test_check_runner_a_failed_window_check_fails_the_run(tmpdir, capsys):
    check = _check_module()
    _write(tmpdir, 'def test_a():\n    pass\n')
    ui = _fake_ui(tmpdir, ['U1 OK  a', 'U2 FAIL  boom'], 1)
    assert check.main(['--full'], ui_command=ui, tests_dir=str(tmpdir)) != 0
    out = capsys.readouterr().out
    assert 'qa_ui: 1 OK, 1 FAIL' in out and 'U2 FAIL' in out


def test_check_runner_no_ui_and_fast_and_paths_skip_the_window_checks(tmpdir, capsys):
    check = _check_module()
    _write(tmpdir, 'def test_a():\n    pass\n')
    ui = _fake_ui(tmpdir, ['U1 FAIL  never run'], 1)
    assert check.main(['--full', '--no-ui'], ui_command=ui, tests_dir=str(tmpdir)) == 0
    assert check.main(['--fast'], ui_command=ui, tests_dir=str(tmpdir)) == 0
    assert 'qa_ui' not in capsys.readouterr().out
