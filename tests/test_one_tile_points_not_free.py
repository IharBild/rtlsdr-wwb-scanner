"""M-5 (deep test of 27.12.2026): a point taken from other tiles because one tile alone showed it may have been an
intermittent transmitter (DMR): it is not called free, and the files of WWB and WSM keep the level that was seen."""
import numpy as np

from wwb_scanner import coordination as C
from wwb_scanner.file_handlers import exporters
from wwb_scanner.scanner import sample_processing as SP
from wwb_scanner.utils import dbstore


class _Tile:
    def __init__(self, db_low, signal):
        self.frequencies = np.array([500.0, 500.025, 500.05])
        self.powers_low = 10. ** (np.asarray(db_low) / 10.)
        self.powers = self.powers_low.copy()
        self.bin_weight = np.ones(3)
        self.signal_mask = np.array(signal)
        self.product_bins = None


class _Spectrum:
    pass


class _Scanner:
    spectrum = _Spectrum()


class _Coll:
    _mark_tile_products = SP.SampleCollection._mark_tile_products

    def __init__(self):
        self.scanner = _Scanner()
        self.sample_sets = {1: _Tile([-100., -67., -100.], [False, True, False]),
                            2: _Tile([-100., -99., -100.], [False, False, False])}


def test_the_point_is_remembered_with_the_level_that_was_seen():
    c = _Coll()
    c._mark_tile_products([1, 2])
    marks = c.scanner.spectrum.one_tile_bands
    assert len(marks) == 1
    assert marks[0]['lo'] < 500.025 < marks[0]['hi'] and marks[0]['db'] == -67.
    assert 'one_tile_bands' in dbstore.MARK_KEYS


def test_such_a_point_is_not_free_and_an_own_frequency_there_is_not_below():
    s = _Spectrum()
    s.one_tile_bands = [{'lo': 500.0125, 'hi': 500.0375, 'db': -67.}]
    unreliable, _weak = C.sensitivity_marks(s)
    f = np.round(np.arange(499., 501.001, .025), 6)
    y = np.full(f.size, -100.)
    got = C.free_ranges(f, y, -90., .2, unreliable)
    assert not any(r['lo'] < 500.025 < r['hi'] for r in got['free'])
    assert C.check_frequencies(f, y, -90., [(500.025, '')], unreliable)[0]['state'] == 'unknown'


def test_the_export_files_keep_the_level_that_was_seen():
    s = _Spectrum()
    s.sample_data = {'frequency': np.array([500.0, 500.025, 500.05]), 'dbFS': np.array([-100., -99., -100.])}
    s.cleanup_info = None
    s.one_tile_bands = [{'lo': 500.0125, 'hi': 500.0375, 'db': -67.}]
    assert exporters.export_dbFS(s).tolist() == [-100., -67., -100.]
