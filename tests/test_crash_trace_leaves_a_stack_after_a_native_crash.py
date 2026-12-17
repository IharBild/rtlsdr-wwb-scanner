"""17.12.2026 (expert review ARCH-2): a crash inside rtlsdr.dll, libusb, libairspy or Qt (an access violation,
an assert, 0xC0000409) ended the program without any trace: Python's own handler never runs. crash_trace
writes the stacks of all threads into logs/crash.txt (faulthandler) and keeps a flag of a running program, so the
next start can say that the last run did not end normally."""
import os
import subprocess
import sys


from wwb_scanner import crash_trace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _child(folder, body, env_extra=None):
    code = ('import sys; sys.path.insert(0, %r)\n'
            'from wwb_scanner import crash_trace\n'
            'info = crash_trace.enable(%r, version="9.9")\n'
            'print("previous_crashed=%%s" %% info["previous_crashed"])\n' % (ROOT, str(folder))) + body
    env = dict(os.environ, **(env_extra or {}))
    return subprocess.run([sys.executable, '-I', '-c', code], capture_output=True, text=True, timeout=60,
                          env=env, cwd=str(folder))


def test_a_first_start_is_not_a_crash(tmpdir):
    done = _child(tmpdir, 'crash_trace.mark_clean_exit()\n')
    assert done.returncode == 0, done.stderr
    assert 'previous_crashed=False' in done.stdout


def test_a_clean_exit_removes_the_flag_of_a_running_program(tmpdir):
    _child(tmpdir, 'crash_trace.mark_clean_exit()\n')
    assert not os.path.exists(os.path.join(str(tmpdir), crash_trace.RUNNING_FLAG))
    done = _child(tmpdir, 'crash_trace.mark_clean_exit()\n')
    assert 'previous_crashed=False' in done.stdout


def test_a_run_that_just_ends_without_the_clean_mark_is_noticed_at_the_next_start(tmpdir):
    _child(tmpdir, 'pass\n')                       # no mark_clean_exit(): killed, power off, a hard exit
    done = _child(tmpdir, 'crash_trace.mark_clean_exit()\n')
    assert 'previous_crashed=True' in done.stdout, done.stdout


def test_a_native_crash_leaves_the_stack_of_the_threads_in_crash_txt(tmpdir):
    done = _child(tmpdir, 'import ctypes\n'
                          'def where_it_happens():\n'
                          '    ctypes.string_at(0)          # reads address 0: a native crash\n'
                          'where_it_happens()\n')
    assert done.returncode != 0
    text = open(os.path.join(str(tmpdir), crash_trace.CRASH_FILE), encoding='utf-8', errors='replace').read()
    assert 'where_it_happens' in text, text
    assert 'fatal' in text.lower(), text
    assert 'version 9.9' in text
    again = _child(tmpdir, 'crash_trace.mark_clean_exit()\n')
    assert 'previous_crashed=True' in again.stdout


def test_a_long_crash_file_is_rotated_not_grown_for_ever(tmpdir):
    path = os.path.join(str(tmpdir), crash_trace.CRASH_FILE)
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write('x' * (crash_trace.MAX_BYTES + 10))
    done = _child(tmpdir, 'crash_trace.mark_clean_exit()\n')
    assert done.returncode == 0, done.stderr
    assert os.path.getsize(path) < crash_trace.MAX_BYTES // 4
    assert os.path.exists(path + '.1')


def test_enable_without_a_writable_folder_does_not_stop_the_program(tmpdir):
    blocker = tmpdir.join('file')
    blocker.write('x')
    info = crash_trace.enable(str(blocker.join('sub')), install=False)       # a folder under a file: impossible
    assert info['path'] is None and info['previous_crashed'] is False


def test_the_window_turns_it_on_and_marks_a_clean_exit():
    import inspect
    from wwb_scanner.ui.pyside import main as ui_main
    run = inspect.getsource(ui_main.run)
    assert 'crash_trace.enable(' in run
    assert 'crash_trace.mark_clean_exit()' in inspect.getsource(ui_main.on_app_quit)


def test_an_error_nobody_could_raise_is_logged():
    """sys.unraisablehook: an exception inside a destructor or a callback of C code was printed to a stderr
    that a windowed exe does not have."""
    code = ('import sys, logging; sys.path.insert(0, %r)\n'
            'logging.basicConfig(level=logging.INFO, format="LOG %%(name)s: %%(message)s")\n'
            'from wwb_scanner.ui.pyside import main\n'
            'main.install_error_hooks()\n'
            'class Bad:\n'
            '    def __del__(self):\n'
            '        raise RuntimeError("from a destructor")\n'
            'Bad()\n' % ROOT)
    done = subprocess.run([sys.executable, '-I', '-c', code], capture_output=True, text=True, timeout=60,
                          env=dict(os.environ, QT_QPA_PLATFORM='offscreen'))
    assert done.returncode == 0, done.stderr
    assert 'Error that could not be raised' in done.stderr and 'from a destructor' in done.stderr, done.stderr
