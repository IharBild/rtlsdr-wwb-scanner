"""V23.5 (expert review DSP-2): the peak row of a scan is kept with it: history, .npz export and import."""
import os

import numpy as np
import pytest

import sim
from profile_scan import home_fixture, make, scan

__all__ = ['home_fixture']
pytestmark = pytest.mark.usefixtures('home')


def _points_file(sc):
    from wwb_scanner.utils.dbstore import db_store
    rec = db_store.get_all_scans()[sc.spectrum.eid]
    return os.path.join(db_store.scans_dir, rec['sample_data_file'])


def test_a_scan_keeps_its_peak_row_in_history_and_in_npz(monkeypatch, tmpdir):
    from wwb_scanner.scan_objects import Spectrum
    sc, _ = scan(monkeypatch, make('rtlsdr', end=476.), sim.Air(), history='default')
    sd = sc.spectrum.sample_data
    peak = sd.peak_dbFS()
    assert peak.shape == sd['dbFS'].shape
    assert np.all(peak >= np.asarray(sd['dbFS']) - 1e-9)
    # the tiles overlap, so somewhere the peak is above the average
    assert np.any(peak - np.asarray(sd['dbFS']) > 0.05)
    with np.load(_points_file(sc), allow_pickle=False) as z:
        assert 'peak_dbFS' in z.files and z['peak_dbFS'].shape == peak.shape
    loaded = Spectrum.from_dbstore(eid=sc.spectrum.eid)
    assert np.allclose(loaded.sample_data.peak_dbFS(), peak)
    out = str(tmpdir.join('scan.npz'))
    loaded.export_to_file(filename=out)
    again = Spectrum.import_from_file(out)
    assert np.allclose(again.sample_data.peak_dbFS(), peak)


def test_a_file_without_a_peak_row_reads_the_peak_as_the_points(tmpdir):
    from wwb_scanner.scan_objects import Spectrum
    sp = Spectrum()
    sp.add_sample_set(frequency=np.array([100.0, 100.025]), dbFS=np.array([-90., -80.]))
    out = str(tmpdir.join('plain.npz'))
    sp.export_to_file(filename=out)
    with np.load(out, allow_pickle=False) as z:
        assert 'peak_dbFS' not in z.files            # nothing to say beyond the points: not stored
    got = Spectrum.import_from_file(out)
    assert np.allclose(got.sample_data.peak_dbFS(), got.sample_data['dbFS'])
