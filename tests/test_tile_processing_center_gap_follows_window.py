"""V23.5 (expert review DSP-4): the cut around the DC spike of a tile was 30 kHz whatever the window. A window with
a wider main lobe (blackmanharris, flattop) or wider bins spreads the spike over more bins, so the bumps at the
tile centres grew (expert report: +2.3 dB blackmanharris, +7 dB flattop at a DC spike of +19 dB). The cut now
follows the window; with the default (hann, 25 kHz bins) it is exactly the old 30 kHz. A cut set by the user is
used as it is."""
import pytest

from wwb_scanner.scanner import sample_processing as sp


def _s(**kw):
    d = {'sample_rate': 2.4e6, 'window_size': 96, 'window_type': 'hann', 'window_follows_rate': True}
    d.update(kw)
    return d


def _gap(**kw):
    return sp.tile_keep(_s(**kw))[1]


def test_the_default_stays_30_khz():
    assert _gap() == 30000.
    assert sp.tile_keep(None)[1] == 30000.
    assert sp.tile_keep({})[1] == 30000.


def test_wider_main_lobes_cut_more():
    assert _gap(window_type='blackmanharris') == pytest.approx(70000.)
    assert _gap(window_type='flattop') == pytest.approx(90000.)


def test_wider_bins_cut_more_narrower_bins_not_less_than_30_khz():
    assert _gap(window_size=48, window_follows_rate=False) == pytest.approx(60000.)   # 50 kHz bins
    assert _gap(window_size=192, window_follows_rate=False) == 30000.                 # 12.5 kHz bins


def test_the_window_follows_the_rate():
    assert _gap(sample_rate=3.2e6) == 30000.          # 128 points at 3.2 MS/s: 25 kHz bins again
    assert _gap(sample_rate=2.56e6) == pytest.approx(30000., rel=0.01)


def test_the_cut_set_by_the_user_is_kept():
    assert _gap(tile_center_gap_hz=12345., window_type='flattop') == 12345.
    assert _gap(tile_center_gap_hz=0.) == 0.


def test_other_receivers_are_not_touched():
    from wwb_scanner.receivers import profile as rp
    assert sp.tile_keep(_s(window_type='flattop'), rp.AIRSPY_MINI)[1] == -1.0


def test_unknown_window_and_odd_settings_do_not_break():
    assert _gap(window_type='bogus') == 30000.        # unknown = hann (windows.resolve)
    assert _gap(window_size=None) == 30000.
    assert _gap(sample_rate=None) == 30000.
