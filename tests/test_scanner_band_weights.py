"""Gain per band (Scanner._put_bands): the weights of the points (AUD-21:
overlap of tiles, tiles measured again, products of the dongle) stay with the
points when the bands are put together - in the spectrum, the .npz export and
the history."""
import numpy as np

from wwb_scanner.file_handlers import exporters

import sim

RX_NOISE = 0.01


def _scan(monkeypatch, tmpdir):
    """A scan of two gains; also the weight of every point as its band had it
    (the first band wins at a shared edge, as in the stitching)."""
    from wwb_scanner.scanner import main
    bands = {}
    real = main.Scanner.apply_cleanup

    def spy(self):
        real(self)
        sd = self.spectrum.sample_data
        for f, w in zip(sd['frequency'], sd._get_counts()):
            bands.setdefault(int(round(f * 1e6)), float(w))
    monkeypatch.setattr(main.Scanner, 'apply_cleanup', spy)
    air = sim.Air(noise=0.004).tone(520.0e6, 0.35).tone(600.0e6, 0.02)
    sc, _, _ = sim.run_scan(monkeypatch, tmpdir, 470., 700., band_gain=True,
                            sdr_kwargs={'air': air, 'gain_affects': True, 'rx_noise': RX_NOISE},
                            auto_gain=True)
    assert sc.error is None and sc.gain_plan.banded
    return sc, bands


def test_weights_of_the_bands_are_kept(monkeypatch, tmpdir):
    sc, bands = _scan(monkeypatch, tmpdir)
    sd = sc.spectrum.sample_data
    counts = sd.counts_if_weighted()
    assert counts is not None, 'the weights were lost when the bands were put together'
    expected = [bands[int(round(f * 1e6))] for f in sd['frequency']]
    assert np.array_equal(counts, expected)


def test_weights_reach_the_npz_and_the_history(monkeypatch, tmpdir):
    from wwb_scanner.utils import dbstore
    sc, _ = _scan(monkeypatch, tmpdir)
    counts = sc.spectrum.sample_data.counts_if_weighted()
    path = str(tmpdir.join('scan.npz'))
    exporters.NumpyExporter(spectrum=sc.spectrum, filename=path).write_file()
    with np.load(path) as z:
        assert 'counts' in z.files and np.array_equal(z['counts'], counts)
    eid = max(dbstore.db_store.get_all_scans())
    stored = dbstore.db_store.get_scan(eid)['sample_data'].counts_if_weighted()
    assert stored is not None and np.array_equal(stored, counts)
