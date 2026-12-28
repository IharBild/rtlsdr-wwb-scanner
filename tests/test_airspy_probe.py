"""V23, stage 7: tools/airspy_probe.py measures on a real Airspy what the code
only assumes (here on the stand-in for libairspy; no Airspy was used)."""
import threading
import os
import subprocess
import sys


HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(HERE), 'tools')
sys.path.insert(0, TOOLS)
import airspy_probe as probe     # noqa: E402
from fake_airspy import BUFFER, FakeAirspyLib     # noqa: E402
from wwb_scanner.receivers import airspy     # noqa: E402


def test_measures_the_old_samples_the_losses_and_the_first_buffer():
    lib = FakeAirspyLib(air=probe.SimAir(), stale=8)
    rx = probe.open_raw(lib)
    # T-3 (28.12.2026): under load the stand-in delivered an old buffer while tune() was still running, the
    # program dropped it with the rest of the old ones and 7 were left of 8. No delivery during tune().
    hold, push, tune = threading.Lock(), lib.push, rx.tune

    def held(fn):
        def call(*args, **kwargs):
            with hold:
                return fn(*args, **kwargs)
        return call
    lib.push, rx.tune = held(push), held(tune)
    try:
        r = probe.measure(rx, 6000000, 600e6, 500e6, trials=2, seconds=0.5)
    finally:
        rx.close()
    assert lib.open_handles == 0
    assert r['sample_rate'] == 6000000
    assert len(r['first_buffer_ms']) == 4 and all(0 <= t < 5000 for t in r['first_buffer_ms'])
    for rows in r['settle'].values():
        for samples, step in rows:
            # the stand-in keeps 8 queued buffers of the old frequency, plus the one in work
            assert 8 * BUFFER - probe.BLOCK <= samples <= 9 * BUFFER + probe.BLOCK, samples
            assert abs(step) > 6
    s = r['stream']
    assert s['received'] >= 0.5 * 6e6 and s['lost'] == 0 and s['seconds'] > 0
    assert 0 < s['peak'] and s['cpu_percent'] >= 0


def test_lost_samples_are_counted():
    lib = FakeAirspyLib(air=probe.SimAir(), auto=False)
    rx = probe.open_raw(lib)

    import time
    stop = threading.Event()

    def feed():
        n = 0
        while not stop.is_set():
            if lib.streaming:
                n += 1
                lib.push(lib.make_buffer(), dropped=BUFFER if n % 5 == 0 else 0)
            time.sleep(0.002)
    t = threading.Thread(target=feed)
    t.start()
    try:
        s = probe.stream(rx, 600e6, seconds=0.3)
    finally:
        stop.set()
        t.join()
        rx.close()
    assert s['lost'] >= BUFFER and s['lost'] % BUFFER == 0 and s['interruptions'] >= 1, s


def run(*args):
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p))
    p = subprocess.run([sys.executable, os.path.join(TOOLS, 'airspy_probe.py')] + list(args),
                       env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=200)
    return p.returncode, p.stdout.decode('utf-8', 'replace')


def test_the_script_writes_its_report(tmp_path):
    code, out = run('--a', '600', '--b', '500', '--trials', '1', '--seconds', '0.3',
                    '--simulate', '--out', str(tmp_path))
    assert code == 0, out[-2000:]
    text = (tmp_path / 'airspy-probe.md').read_text(encoding='utf-8')
    for part in ('SIMULATOR', '3 MS/s', '6 MS/s', 'first buffer', 'until the level is steady',
                 'lost samples', 'CPU', 'settle_samples = 196608'):
        assert part in text, (part, text)


def test_without_the_library_it_says_so(tmp_path):
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in sys.path if p),
               WWB_AIRSPY_LIB=str(tmp_path / 'no_such_library'))
    p = subprocess.run([sys.executable, os.path.join(TOOLS, 'airspy_probe.py'), '--a', '600',
                        '--b', '500', '--out', str(tmp_path)], env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=100)
    out = p.stdout.decode('utf-8', 'replace')
    assert p.returncode == 1 and 'libairspy was not found' in out and 'Traceback' not in out, out
    assert not (tmp_path / 'airspy-probe.md').exists()
    assert airspy.LIBRARY_ENV == 'WWB_AIRSPY_LIB'


def test_the_script_runs_from_the_project_folder_without_installation(tmp_path):
    env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
    p = subprocess.run([sys.executable, os.path.join(TOOLS, 'airspy_probe.py'), '--a', '600',
                        '--b', '500', '--trials', '1', '--seconds', '0.1', '--simulate',
                        '--out', str(tmp_path)], env=env, cwd=str(tmp_path),
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=200)
    assert p.returncode == 0, p.stdout.decode('utf-8', 'replace')[-1500:]
