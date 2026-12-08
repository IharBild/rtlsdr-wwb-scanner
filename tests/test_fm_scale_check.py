"""V23.2 (plan, decision 2 of 06.12.2026): the "Check the frequency scale" button.

FM stations of Europe stand on a 100 kHz grid. If the whole scale of a scan is wrong (trap 39:
a crystal taken from the EEPROM wrongly), the stations do not sit on that grid any more. The check
scans 87.5-108 MHz, takes the strong narrow-enough peaks, and looks at where their centres lie
against the grid. It never fixes anything, never touches the settings or the history, and says
"not checked" (never "ok") when there are too few stations."""
import numpy as np
import pytest

from wwb_scanner.scanner import fm_scale

BIN = 0.025                                    # MHz
F = np.arange(87.0, 108.5, BIN)


def _spectrum(station_mhz, level=-70., floor=-100., shift_mhz=0., seed=1):
    """dBFS/Hz of a band with FM stations (a smooth bump of +-75 kHz around each)."""
    rng = np.random.RandomState(seed)
    p = 10 ** (floor / 10.) * np.ones_like(F)
    for s in station_mhz:
        d = (F - (s + shift_mhz)) / 0.06
        p += 10 ** (level / 10.) * np.exp(-0.5 * d * d)
    y = 10 * np.log10(p) + rng.normal(0, 0.3, F.size)
    return F.copy(), y


GRID = [88.1 + 0.1 * k for k in range(0, 190, 7)]       # 28 stations on the 100 kHz grid


def test_stations_on_the_grid_are_ok():
    r = fm_scale.analyse(*_spectrum(GRID))
    assert r.status == 'ok'
    assert r.stations >= 20
    assert abs(r.median_abs_offset_khz) <= 5.0


@pytest.mark.parametrize('shift_khz', [-60., -45., 40., 50.])
def test_a_scale_shifted_by_half_a_grid_step_is_found(shift_khz):
    r = fm_scale.analyse(*_spectrum(GRID, shift_mhz=shift_khz / 1000.))
    assert r.status == 'shifted'
    assert r.median_abs_offset_khz > fm_scale.OK_MEDIAN_KHZ


def test_stations_in_random_places_are_found():
    rng = np.random.RandomState(7)
    random_stations = list(88.0 + rng.uniform(0, 19.5, 28))
    r = fm_scale.analyse(*_spectrum(random_stations))
    assert r.status == 'shifted'


def test_a_few_stations_are_not_a_check():
    r = fm_scale.analyse(*_spectrum(GRID[:3]))
    assert r.status == 'few'
    assert r.stations == 3
    assert 'not checked' in r.text.lower()


def test_noise_only_is_not_a_check():
    r = fm_scale.analyse(*_spectrum([]))
    assert r.status == 'few' and r.stations == 0


def test_gaps_are_not_filled_and_do_not_break_it():
    f, y = _spectrum(GRID)
    y[100:140] = np.nan                         # a gap in the scan stays a gap
    r = fm_scale.analyse(f, y)
    assert r.status == 'ok'
    assert np.isnan(y[100:140]).all()           # the input is not changed


def test_stations_in_the_gap_are_not_counted():
    f, y = _spectrum(GRID)
    y[:] = np.nan
    r = fm_scale.analyse(f, y)
    assert r.status == 'few' and r.stations == 0


def test_a_flat_top_wide_signal_is_not_a_station():
    """A TV or a data signal 1 MHz wide has no centre that says anything about the grid."""
    f = F.copy()
    y = np.full(f.size, -100.)
    y[(f > 95.0) & (f < 96.0)] = -70.
    r = fm_scale.analyse(f, y)
    assert r.stations == 0 and r.status == 'few'


def test_the_text_names_the_grid_and_the_numbers():
    r = fm_scale.analyse(*_spectrum(GRID, shift_mhz=0.05))
    assert '100 kHz' in r.text and str(r.stations) in r.text


def test_result_as_a_message_has_no_placeholder_of_ok_without_stations():
    r = fm_scale.analyse(*_spectrum([]))
    assert 'ok' not in r.text.lower().split()


# ---- the whole check against the simulator (no dongle) ----

def _patched_dongle(monkeypatch, tmpdir, air):
    from wwb_scanner.scanner import sdrwrapper
    from wwb_scanner import scan_dll
    from wwb_scanner.utils import dbstore
    monkeypatch.setattr(sdrwrapper, 'RtlSdr', lambda serial_number=None, device_index=None: sim.FakeRtlSdr(
        serial_number=serial_number, air=air))
    monkeypatch.setitem(scan_dll._cache, 'lib', None)
    monkeypatch.setattr(dbstore.DBStore, 'DB_PATH', str(tmpdir.join('db.json')))
    monkeypatch.setattr(dbstore.DBStore, 'SCAN_DB_PATH', str(tmpdir.join('scan_db.json')))
    monkeypatch.setattr(dbstore.db_store, '_db', None)
    monkeypatch.setattr(dbstore.db_store, '_scan_db', None)
    monkeypatch.setenv('HOME', str(tmpdir))
    monkeypatch.setenv('USERPROFILE', str(tmpdir))


import sim                                                       # noqa: E402
from wwb_scanner.scanner.config import ScanConfig                # noqa: E402

AIR_STATIONS = [88.1 + 0.7 * k for k in range(0, 28)]


def _air(shift_mhz=0.):
    air = sim.Air(noise=0.01)
    for s in AIR_STATIONS:
        air.tone((s + shift_mhz) * 1e6, 0.03)
    return air


def _base():
    conf = ScanConfig(sim.make_config(470, 700, sweeps=8))          # the user's own range, not FM
    return conf


@pytest.mark.parametrize('shift,status', [(0., 'ok'), (0.05, 'shifted')])
def test_run_check_on_the_simulator(monkeypatch, tmpdir, shift, status):
    _patched_dongle(monkeypatch, tmpdir, _air(shift))
    base = _base()
    before = base.to_json()
    r = fm_scale.run_check(base)
    assert r.status == status, r.text
    assert r.stations >= 20
    assert base.to_json() == before                                        # the user's settings are not changed
    assert not tmpdir.join('scan_db.json').check()              # nothing went into the history


def test_run_check_without_fm_says_not_checked(monkeypatch, tmpdir):
    _patched_dongle(monkeypatch, tmpdir, sim.Air(noise=0.01))
    r = fm_scale.run_check(_base())
    assert r.status == 'few' and 'not checked' in r.text.lower()


def test_run_check_never_raises(monkeypatch, tmpdir):
    class Broken(object):
        def __init__(self, *a, **k):
            raise RuntimeError('boom')
    r = fm_scale.run_check(_base(), scanner_class=Broken)
    assert r.status == 'error' and 'boom' in r.text


@pytest.mark.parametrize('shift,status', [(0., 'ok'), (0.05, 'shifted')])
def test_run_check_on_the_airspy(monkeypatch, tmpdir, shift, status):
    from fake_airspy import FakeAirspyLib
    from test_sdrwrapper_airspy_scan import Backend, no_rtl
    from wwb_scanner.scanner import sdrwrapper
    _patched_dongle(monkeypatch, tmpdir, _air(shift))
    monkeypatch.setattr(sdrwrapper, 'Airspy', Backend(FakeAirspyLib(air=_air(shift))))
    monkeypatch.setattr(sdrwrapper, 'RtlSdr', no_rtl)
    r = fm_scale.run_check(ScanConfig.for_profile('airspy_mini'))
    assert r.status == status, r.text
    assert r.stations >= 20
