"""V23.4 (expert review ARCH-9): a second copy of the program would share the settings, the log and the dongle.
A lock file in the data folder says that one is running; a lock left by a process that died is taken over."""
import os
import subprocess
import sys

from wwb_scanner.ui.pyside import single_instance as si

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_the_first_gets_the_lock_the_second_does_not(tmpdir):
    first = si.acquire(str(tmpdir))
    assert first is not None
    assert si.acquire(str(tmpdir)) is None
    si.release(first)
    again = si.acquire(str(tmpdir))
    assert again is not None
    si.release(again)


def test_a_lock_of_a_process_that_died_is_taken_over(tmpdir):
    code = ('import sys; sys.path.insert(0, %r)\n'
            'from wwb_scanner.ui.pyside import single_instance as si\n'
            'lock = si.acquire(%r)\n'
            'assert lock is not None\n'
            'import os; os._exit(0)\n' % (ROOT, str(tmpdir)))
    done = subprocess.run([sys.executable, '-I', '-c', code], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    got = si.acquire(str(tmpdir))
    assert got is not None
    si.release(got)


def test_a_folder_that_can_not_be_written_does_not_stop_the_program(tmpdir):
    blocker = tmpdir.join('f')
    blocker.write('x')
    assert si.acquire(str(blocker.join('sub'))) == 'unlocked'


def test_run_takes_the_lock_but_not_for_a_selftest():
    import inspect
    from wwb_scanner.ui.pyside import main
    src = inspect.getsource(main.run)
    assert 'single_instance.acquire(' in src and 'selftest is None' in src
