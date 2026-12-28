"""PC run of 28.12.2026: with an Airspy Mini plugged in, 7 window tests failed - the window
took the real receiver. The tests (and the processes they start) must not see one."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_a_child_process_of_the_tests_finds_no_libairspy():
    from wwb_scanner.receivers import airspy
    code = ('from wwb_scanner.receivers import airspy; import os\n'
            'paths = airspy.library_candidates()\n'
            'print(len(paths), os.path.exists(paths[0]), airspy.available_serial_numbers())')
    r = subprocess.run([sys.executable, '-c', code], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert r.stdout.split(None, 2) == ['1', 'False', '[]\n'], (r.stdout, r.stderr[-2000:])
    assert airspy.LIBRARY_ENV in os.environ
