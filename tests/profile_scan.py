"""Scans with a chosen receiver profile on the RTL-SDR simulator (V23)."""
import pytest

import sim
from wwb_scanner import dongles
from wwb_scanner.scanner import main, sdrwrapper

STRONG_HZ = 475.0e6


class IndexGainSim(sim.FakeRtlSdr):
    """The simulator with the gain list of the Airspy Mini (index 0-21)."""
    def get_gains(self):
        return [10 * i for i in reversed(range(22))]    # the receiver sorts them

    @property
    def gain(self):
        return self._gain

    @gain.setter
    def gain(self, v):
        self._check_open()
        self._gain = float(round(float(v)))
        self.gains_set.append(self._gain)


@pytest.fixture(name='home')
def home_fixture(monkeypatch, tmpdir):
    from wwb_scanner import scan_dll
    from wwb_scanner.utils import dbstore
    monkeypatch.setitem(scan_dll._cache, 'lib', None)
    monkeypatch.setattr(dbstore.DBStore, 'DB_PATH', str(tmpdir.join('db.json')))
    monkeypatch.setattr(dbstore.DBStore, 'SCAN_DB_PATH', str(tmpdir.join('scan_db.json')))
    monkeypatch.setattr(dbstore.db_store, '_db', None)
    monkeypatch.setattr(dbstore.db_store, '_scan_db', None)
    monkeypatch.setenv('HOME', str(tmpdir))
    monkeypatch.setenv('USERPROFILE', str(tmpdir))
    monkeypatch.setenv('WWB_SCANNER_DATA', str(tmpdir.join('data')))
    dongles.reset()
    yield
    dongles.reset()


def make(profile, start=470., end=480., sampling=None, processing=None):
    conf = sim.make_config(start, end, fs=3.0e6 if profile != 'rtlsdr' else 2.4e6)
    if profile != 'rtlsdr':
        conf['device'] = {'profile': profile, 'gain': 10}
    conf['sampling'].update(sampling or {})
    conf['processing'].update(processing or {})
    return conf


def scan(monkeypatch, conf, air, history=None, serial=None):
    made = []
    device = IndexGainSim if conf['device'].get('profile') else sim.FakeRtlSdr

    def factory(serial_number=None, device_index=None):
        made.append(device(air=air))
        return made[-1]
    if serial is not None:
        factory.get_device_serial_addresses = lambda: [serial]
    monkeypatch.setattr(sdrwrapper, 'Airspy' if conf['device'].get('profile') else 'RtlSdr', factory)
    sc = main.Scanner(config=conf, history=history)
    sc.run_scan()
    assert sc.error is None, sc.error
    return sc, made[-1]
