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
