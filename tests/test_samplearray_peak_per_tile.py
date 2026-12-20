"""V23.5 (expert review DSP-2): a second row of the scan, "peak per tile".

Tiles that cover the same frequency are averaged as power, so a signal that was in one of two tiles reads
3 dB lower in the scan (a burst: lower still). The peak row keeps the highest reading of every point, as
measured. It never replaces the averaged row; it only comes beside it."""
import numpy as np

from wwb_scanner.scan_objects.samplearray import SampleArray
from wwb_scanner.scan_objects.spectrum import Spectrum
from wwb_scanner.utils import dbmath


def _tile(freqs, dbs):
    return dict(frequency=np.asarray(freqs, dtype=np.float64), dbFS=np.asarray(dbs, dtype=np.float64))


def test_a_point_seen_by_one_of_two_tiles_keeps_its_peak():
    sd = SampleArray()
    sd.insert_sorted(SampleArray.create(**_tile([100.0, 100.025, 100.05], [-100., -60., -100.])))
    sd.insert_sorted(SampleArray.create(**_tile([100.05, 100.075, 100.1], [-100., -100., -100.])))
    avg = sd['dbFS']
    peak = sd.peak_dbFS()
    assert peak.shape == avg.shape
    assert np.all(peak >= avg - 1e-9)
    f = sd['frequency']
    i = int(np.argmin(np.abs(f - 100.05)))
    assert abs(avg[i] - (-100.)) < 1e-6 and abs(peak[i] - (-100.)) < 1e-6
    # now the same point read at -70 and at -100 by two tiles: the scan says -73, the peak -70
    sd2 = SampleArray()
    sd2.insert_sorted(SampleArray.create(**_tile([100.0, 100.025], [-100., -70.])))
    sd2.insert_sorted(SampleArray.create(**_tile([100.025, 100.05], [-100., -100.])))
    j = int(np.argmin(np.abs(sd2['frequency'] - 100.025)))
    assert abs(sd2['dbFS'][j] - dbmath.to_dB((dbmath.from_dB(-70.) + dbmath.from_dB(-100.)) / 2)) < 1e-6
    assert abs(sd2.peak_dbFS()[j] - (-70.)) < 1e-6
    assert sd2.peak_dbFS()[j] - sd2['dbFS'][j] > 2.9          # about 3 dB


def test_points_of_one_tile_have_the_peak_of_their_own_level():
    sd = SampleArray.create(**_tile([1.0, 2.0, 3.0], [-90., -80., -70.]))
    assert np.allclose(sd.peak_dbFS(), sd['dbFS'])


def test_the_peak_follows_a_big_scan_merged_tile_by_tile():
    # the fast path of insert_sorted (only the end of the array overlaps) must give the same peak as the slow one
    rng = np.random.default_rng(3)
    fast, slow_tiles = SampleArray(), []
    for k in range(12):
        f = 100.0 + k * 0.5 + np.arange(40) * 0.025          # tiles overlap by half
        y = -100. + rng.normal(0, 3, 40)
        slow_tiles.append((f, y))
        fast.insert_sorted(SampleArray.create(**_tile(f, y)))
    allf = np.concatenate([t[0] for t in slow_tiles])
    ally = np.concatenate([t[1] for t in slow_tiles])
    keys = np.rint(allf * 1e6).astype(np.int64)
    for key, f in zip(np.unique(keys), fast['frequency']):
        assert key == int(round(f * 1e6))
    want = np.array([ally[keys == k].max() for k in np.unique(keys)])
    assert np.allclose(fast.peak_dbFS(), want, atol=1e-9)


def test_crop_and_keep_ranges_keep_the_peak_with_its_point():
    sd = SampleArray()
    sd.insert_sorted(SampleArray.create(**_tile([1.0, 2.0, 3.0, 4.0], [-90., -80., -70., -60.])))
    sd.insert_sorted(SampleArray.create(**_tile([2.0, 3.0], [-100., -50.])))
    before = dict(zip(np.round(sd['frequency'], 3), sd.peak_dbFS()))
    sd.crop(2.0, 3.0)
    assert sd.size == 2 and sd.peak_dbFS().size == 2
    for f, p in zip(sd['frequency'], sd.peak_dbFS()):
        assert abs(p - before[round(f, 3)]) < 1e-9
    sd.keep_ranges([(3.0, 3.0)])
    assert sd.peak_dbFS().size == 1 and abs(sd.peak_dbFS()[0] - (-50.)) < 1e-9


def test_a_peak_is_never_below_the_scan_after_the_values_are_set_by_hand():
    # values written straight into the points (clean scan, imported file) leave the peak where it was; the peak
    # row of such an array is then no lower than what the points say
    sd = SampleArray.create(**_tile([1.0, 2.0], [-90., -90.]))
    sd.data['dbFS'][:] = -60.
    sd.data['magnitude'][:] = dbmath.from_dB(-60.)
    assert np.all(sd.peak_dbFS() >= -60. - 1e-9)


def test_intermittent_points_names_where_the_average_hides_a_signal():
    sd = SampleArray()
    sd.insert_sorted(SampleArray.create(**_tile([100.0, 100.025, 100.05], [-100., -60., -100.])))
    sd.insert_sorted(SampleArray.create(**_tile([100.025, 100.05, 100.075], [-100., -100., -100.])))
    sp = Spectrum()
    sp.sample_data = sd
    from wwb_scanner.scan_objects.peak import intermittent
    found = intermittent(sp, min_db=2.5)
    assert len(found) == 1
    f, gap = found[0]
    assert abs(f - 100.025) < 1e-6 and 2.9 < gap < 3.2
    assert intermittent(sp, min_db=6.0) == []
    assert intermittent(Spectrum(), min_db=2.5) == []


def test_the_note_names_the_largest_difference():
    from wwb_scanner.scan_objects.peak import intermittent_note
    sd = SampleArray()
    sd.insert_sorted(SampleArray.create(**_tile([100.0, 100.025], [-100., -50.])))
    sd.insert_sorted(SampleArray.create(**_tile([100.025, 100.05], [-100., -100.])))
    sp = Spectrum()
    sp.sample_data = sd
    note = intermittent_note(sp, min_db=2.5)
    assert '1 point(s)' in note and '100.025 MHz' in note and '3.0 dB' in note
    assert intermittent_note(sp, min_db=6.0) == ''
