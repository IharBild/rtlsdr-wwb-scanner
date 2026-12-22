"""V23.6: the narrow re-read of candidates (owner, 22.12.2026). After a scan the dongle reads a few chosen
frequencies again for longer and with bins of about 300 Hz: an unmodulated carrier stands out about 19 dB more
than in a 25 kHz bin, and a line that sits on the dongle's own grid, within a few hundred Hz of it, is told apart
from a transmitter that is a few kHz off. The scan is not changed. Nothing here was measured on a dongle."""
import numpy as np
import pytest

import sim
from wwb_scanner.scanner import recheck
from wwb_scanner.scan_objects.samplearray import SampleArray
from wwb_scanner.scan_objects.spectrum import Spectrum

FS = 2.4e6


def air(*tones, noise=0.01, bands=()):
    a = sim.Air(noise=noise)
    for f, amp in tones:
        a.tone(f, amp)
    for lo, hi, amp in bands:
        a.band(lo, hi, amp)
    return a


def read(a, f_hz, n=240000, offset=400e3):
    """A record of the air with the tuner ``offset`` below ``f_hz``."""
    centre = f_hz - offset
    return a.iq(centre, FS, n, 3), centre


def test_a_carrier_off_the_own_grid_is_named_with_its_offset():
    iq, fc = read(air((501.3e6 + 1700, 0.001)), 501.3e6)
    r = recheck.analyse(iq, FS, fc, 501.3e6)
    assert r['verdict'] == 'carrier'
    assert abs(r['offset_hz'] - 1700) < 150
    assert r['over_db'] > 10


def test_a_carrier_too_weak_for_a_25_khz_bin_is_found_narrow():
    # amplitude 0.0004 at noise 0.01: +0.3 dB in a bin of 37.5 kHz ENBW, about +10 dB at 440 Hz ENBW
    iq, fc = read(air((501.3e6, 0.0004)), 501.3e6)
    assert recheck.analyse(iq, FS, fc, 501.3e6)['verdict'] == 'carrier'


def test_noise_alone_is_nothing():
    iq, fc = read(air(), 501.3e6)
    r = recheck.analyse(iq, FS, fc, 501.3e6)
    assert r['verdict'] == 'nothing' and r['offset_hz'] is None


def test_a_wide_signal_is_not_called_a_carrier():
    iq, fc = read(air(bands=[(501.3e6 - 60e3, 501.3e6 + 60e3, 0.04)]), 501.3e6)       # +12 dB
    assert recheck.analyse(iq, FS, fc, 501.3e6)['verdict'] == 'wide'


def test_a_line_on_the_own_grid_within_a_few_hundred_hz_is_the_own_spur():
    iq, fc = read(air((489.6e6 - 98, 0.003)), 489.6e6)
    r = recheck.analyse(iq, FS, fc, 489.6e6, own_grid=(489.6,))
    assert r['verdict'] == 'own'
    assert abs(r['offset_hz'] + 98) < 150


def test_a_transmitter_on_the_grid_frequency_but_kilohertz_off_is_a_carrier():
    iq, fc = read(air((489.6e6 - 1994, 0.003)), 489.6e6)
    r = recheck.analyse(iq, FS, fc, 489.6e6, own_grid=(489.6,))
    assert r['verdict'] == 'carrier' and abs(r['offset_hz'] + 1994) < 150


def test_a_weaker_transmitter_beside_the_own_spur_is_reported():
    # the case of DSP-1: the spur is stronger and the microphone would be hidden with it
    iq, fc = read(air((489.6e6 - 98, 0.004), (489.6e6 - 2500, 0.0015)), 489.6e6)
    r = recheck.analyse(iq, FS, fc, 489.6e6, own_grid=(489.6,))
    assert r['verdict'] == 'carrier' and r['own_too']
    assert abs(r['offset_hz'] + 2500) < 150


def test_a_very_strong_line_on_the_grid_is_a_transmitter():
    # no own spur is more than 20 dB over the floor of a scan (cleanup.SPUR_HIDE_MAX_DB)
    iq, fc = read(air((489.6e6 - 98, 0.2)), 489.6e6)
    assert recheck.analyse(iq, FS, fc, 489.6e6, own_grid=(489.6,))['verdict'] == 'carrier'


def test_the_plan_reads_frequencies_of_one_tile_together():
    groups = recheck.plan([489.6, 489.85, 510.0, 490.05])
    assert [g[1] for g in groups] == [[489.6, 489.85, 490.05], [510.0]]
    for centre, freqs in groups:
        for f in freqs:
            off = f * 1e6 - centre
            assert 200e3 <= off <= 0.39 * FS          # away from DC, inside the usable part


def spectrum(points, info=None, step=0.025):
    """A scan 500-510 MHz with a flat floor at -100 and ``{MHz: dB over}``."""
    f = np.round(np.arange(500.0, 510.0 + step / 2, step), 3)
    y = np.full(f.size, -100.0)
    for mhz, over in points.items():
        y[np.argmin(np.abs(f - mhz))] += over
    s = Spectrum()
    s.sample_data = SampleArray.create(frequency=f, dbFS=y)
    if info is not None:
        s.cleanup_info = info
    return s


def test_candidates_are_marks_then_hidden_spurs_then_weak_peaks():
    s = spectrum({501.0: 30.0, 502.0: 4.0, 503.0: 2.0},
                 info={'spurs_removed': [504.0], 'spurs_kept': [[505.0, 25.0]]})
    got = recheck.candidates(s, marks=[507.5])
    assert [(c['f'], c['why']) for c in got] == [
        (507.5, 'marker'), (504.0, 'hidden'), (505.0, 'kept'), (502.0, 'weak'), (503.0, 'weak')]


def test_candidates_are_limited_and_without_doubles():
    s = spectrum({502.0: 4.0}, info={'spurs_removed': [504.0, 504.01], 'own_lines_hidden': [502.0]})
    got = recheck.candidates(s, marks=[504.0], limit=2)
    assert [(c['f'], c['why']) for c in got] == [(504.0, 'marker'), (502.0, 'hidden')]


def test_a_scan_without_points_has_no_candidates():
    assert recheck.candidates(Spectrum()) == []


def run(monkeypatch, tmpdir, cands, tones, **kw):
    """recheck.run against the dongle simulator; returns (result, dongles made)."""
    from wwb_scanner.scanner import sdrwrapper
    from wwb_scanner import scan_dll
    made = []

    def factory(serial_number=None, device_index=None):
        made.append(sim.FakeRtlSdr(air=air(*tones)))
        return made[-1]
    monkeypatch.setattr(sdrwrapper, 'RtlSdr', factory)
    monkeypatch.setitem(scan_dll._cache, 'lib', None)
    monkeypatch.setenv('HOME', str(tmpdir))
    monkeypatch.setenv('USERPROFILE', str(tmpdir))
    from wwb_scanner.scanner import config
    base = config.ScanConfig(sim.make_config(470, 600))
    return recheck.run(base, cands, **kw), made


def test_the_check_reads_the_dongle_and_closes_it(monkeypatch, tmpdir):
    cands = [dict(f=501.3, why='marker'), dict(f=501.5, why='weak'), dict(f=520.0, why='weak')]
    result, made = run(monkeypatch, tmpdir, cands, [(501.3e6 + 900, 0.001)])
    assert result.status == 'ok'
    assert [(r['f'], r['why'], r['verdict']) for r in result.rows] == [
        (501.3, 'marker', 'carrier'), (501.5, 'weak', 'nothing'), (520.0, 'weak', 'nothing')]
    sdr = made[-1]
    assert len(made) == 1 and not sdr.device_opened and sdr.closed_under_call == 0
    assert len(sdr.tuned) == 2                     # two tiles for the three frequencies


def test_stop_ends_the_check_with_what_was_read(monkeypatch, tmpdir):
    cands = [dict(f=501.3, why='marker'), dict(f=520.0, why='weak')]
    calls = []

    def stop():
        calls.append(1)
        return len(calls) > 1
    result, made = run(monkeypatch, tmpdir, cands, [], should_stop=stop)
    assert result.status == 'stopped' and [r['f'] for r in result.rows] == [501.3]
    assert not made[-1].device_opened


def test_a_usb_error_is_reported_and_the_dongle_closed(monkeypatch, tmpdir):
    from wwb_scanner.scanner import sdrwrapper
    from wwb_scanner import scan_dll
    sdr = sim.FakeRtlSdr(faults=[sim.Fault('read_samples', 'raise', lambda n, f: True)])
    monkeypatch.setattr(sdrwrapper, 'RtlSdr', lambda **kw: sdr)
    monkeypatch.setitem(scan_dll._cache, 'lib', None)
    monkeypatch.setenv('HOME', str(tmpdir))
    monkeypatch.setenv('USERPROFILE', str(tmpdir))
    from wwb_scanner.scanner import config
    result = recheck.run(config.ScanConfig(sim.make_config(470, 600)), [dict(f=501.3, why='marker')])
    assert result.status == 'error' and 'LIBUSB' in result.text
    assert not sdr.device_opened


def test_the_check_needs_candidates(monkeypatch, tmpdir):
    result, made = run(monkeypatch, tmpdir, [], [])
    assert result.status == 'none' and made == []


# --- occupied must not read as free: a signal wider than the span the floor is read in --------------------------

@pytest.mark.parametrize('width', [600e3, 1.2e6])
def test_inside_a_signal_wider_than_the_floor_span_is_not_nothing(width):
    iq, fc = read(air(bands=[(501.3e6 - width / 2, 501.3e6 + width / 2, 0.04)]), 501.3e6)
    r = recheck.analyse(iq, FS, fc, 501.3e6)
    assert r['verdict'] == 'wide' and r['over_db'] > 6, r


def test_a_multiplex_over_the_whole_record_is_known_from_the_scan():
    iq, fc = read(air(bands=[(495e6, 507e6, 0.2)]), 501.3e6)
    assert recheck.analyse(iq, FS, fc, 501.3e6, raised=True)['verdict'] == 'wide'


def test_a_multiplex_that_comes_later_is_seen_against_the_earlier_floor():
    quiet, fc = read(air(), 501.3e6)
    before = recheck.analyse(quiet, FS, fc, 501.3e6)
    loud, fc = read(air(bands=[(495e6, 507e6, 0.2)]), 501.3e6)
    r = recheck.analyse(loud, FS, fc, 501.3e6, ref_floor=before['floor_db'])
    assert r['verdict'] == 'wide', (before, r)


def test_a_scan_marks_the_points_inside_a_broad_signal():
    f = np.arange(495.0, 525.0, 0.025)
    y = np.full(f.size, -100.0)
    y[(f > 500.0) & (f < 508.0)] = -80.0          # a multiplex
    y[np.argmin(np.abs(f - 515.0))] = -92.0       # a narrow weak peak
    s = Spectrum()
    s.sample_data = SampleArray.create(frequency=f, dbFS=y)
    got = dict((c['f'], c.get('raised', False)) for c in recheck.candidates(s, marks=[504.0, 515.0]))
    assert got[504.0] is True and got[515.0] is False, got


# --- View > Watch: the same readings again and again, with a history per frequency ------------------------------

def watched(monkeypatch, tmpdir, cands, dongle, rounds=3, stop_after=None):
    from wwb_scanner.scanner import sdrwrapper, config
    from wwb_scanner import scan_dll
    monkeypatch.setattr(sdrwrapper, 'RtlSdr', lambda **kw: dongle)
    monkeypatch.setitem(scan_dll._cache, 'lib', None)
    monkeypatch.setenv('HOME', str(tmpdir))
    monkeypatch.setenv('USERPROFILE', str(tmpdir))
    seen = []
    result = recheck.watch(config.ScanConfig(sim.make_config(470, 600)), cands,
                           should_stop=lambda: len(seen) >= rounds,
                           on_pass=lambda rows, n, seconds: seen.append((n, [dict(r) for r in rows])))
    return result, seen


def test_watch_list_is_own_frequencies_then_markers_without_doubles():
    got = recheck.watch_list(own=[(518.2, 'Vocal 1'), (519.0, '')], marks=[518.2, 520.0])
    assert [(c['f'], c['why'], c['name']) for c in got] == [(518.2, 'own', 'Vocal 1'), (519.0, 'own', ''),
                                                           (520.0, 'marker', '')]
    assert len(recheck.watch_list(own=[(500 + i, '') for i in range(60)])) == recheck.MAX_WATCH


def test_watch_counts_the_rounds_with_a_signal(monkeypatch, tmpdir):
    dongle = sim.FakeRtlSdr(air=air((501.3e6, 0.003)))
    cands = recheck.watch_list(own=[(501.3, 'Vocal 1'), (560.0, 'Spare')])
    result, seen = watched(monkeypatch, tmpdir, cands, dongle)
    assert result.status == 'stopped' and result.text == 'Watch stopped after 3 rounds.'
    assert [n for n, _ in seen] == [1, 2, 3]
    on, spare = result.rows
    assert on['name'] == 'Vocal 1' and on['busy'] and on['seen'] == 3 and on['passes'] == 3
    assert on['max_over_db'] > 10 and on['last_seen'] is not None
    assert not spare['busy'] and spare['seen'] == 0 and spare['last_seen'] is None and spare['max_over_db'] is None
    assert not dongle.device_opened


def test_watch_keeps_the_history_when_the_signal_goes(monkeypatch, tmpdir):
    a = air((501.3e6, 0.003))
    dongle = sim.FakeRtlSdr(air=a)
    from wwb_scanner.scanner import sdrwrapper, config
    from wwb_scanner import scan_dll
    monkeypatch.setattr(sdrwrapper, 'RtlSdr', lambda **kw: dongle)
    monkeypatch.setitem(scan_dll._cache, 'lib', None)
    monkeypatch.setenv('HOME', str(tmpdir))
    rounds = []

    def on_pass(rows, n, seconds):
        rounds.append(dict(rows[0]))
        del a.tones[:]                      # the microphone is switched off after the first round
    recheck.watch(config.ScanConfig(sim.make_config(470, 600)), [dict(f=501.3, name='', why='own')],
                  should_stop=lambda: len(rounds) >= 2, on_pass=on_pass)
    assert rounds[1]['seen'] == 1 and rounds[1]['passes'] == 2 and not rounds[1]['busy']
    assert rounds[1]['max_over_db'] == rounds[0]['max_over_db']
    assert rounds[1]['last_seen'] == rounds[0]['last_seen']


def test_watch_skips_what_the_receiver_can_not_tune_to(monkeypatch, tmpdir):
    dongle = sim.FakeRtlSdr(air=air())
    result, _ = watched(monkeypatch, tmpdir, recheck.watch_list(own=[(501.3, ''), (1920.0, 'DECT')]), dongle, rounds=1)
    assert [r['f'] for r in result.rows] == [501.3]
    result, seen = watched(monkeypatch, tmpdir, recheck.watch_list(own=[(1920.0, 'DECT')]),
                           sim.FakeRtlSdr(air=air()), rounds=1)
    assert result.status == 'none' and not seen


def test_watch_ends_with_a_message_on_a_usb_error(monkeypatch, tmpdir):
    dongle = sim.FakeRtlSdr(faults=[sim.Fault('read_samples', 'raise', lambda n, f: True)])
    result, _ = watched(monkeypatch, tmpdir, [dict(f=501.3, name='', why='own')], dongle)
    assert result.status == 'error' and 'LIBUSB' in result.text and not dongle.device_opened
