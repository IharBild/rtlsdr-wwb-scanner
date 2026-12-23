"""V23.5 (expert review DSP-3): a sample rate that is not a multiple of 25 kHz makes the tiles' bins 25.098 kHz
(2.56 MS/s), 24.98 kHz (2.048) or 25.04 kHz (2.88): the points of the scan do not fall on the 25 kHz
channel grid. The settings warn and name the nearest rate with 25 kHz bins. (Since the audit of 22.12.2026
all tiles share one grid at every rate, so overlaps are averaged bin for bin here too.)"""
import pytest

import sim
from wwb_scanner.scanner import config as C
from wwb_scanner.scanner.config import ScanConfig


def _cfg(**kw):
    conf = ScanConfig(sim.make_config(470, 476))
    for k, v in kw.items():
        conf.sampling[k] = v
    return conf


@pytest.mark.parametrize('rate,want', [
    (2.56e6, 2.55e6), (2.048e6, 2.05e6), (2.88e6, 2.875e6), (1.024e6, 1.025e6)])
def test_nearest_rate_with_25_khz_bins(rate, want):
    assert C.rate_for_25khz_bins(rate) == want


@pytest.mark.parametrize('rate', [2.4e6, 2.55e6, 2.05e6, 2.875e6, 3.2e6, 1.0e6])
def test_rates_on_the_grid_have_no_hint(rate):
    assert not any('25 kHz' in w for w in _cfg(sample_rate=rate).warnings())


@pytest.mark.parametrize('rate,suggest', [(2.56e6, '2.55'), (2.048e6, '2.05'), (2.88e6, '2.875')])
def test_rates_off_the_grid_get_a_hint_with_the_better_rate(rate, suggest):
    hints = [w for w in _cfg(sample_rate=rate).warnings() if '25 kHz' in w]
    assert len(hints) == 1 and suggest + ' MS/s' in hints[0]


def test_the_old_rate_warnings_stay_first():
    w = _cfg(sample_rate=2.56e6).warnings()
    assert '1.4 dB' in w[0] and len(w) == 2


def test_no_hint_when_the_window_is_fixed_by_the_user():
    # the user chose a window that does not follow the rate: bins are their decision
    assert not any('25 kHz' in w for w in _cfg(sample_rate=2.56e6, window_size=96,
                                               window_follows_rate=False).warnings())


# PC check, 23.12.2026 (V4, Window Size 240): the hint said that 2.55 MS/s gives 25 kHz points, but the points are
# 10 kHz apart there too. A rate is named only when it really puts the points on the 25 kHz grid.
@pytest.mark.parametrize('rate', [2.56e6, 2.048e6, 2.88e6])
@pytest.mark.parametrize('window', [240, 256, 48])
def test_no_rate_is_named_when_it_would_not_help(rate, window):
    assert not any('25 kHz' in w for w in _cfg(sample_rate=rate, window_size=window).warnings())


def test_no_hint_when_the_points_already_fall_on_the_grid():
    # 480 bins at 2.4 MS/s follow to 512 at 2.56: 5 kHz, every fifth point is a channel
    assert not any('25 kHz' in w for w in _cfg(sample_rate=2.56e6, window_size=480).warnings())


@pytest.mark.parametrize('rate,bins,suggest', [(2.56e6, '12.488', '2.55'), (2.048e6, '12.488', '2.05')])
def test_a_finer_window_that_divides_25_khz_keeps_the_hint_without_promising_25_khz_points(rate, bins, suggest):
    hint, = [w for w in _cfg(sample_rate=rate, window_size=192).warnings() if '25 kHz' in w]
    assert bins + ' kHz' in hint and suggest + ' MS/s' in hint and '25 kHz points' not in hint
