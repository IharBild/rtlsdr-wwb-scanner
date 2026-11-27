"""V22.14, block 4: settings of a scan are checked in one place."""
import pytest

import sim
from wwb_scanner import service
from wwb_scanner.receivers.rtlsdr import if_bandwidth_for
from wwb_scanner.scanner import config as C
from wwb_scanner.scanner.config import ScanConfig, effective_window
from wwb_scanner.scanner.sample_processing import classify_peak

NAN, INF = float('nan'), float('inf')


def _cfg(section='sampling', **kw):
    conf = ScanConfig(sim.make_config(470, 476))
    for k, v in kw.items():
        getattr(conf, section)[k] = v
    return conf


def test_factory_settings_are_accepted():
    assert ScanConfig().settings_problem() is None
    assert ScanConfig().check() is None


@pytest.mark.parametrize('value,want', [
    (1, 1.), (-2.5, -2.5), ('3', 3.), (True, None), (False, None), (None, None), ('x', None),
    (NAN, None), (INF, None), (-INF, None), ([1], None),
])
def test_finite_number(value, want):
    assert C.finite_number(value) == want


@pytest.mark.parametrize('field,value,text', [
    ('sample_rate', 'x', 'sample rate'), ('sample_rate', None, 'sample rate'),
    ('sample_rate', NAN, 'sample rate'), ('sample_rate', [2.4e6], 'sample rate'),
    ('sample_rate', 1e300, '900-3200'), ('sample_rate', 0, 'sample rate'),
    ('window_size', 0, 'window size'), ('window_size', -8, 'window size'),
    ('window_size', 7, 'window size'), ('window_size', 96.5, 'window size'),
    ('window_size', NAN, 'window size'), ('window_size', INF, 'window size'),
    ('window_size', 'x', 'window size'), ('window_size', 16385, 'window size'),
    ('window_size', 4096, 'at least the window'),
    ('samples_per_sweep', 0, 'Samples Per Sweep'), ('samples_per_sweep', 95, 'at least the window'),
    ('samples_per_sweep', 2048.5, 'Samples Per Sweep'), ('samples_per_sweep', 'x', 'Samples Per Sweep'),
    ('samples_per_sweep', NAN, 'Samples Per Sweep'), ('samples_per_sweep', 10 ** 8, 'limit is'),
    ('sweeps_per_scan', 0, 'Sweeps Per Scan'), ('sweeps_per_scan', 1.9, 'Sweeps Per Scan'),
    ('sweeps_per_scan', -1, 'Sweeps Per Scan'), ('sweeps_per_scan', INF, 'Sweeps Per Scan'),
    ('sweeps_per_scan', 100000, 'limit is'),
    ('sweep_overlap_ratio', 'x', 'overlap'), ('sweep_overlap_ratio', NAN, 'overlap'),
    ('sweep_overlap_ratio', -0.5, 'overlap'),
    ('tile_keep_ratio', 0, 'tile_keep_ratio'), ('tile_keep_ratio', -0.1, 'tile_keep_ratio'),
    ('tile_keep_ratio', 0.51, 'tile_keep_ratio'), ('tile_keep_ratio', NAN, 'tile_keep_ratio'),
    ('tile_center_gap_hz', -1, 'tile_center_gap_hz'), ('tile_center_gap_hz', 2e6, 'tile_center_gap_hz'),
    ('tile_center_gap_hz', NAN, 'tile_center_gap_hz'),
])
def test_unusable_sampling_setting_has_a_clear_text(field, value, text):
    conf = _cfg(**{field: value})
    why = conf.settings_problem()
    assert why and text in why, why
    assert conf.check() and text in conf.check()


@pytest.mark.parametrize('field,value', [
    ('window_size', None), ('window_size', 8), ('window_size', 2048), ('window_size', 96.0),
    ('sweeps_per_scan', 1), ('tile_keep_ratio', None), ('tile_keep_ratio', 0.5),
    ('tile_center_gap_hz', 0), ('sample_rate', 225001), ('sample_rate', 300000),
    ('sample_rate', 900001), ('sample_rate', 3.2e6),
])
def test_usable_sampling_setting(field, value):
    assert _cfg(**{field: value}).check() is None


@pytest.mark.parametrize('rate', [225000, 300001, 900000, 3200001, 500e3])
def test_sample_rate_limits_are_exact(rate):
    assert '900-3200' in _cfg(sample_rate=rate).device_problem()


def test_rate_text_has_no_exponent():
    why = _cfg(sample_rate=1e9).device_problem()
    assert '1000000 kHz' in why and 'e+' not in why


def test_tile_time_limit():
    # 4 M samples fit the sample limit but take 16 s at 250 kS/s, 8 M take 33 s
    assert _cfg(sample_rate=250e3, samples_per_sweep=4096, sweeps_per_scan=1000).check() is None
    why = _cfg(sample_rate=250e3, samples_per_sweep=4096, sweeps_per_scan=2000).check()
    assert 'would take' in why


@pytest.mark.parametrize('value', [True, 'x'])
def test_gain_and_correction_that_are_not_numbers(value):
    assert 'gain must be' in _cfg('device', gain=value).check()
    assert 'ppm' in _cfg('device', freq_correction=value).check()


def test_gain_none():
    assert 'gain is not set' in _cfg('device', gain=None).check()


@pytest.mark.parametrize('ranges', [[[470]], [['a', 'b']], [None], 5])
def test_malformed_ranges(ranges):
    conf = ScanConfig()
    conf.scan_ranges = ranges
    assert 'ranges are not usable' in conf.check()
    assert conf.out_of_range() is None


@pytest.mark.parametrize('kind', service.KINDS)
def test_service_refuses_every_kind(kind):
    conf = _cfg(window_size=-8)
    assert 'window size' in service.start_problem(conf, kind)


@pytest.mark.parametrize('field,value', [('window_size', -8), ('samples_per_sweep', 10 ** 9),
                                         ('sweeps_per_scan', 1.5), ('sample_rate', 'x'),
                                         ('tile_keep_ratio', 0)])
def test_scan_with_a_bad_setting_does_not_touch_the_dongle(monkeypatch, field, value):
    from wwb_scanner.scanner import Scanner, sdrwrapper
    made = []
    monkeypatch.setattr(sdrwrapper.SdrWrapper, 'open_sdr', lambda self: made.append(1))
    s = Scanner(config=_cfg(**{field: value}))
    s.run_scan()
    assert not made
    assert s.error is not None and 'dongle stopped' not in str(s.error)


def test_warnings():
    assert 'about 10 dB' in _cfg(sample_rate=3.2e6).warnings()[0]
    assert '1.4 dB' in _cfg(sample_rate=2.56e6).warnings()[0]
    assert _cfg(sample_rate=2.4e6).warnings() == []


@pytest.mark.parametrize('w', [NAN, INF, None, 'x'])
def test_effective_window_bad_window(w):
    with pytest.raises(ValueError, match='window size'):
        effective_window(w, 2.4e6)


@pytest.mark.parametrize('rate', [NAN, INF, None, 'x', 0])
def test_effective_window_bad_rate(rate):
    assert effective_window(96, rate) == 96


@pytest.mark.parametrize('rate', [INF, -INF, NAN, None, 'x'])
def test_if_bandwidth_bad_rate(rate):
    assert if_bandwidth_for(rate) == 0


@pytest.mark.parametrize('floor,drop', [(NAN, 20.), (None, 20.), (-90., NAN), (-90., None)])
def test_classify_peak_without_floor_or_drop(floor, drop):
    assert classify_peak(-40., -40., [-80., -80.], floor, drop) == ('unclear', None)


def test_range_without_a_point_is_an_error_not_an_empty_scan(monkeypatch, tmpdir):
    scanner, sdr, _ = sim.run_scan(monkeypatch, tmpdir, 500., 500.001)
    assert scanner.spectrum.sample_data.size == 0
    assert scanner.error is not None and 'narrower' in str(scanner.error)
