"""Audit C-3 (27.12.2026): Watch let the computer sleep, ended at the first USB error and left the
rows as "Quiet" although nothing listened any more."""
import sim
from test_recheck_narrow import air
from wwb_scanner import scan_dll
from wwb_scanner.scanner import config, main, recheck, sdrwrapper

CANDS = [dict(f=501.3, name='Vocal 1', why='own'), dict(f=560.0, name='Spare', why='own')]


class Receivers(object):
    """RtlSdr(): a new device at every opening, as on the computer; the faults count over all of them."""

    def __init__(self, tones=()):
        self.air, self.faults, self.reads, self.opened = air(*tones), [], 0, []

    def __call__(self, **kw):
        dongle = sim.FakeRtlSdr(air=self.air, faults=[sim.Fault('read_samples', 'raise', self._failing)])
        self.opened.append(dongle)
        return dongle

    def _failing(self, n, freq):
        self.reads += 1
        return any(first <= self.reads <= last for first, last in self.faults)

    def fail(self, count):
        self.faults.append((self.reads + 1, self.reads + count))

    def all_closed(self):
        return not any(d.device_opened for d in self.opened)


def watched(monkeypatch, tmpdir, dongles, rounds, on_round=None):
    monkeypatch.setattr(sdrwrapper, 'RtlSdr', dongles)
    monkeypatch.setitem(scan_dll._cache, 'lib', None)
    monkeypatch.setattr(recheck, 'WATCH_RETRY_S', 0.)
    monkeypatch.setenv('HOME', str(tmpdir))
    seen = []

    def on_pass(rows, n, seconds):
        seen.append([dict(r) for r in rows])
        if on_round is not None:
            on_round(n)
    result = recheck.watch(config.ScanConfig(sim.make_config(470, 600)), CANDS,
                           should_stop=lambda: len(seen) >= rounds, on_pass=on_pass)
    return result, seen


def test_one_usb_error_does_not_end_the_watch(monkeypatch, tmpdir):
    dongles = Receivers([(501.3e6, 0.003)])
    result, seen = watched(monkeypatch, tmpdir, dongles, 3, lambda n: dongles.fail(1) if n == 1 else None)
    assert result.status == 'stopped' and len(seen) == 3 and len(dongles.opened) == 2 and dongles.all_closed()
    assert [r['passes'] for r in result.rows] == [3, 3] and result.rows[0]['seen'] == 3


def test_after_the_watch_is_lost_no_row_says_quiet(monkeypatch, tmpdir):
    dongles = Receivers([(501.3e6, 0.003)])
    result, seen = watched(monkeypatch, tmpdir, dongles, 3, lambda n: dongles.fail(10 ** 9) if n == 1 else None)
    assert result.status == 'error' and 'LIBUSB' in result.text and dongles.all_closed()
    assert len(dongles.opened) == 1 + recheck.WATCH_RETRIES
    assert [r['verdict'] for r in result.rows] == ['unmeasured', 'unmeasured']
    assert not any(r['busy'] for r in result.rows)
    on = result.rows[0]                         # the history stays
    assert on['seen'] == 1 and on['passes'] == 1 and on['last_seen'] is not None and on['max_over_db'] > 10


def test_the_computer_is_kept_awake_while_watching(monkeypatch, tmpdir):
    calls = []
    monkeypatch.setattr(main, 'keep_awake', lambda on: calls.append(on))
    during = []
    watched(monkeypatch, tmpdir, Receivers(), 2, lambda n: during.append(list(calls)))
    assert during == [[True], [True]] and calls == [True, False]
