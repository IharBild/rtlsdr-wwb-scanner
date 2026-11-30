"""V23, stage 4: a saved scan names its receiver (device_key, sample_rate, bits,
gain); a file without these fields is an RTL-SDR scan.
"""
import os

import numpy as np
import pytest

import sim
from profile_scan import home_fixture, make, scan

__all__ = ['home_fixture']          # the fixture 'home' of profile_scan
pytestmark = pytest.mark.usefixtures('home')


# --- what a saved scan says about its receiver --------------------------------

def points_file(sc):
    from wwb_scanner.utils.dbstore import db_store
    rec = db_store.get_all_scans()[sc.spectrum.eid]
    return os.path.join(db_store.scans_dir, rec['sample_data_file'])


@pytest.mark.parametrize('profile,meta', [
    ('rtlsdr', ('rtlsdr', 2.4e6, 8, 33.8)), ('airspy_mini', ('airspy_mini', 3.0e6, 12, 10.))])
def test_history_and_export_keep_the_receiver(monkeypatch, tmpdir, profile, meta):
    from wwb_scanner.scan_objects import Spectrum
    sc, _ = scan(monkeypatch, make(profile, end=474.), sim.Air(), history='default')
    with np.load(points_file(sc), allow_pickle=False) as z:
        got = (str(z['device_key'][0]), float(z['sample_rate'][0]), int(z['bits'][0]),
               float(z['gain'][0]))
    assert got[:3] == meta[:3] and got[3] == pytest.approx(meta[3])
    want = dict(zip(('device_key', 'sample_rate', 'bits', 'gain'), meta))
    loaded = Spectrum.from_dbstore(eid=sc.spectrum.eid)
    assert loaded.receiver_info == want
    out = str(tmpdir.join('scan.npz'))
    loaded.export_to_file(filename=out)
    assert Spectrum.import_from_file(out).receiver_info == want


def test_a_scan_without_these_fields_is_an_rtl_scan(tmpdir):
    from wwb_scanner.scan_objects import Spectrum
    from wwb_scanner.scan_objects.samplearray import SampleArray
    old = str(tmpdir.join('v2214.npz'))
    points = SampleArray.create(frequency=np.arange(470., 471., 0.025),
                                dbFS=np.full(40, -90.))
    np.savez(old, sample_data=points.data)
    s = Spectrum.import_from_file(old)
    assert s.receiver_info == dict(device_key='rtlsdr', sample_rate=None, bits=8, gain=None)
    out = str(tmpdir.join('again.npz'))
    s.export_to_file(filename=out)
    with np.load(out) as z:
        assert 'device_key' not in z.files          # nothing is invented


@pytest.mark.parametrize('bad', [
    dict(device_key=np.array([1.5])), dict(device_key=np.array(['x' * 500])),
    dict(device_key=np.array(['rtlsdr']), bits=np.array(['many'])),
    dict(device_key=np.array(['rtlsdr']), sample_rate=np.array([np.nan]))])
def test_damaged_receiver_fields_are_not_used(tmpdir, bad):
    from wwb_scanner.scan_objects import Spectrum
    from wwb_scanner.scan_objects.samplearray import SampleArray
    path = str(tmpdir.join('bad.npz'))
    points = SampleArray.create(frequency=np.arange(470., 471., 0.025),
                                dbFS=np.full(40, -90.))
    np.savez(path, sample_data=points.data, **bad)
    s = Spectrum.import_from_file(path)
    info = s.receiver_info
    assert s.sample_data.size == 40 and info['device_key'] == 'rtlsdr'
    assert info['sample_rate'] is None and info['bits'] == 8
