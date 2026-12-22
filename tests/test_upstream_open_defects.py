"""Defects of the original design that are open (audit 22.12.2026). Strict: the day one is fixed its test
says so, and the marker goes."""
import numpy as np
import pytest

import sim


@pytest.mark.xfail(strict=True, reason='QA-1: a range of one tile has the DC gap of that tile at its Start')
def test_a_microphone_at_the_start_of_a_narrow_range_is_seen(monkeypatch, tmpdir):
    """470.000-470.500 MHz is one tile centred on 470.000; the +-30 kHz in the middle are dropped and no
    neighbour covers them. A carrier 26 dB below full scale at 470.025 MHz must be in the scan."""
    air = sim.Air(noise=0.01).tone(470.025e6, 0.05)
    scanner, _, _ = sim.run_scan(monkeypatch, tmpdir, 470., 470.5, sdr_kwargs={'air': air})
    f, y = sim.spectrum_arrays(scanner)
    near = np.abs(f - 470.025) < 0.001
    assert near.any(), 'the scan starts at %.3f MHz' % f.min()
    assert y[near].max() > np.median(y) + 20.


@pytest.mark.xfail(strict=True, reason='QA-2: only a new name goes to the history, not a new colour')
def test_the_colour_of_a_scan_opened_from_a_session_is_kept(tmp_db_store):
    """File > Open session shows the scans of the history (load_from_history); Save session writes them from
    the history again, so a colour chosen in between has to be there."""
    pytest.importorskip('PySide6')
    from PySide6 import QtGui
    from wwb_scanner.scan_objects.spectrum import Spectrum
    from wwb_scanner.ui.pyside.graph import SpectrumGraphData
    app = QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])
    sp = Spectrum(name='hall')
    sp.add_sample_set(frequency=np.arange(470., 471., 0.025), dbFS=np.full(40, -90.))
    sp.save_to_dbstore()
    data = SpectrumGraphData()
    assert data.load_from_history(sp.eid)
    data.color = QtGui.QColor('#ff0000')
    assert Spectrum.from_dbstore(eid=sp.eid).color.to_hex() == '#ff0000'
    del app


@pytest.mark.xfail(strict=True, reason='QA-3: BaseExporter.__call__ and write_file both build the data')
@pytest.mark.parametrize('ext', ['sdb2', 'sdb', 'sdb3'])
def test_an_export_warns_once(tmp_path, caplog, ext):
    from wwb_scanner.scan_objects.spectrum import Spectrum
    sp = Spectrum(name='vhf')
    f = np.arange(960, 2400) * 0.025               # 24-60 MHz: WWB takes nothing below 30
    sp.add_sample_set(frequency=f, dbFS=np.full(f.size, -90.))
    with caplog.at_level('WARNING', logger='wwb_scanner'):
        sp.export_to_file(filename=str(tmp_path / ('a.' + ext)))
    assert sum('30-2000 MHz' in r.getMessage() for r in caplog.records) == 1
