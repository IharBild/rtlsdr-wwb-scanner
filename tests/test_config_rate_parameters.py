"""V23, stage 3: the window, the samples of a tile, the kept part of a tile
and the tile step come from the sample rate and the receiver profile.

RTL-SDR: nothing changes at any sample rate (also held by test_golden.py and
test_bitwise_baseline.py). Other receivers: a tile averages as many Welch
segments as the same settings give on the RTL-SDR at 2.4 MS/s (decision of
the owner, 29.11.2026). Airspy scans here run on the RTL-SDR simulator: only
the arithmetic of the tiles is tested, not an Airspy.
"""
import numpy as np
import pytest

import sim
from wwb_scanner.receivers import profile as profiles
from wwb_scanner.scanner import config as cfgmod
from wwb_scanner.scanner import main, sample_processing as sp

RATES = [(2.4e6, 96), (2.56e6, 102), (3.0e6, 120), (6.0e6, 240)]


def settings(profile='rtlsdr', **sampling):
    conf = cfgmod.ScanConfig.for_profile(profile)
    conf.scan_range = [470., 480.]
    conf.sampling.update(sampling)
    return conf


@pytest.mark.parametrize('fs,window', RATES)
def test_window_size_for(fs, window):
    assert cfgmod.window_size_for(fs) == window
    assert cfgmod.effective_window(96, fs) == window


def test_welch_segments():
    assert cfgmod.welch_segments(81920, 96) == 1705
    assert cfgmod.welch_segments(96, 96) == 1
    assert cfgmod.welch_segments(81920, 97) == (81920 - 48) // 49


@pytest.mark.parametrize('fs,samples', [(3e6, 102400), (6e6, 204800)])
def test_airspy_averages_like_the_rtl(fs, samples):
    conf = settings('airspy_mini', sample_rate=fs)
    assert cfgmod.tile_samples(conf.sampling) == samples
    assert cfgmod.welch_segments(samples, cfgmod.window_size_for(fs)) == 1705


@pytest.mark.parametrize('fs', [3e6, 6e6])
@pytest.mark.parametrize('window,per_sweep,sweeps,follows', [
    (96, 2048, 40, True), (128, 4096, 10, True), (96, 2048, 40, False),
    (97, 1000, 7, True), (None, 2048, 40, True), (1024, 8192, 20, True)])
def test_tile_samples_of_other_settings(fs, window, per_sweep, sweeps, follows):
    s = settings('airspy_mini', sample_rate=fs, window_size=window, samples_per_sweep=per_sweep,
                 sweeps_per_scan=sweeps, window_follows_rate=follows).sampling
    ref = window or 96                                      # the window at 2.4 MS/s
    used = (cfgmod.effective_window(window, fs, follows) if window
            else cfgmod.window_size_for(fs))
    wanted = cfgmod.welch_segments(per_sweep * sweeps, ref)
    n = cfgmod.tile_samples(s)
    assert n % 512 == 0
    assert cfgmod.welch_segments(n, used) >= wanted
    assert cfgmod.welch_segments(n - 512, used) < wanted    # no more than needed


@pytest.mark.parametrize('fs', [1.024e6, 2.048e6, 2.4e6, 2.56e6, 3.2e6])
def test_rtl_tiles_are_the_settings_at_every_rate(fs):
    sc = main.Scanner(config=settings(sample_rate=fs), history=None)
    assert sc.tile_shape() == (40, 2048)


@pytest.mark.parametrize('fs,n', [(3e6, 102400), (6e6, 204800)])
def test_airspy_tile_shape(fs, n):
    sc = main.Scanner(config=settings('airspy_mini', sample_rate=fs), history=None)
    assert sc.tile_shape() == (1, n)
    assert sc.window_size == cfgmod.window_size_for(fs)


@pytest.mark.parametrize('fs,window', RATES)
def test_window_not_set(fs, window):
    sc = main.Scanner(config=settings(sample_rate=fs, window_size=None), history=None)
    assert sc.window_size == window


def test_kept_part_of_a_tile():
    rtl, air = settings(), settings('airspy_mini')
    assert rtl.other_profile() is None and air.other_profile() is profiles.AIRSPY_MINI
    assert sp.tile_keep(rtl.sampling, rtl.other_profile()) == (0.39, 30000.)
    assert sp.tile_keep(air.sampling, air.other_profile()) == (0.4, 30000.)
    air.sampling.tile_keep_ratio = 0.3
    assert sp.tile_keep(air.sampling, air.other_profile()) == (0.3, 30000.)


@pytest.mark.parametrize('keep,ok', [(0.3, True), (0.4, True), (0.401, False), (0.5, False)])
def test_keep_ratio_inside_the_usable_bandwidth(keep, ok):
    why = settings('airspy_mini', tile_keep_ratio=keep).check()
    assert (why is None) == ok, why
    if why:
        assert 'tile_keep_ratio' in why and '0.4' in why


def test_rtl_keep_ratio_rule_is_unchanged():
    assert settings(tile_keep_ratio=0.5).check() is None


def test_airspy_samples_per_sweep_are_counted_at_the_reference_window():
    assert settings('airspy_mini', samples_per_sweep=96).check() is None
    why = settings('airspy_mini', samples_per_sweep=95).check()
    assert why and 'Samples Per Sweep' in why and '96' in why


def test_airspy_tile_limit_counts_the_samples_really_read():
    big = dict(samples_per_sweep=4096, sweeps_per_scan=1000)     # x 2.5 at 6 MS/s
    assert settings(**big).check() is None
    why = settings('airspy_mini', **big).check()
    assert why and 'limit is' in why and str(cfgmod.MAX_SAMPLES_PER_TILE) in why


def test_airspy_centre_gap_is_checked_against_its_kept_half():
    assert settings('airspy_mini', tile_center_gap_hz=2.39e6).check() is None
    assert 'tile_center_gap_hz' in settings('airspy_mini', tile_center_gap_hz=2.4e6).check()


# --- scans of the simulator ---------------------------------------------------

CASES = [pytest.param('rtlsdr', 2.4e6, 0.775, id='rtl-2.4'),
         pytest.param('rtlsdr', 2.56e6, None, id='rtl-2.56'),
         pytest.param('airspy_mini', 3.0e6, 0.975, id='airspy-3'),
         pytest.param('airspy_mini', 6.0e6, 1.95, id='airspy-6')]
CARRIER_HZ = 478.1e6


class IndexGainSim(sim.FakeRtlSdr):
    """The simulator with the gain list of the Airspy Mini (index 0-21)."""
    def get_gains(self):
        return [10 * i for i in range(22)]

    @property
    def gain(self):
        return self._gain

    @gain.setter
    def gain(self, v):
        self._check_open()
        self._gain = float(round(float(v)))
        self.gains_set.append(self._gain)


def scan(monkeypatch, tmpdir, profile, fs, end=486., air=None):
    """A real Scanner.run_scan() of the simulator; returns the scanner."""
    from wwb_scanner import scan_dll
    from wwb_scanner.scanner import sdrwrapper
    from wwb_scanner.utils import dbstore
    if air is None:
        air = sim.Air(noise=0.001).tone(CARRIER_HZ, 0.05)
    conf = sim.make_config(470., end, fs=fs)
    if profile != 'rtlsdr':
        conf['device'] = {'profile': profile, 'gain': 10}
    monkeypatch.setitem(scan_dll._cache, 'lib', None)
    monkeypatch.setattr(dbstore.DBStore, 'DB_PATH', str(tmpdir.join('db.json')))
    monkeypatch.setattr(dbstore.DBStore, 'SCAN_DB_PATH', str(tmpdir.join('scan_db.json')))
    monkeypatch.setattr(dbstore.db_store, '_db', None)
    monkeypatch.setattr(dbstore.db_store, '_scan_db', None)
    monkeypatch.setenv('HOME', str(tmpdir))
    monkeypatch.setenv('USERPROFILE', str(tmpdir))
    monkeypatch.setenv('WWB_SCANNER_DATA', str(tmpdir.join('data')))
    device = sim.FakeRtlSdr if profile == 'rtlsdr' else IndexGainSim
    monkeypatch.setattr(sdrwrapper, 'RtlSdr' if profile == 'rtlsdr' else 'Airspy',
                        lambda serial_number=None, device_index=None: device(air=air))
    sc = main.Scanner(config=conf, history=None)
    sc.run_scan()
    return sc


def points(sc):
    d = sc.spectrum.sample_data
    return np.asarray(d['frequency'], dtype=np.float64), np.asarray(d['dbFS'], dtype=np.float64)


@pytest.mark.parametrize('profile,fs,step', CASES)
def test_scan_has_no_holes_and_no_double_points(monkeypatch, tmpdir, profile, fs, step):
    sc = scan(monkeypatch, tmpdir, profile, fs)
    assert sc.error is None
    f, y = points(sc)
    bin_mhz = fs / sc.window_size / 1e6
    centres = sorted(s.center_frequency for s in sc.sample_collection.sample_sets.values())
    assert len(centres) == len(set(centres))
    if step is not None:
        assert sc.step_size == pytest.approx(step)
        assert np.allclose(np.diff(centres), step * 1e6)
        assert np.allclose(np.diff(f), 0.025, atol=2e-6)        # one grid, no doubles
    assert np.max(np.diff(f)) <= bin_mhz + 2e-6                 # no holes
    # the bins at the centre of the first and the last tile are not used (DC)
    assert f[0] <= 470. + 2 * bin_mhz + 2e-6 and f[-1] >= 486. - 2 * bin_mhz - 2e-6
    assert np.isfinite(y).all()


@pytest.mark.parametrize('profile,fs,n', [('airspy_mini', 3.0e6, 102400),
                                          ('airspy_mini', 6.0e6, 204800),
                                          ('rtlsdr', 2.56e6, 81920)])
def test_scan_reads_the_samples_of_a_tile(monkeypatch, tmpdir, profile, fs, n):
    sizes = []
    real = sp.SampleSet.tile_psd

    def tile_psd(ss, samples):
        sizes.append(np.asarray(samples).size)
        return real(ss, samples)
    monkeypatch.setattr(sp.SampleSet, 'tile_psd', tile_psd)
    sc = scan(monkeypatch, tmpdir, profile, fs, end=474., air=sim.Air(noise=0.01))
    assert sc.error is None and set(sizes) == {n}


def test_carrier_in_the_wwb_export_at_every_window(monkeypatch, tmpdir):
    levels = {}
    for profile, fs, window in (('rtlsdr', 2.4e6, 96), ('rtlsdr', 2.56e6, 102),
                                ('airspy_mini', 3.0e6, 120), ('airspy_mini', 6.0e6, 240)):
        with monkeypatch.context() as m:
            sc = scan(m, tmpdir.mkdir('w%d' % window), profile, fs)
        assert sc.window_size == window
        out = str(tmpdir.join('w%d.csv' % window))
        sc.spectrum.export_to_file(filename=out, frequency_format='khz')
        rows = [line.split(',') for line in open(out, encoding='utf-8').read().split('\n')]
        khz = np.array([int(r[0]) for r in rows])
        db = np.array([float(r[1]) for r in rows])
        assert np.all(np.diff(khz) == 25), 'a false gap at window %d' % window
        f, y = points(sc)
        cell = int(round(CARRIER_HZ / 1e3))
        measured = y[np.abs(f * 1e3 - cell) <= 12.5 + 1e-3].max()
        levels[window] = db[khz == cell][0]
        assert levels[window] == pytest.approx(measured, abs=0.051)
    for window in (102, 120, 240):
        # 102: the bins are 25.098 kHz apart, the carrier is between two of them
        assert levels[window] == pytest.approx(levels[96], abs=1.5 if window == 102 else 1.0), levels
