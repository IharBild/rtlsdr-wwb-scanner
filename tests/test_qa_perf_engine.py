"""V23, stage 8b item 6: tools/qa_perf.py --engine measures the processing of a
tile on the current code (backend "reference"). The Airspy part runs on a
stand-in for libairspy that sends buffers at the sample rate; no device."""
import os
import subprocess
import sys
import time

from fake_airspy import BUFFER, PacedAirspyLib
from wwb_scanner.receivers import SamplesDropped, airspy

HERE = os.path.dirname(os.path.abspath(__file__))
TOOL = os.path.join(os.path.dirname(HERE), 'tools', 'qa_perf.py')


def receiver(lib):
    rx = airspy.AirspyReceiver(lib=lib)
    rx.sample_rate = 6000000
    return rx


def test_the_paced_stand_in_sends_at_the_sample_rate():
    # The stand-in counts a stall of its own thread as lost buffers (it did once
    # on a loaded Windows CI machine: 655360 samples lost). The test is about the
    # pace, so a read that was cut by such a loss is made again, up to 3 times.
    took = None
    for _ in range(3):
        lib = PacedAirspyLib()
        rx = receiver(lib)
        try:
            # 27.12.2026: the clock starts before the stream does. Started after
            # the first read, a stall of this thread let buffers pile up, the 20
            # came at once in part and the time was too short (0.185 s on macOS).
            t0 = time.perf_counter()
            rx.tune(500e6)
            rx.read(1)
            rx.read(20 * BUFFER)
            sent = lib.buffers              # asked before the clock is stopped
            took = time.perf_counter() - t0
            break
        except SamplesDropped:
            continue
        finally:
            rx.close()
    assert took is not None, 'every try lost samples'
    # no buffer is sent before its time (65536 samples at 6 MS/s, 10.9 ms each),
    # so all that were sent took at least that long, however loaded the computer is
    assert sent >= 20 and took >= sent * BUFFER / 6e6, (sent, took)


def test_the_paced_stand_in_loses_samples_when_nobody_takes_them_in_time():
    lib = PacedAirspyLib()
    rx = receiver(lib)
    slow = lib.push

    def push(samples, dropped=0):
        time.sleep(0.03)        # a buffer lasts 10.9 ms: the queue of 8 runs full
        return slow(samples, dropped)
    lib.push = push
    try:
        rx.tune(500e6)
        try:
            rx.read(60 * BUFFER)
            lost = 0
        except SamplesDropped as exc:
            lost = exc.lost
    finally:
        rx.close()
    assert lost >= BUFFER and lost % BUFFER == 0, lost


def test_the_tool_reports_both_receivers():
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p),
               QT_QPA_PLATFORM='offscreen')
    p = subprocess.run([sys.executable, TOOL, '--engine', '--quick'], env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
    out = p.stdout.decode('utf-8', 'replace')
    assert p.returncode == 0, out[-2000:]
    rows = [line for line in out.splitlines() if line.startswith('| ')]
    for receiver_name in ('RTL-SDR', 'Airspy Mini'):
        mine = [r for r in rows if r.startswith('| %s ' % receiver_name)]
        assert len(mine) == 4, (receiver_name, out[-3000:])     # one row in each table
        assert all('| reference |' in r and 'nan' not in r for r in mine), mine
    assert 'welch replica equals psd.welch bit for bit' in out
    assert 'dsp_threads: not applicable' in out


def test_the_replica_of_welch_is_checked():
    code = ('import qa_perf, numpy as np\n'
            'from wwb_scanner.scanner import psd\n'
            'x = np.random.RandomState(1).randn(5000) * (1 + 1j)\n'
            'w = np.hanning(240)\n'
            'P, a, b = qa_perf.welch_steps(x, 6e6, w)\n'
            'assert np.array_equal(P, psd.welch(x, 6e6, w)[1]) and a > 0 and b > 0\n')
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(
        [os.path.dirname(TOOL)] + [p for p in sys.path if p]))
    p = subprocess.run([sys.executable, '-c', code], env=env, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, timeout=100)
    assert p.returncode == 0, p.stdout.decode('utf-8', 'replace')[-1500:]
