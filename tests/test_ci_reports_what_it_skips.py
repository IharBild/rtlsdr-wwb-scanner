"""V23.4 (expert review QA-4, QA-7): the CI says which tests it skipped and which were slow, stops a hung test with a
stack, and runs the window checks also when pytest was red (a red pytest hid qa_ui)."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOW = open(os.path.join(ROOT, '.github', 'workflows', 'v4-fixes.yml'), encoding='utf-8').read()


def _step(name):
    i = WORKFLOW.index('- name: ' + name)
    j = WORKFLOW.find('\n      - ', i + 5)
    return WORKFLOW[i:j if j > 0 else len(WORKFLOW)]


def test_the_test_step_reports_skips_and_slow_tests_and_stops_a_hang():
    run = _step('Automatic tests (dongle simulator)')
    assert '-rs' in run and '--durations=' in run and 'faulthandler_timeout' in run


def test_the_window_checks_run_also_after_a_red_pytest():
    step = _step('Program window with the simulator')
    assert 'if: always() && matrix.window' in step


def test_check_py_stops_a_hung_test_with_a_stack():
    assert 'faulthandler_timeout' in open(os.path.join(ROOT, 'tools', 'check.py'), encoding='utf-8').read()
