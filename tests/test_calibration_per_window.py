"""V23.2: a floor calibration belongs to one Window Size (one point width and tile step).

The file of the standard window (96 at 2.4 MS/s) keeps its old name, so calibrations made
before stay valid; any other window gets its own file ``..._w<window>.npz``. A calibration
of one window is never applied at another one.
"""
import os

import numpy as np
import pytest

from profile_scan import home_fixture
from wwb_scanner import dongles
from wwb_scanner.scanner import cleanup

__all__ = ['home_fixture']
pytestmark = pytest.mark.usefixtures('home')

FS = 2.4e6
STEP = 0.775


def _scan(window, f0=0.5, f1=700.):
    """A scan without antenna: flat floor, the points and tile step of ``window``."""
    bin_mhz = FS / window / 1e6
    period = int(round(STEP / bin_mhz))
    f = np.arange(f0, f1, bin_mhz)
    y = -100. + 0.2 * np.random.RandomState(window).randn(f.size)
    return f, y, period * bin_mhz


def _calibrate(window, gain=33.8):
    f, y, step = _scan(window)
    meta = dict(gain=gain, sample_rate=FS, window_size=window, step_mhz=step,
                created='2026-12-06 20:00:00')
    return cleanup.calibrate(f, y, 0.5, step, meta)


def test_default_window_keeps_the_old_file_name():
    old = cleanup.profile_path(33.8, FS)
    assert os.path.basename(old) == 'dongle_gain33.8_fs2400k.npz'
    assert cleanup.profile_path(33.8, FS, 96) == old
    assert cleanup.profile_path(33.8, FS, None) == old


def test_other_windows_get_their_own_file():
    p128 = cleanup.profile_path(33.8, FS, 128)
    assert os.path.basename(p128) == 'dongle_gain33.8_fs2400k_w128.npz'
    assert p128 != cleanup.profile_path(33.8, FS, 960)


def test_default_window_follows_the_sample_rate():
    # 2.56 MS/s: the standard window is 102 (25.098 kHz points), as scan.window_size_for
    assert cleanup.default_window(2.56e6) == 102
    assert cleanup.profile_path(33.8, 2.56e6, 102) == cleanup.profile_path(33.8, 2.56e6)
    assert cleanup.profile_path(33.8, 2.56e6, 96).endswith('_w96.npz')


def test_calibration_of_one_window_is_not_used_at_another():
    ok, text = _calibrate(128)
    assert ok, text
    prof, why = cleanup.find_profile(33.8, FS, window=128)
    assert prof is not None and not why
    assert prof['meta']['window_size'] == 128
    for w in (96, 192, None):
        prof, why = cleanup.find_profile(33.8, FS, window=w)
        assert prof is None and 'no calibration for gain 33.8 dB' in why


def test_missing_message_names_the_window_only_when_not_standard():
    why = cleanup.find_profile(33.8, FS, window=96)[1]
    assert why == 'no calibration for gain 33.8 dB (Scan settings > Calibrate dongle)'
    why = cleanup.find_profile(33.8, FS, window=480)[1]
    assert why == ('no calibration for gain 33.8 dB at Window Size 480 '
                   '(Scan settings > Calibrate dongle)')


def test_missing_message_says_which_windows_are_calibrated():
    assert _calibrate(96)[0] and _calibrate(960)[0]
    why = cleanup.find_profile(33.8, FS, window=480)[1]
    assert 'calibrated at Window Size 96, 960' in why, why
    # nothing for another gain: no list
    why = cleanup.find_profile(49.6, FS, window=480)[1]
    assert 'calibrated at' not in why


def test_each_window_keeps_its_own_profile_and_backup():
    assert _calibrate(96)[0] and _calibrate(240)[0]
    assert os.path.exists(cleanup.profile_path(33.8, FS, 240))
    assert _calibrate(240)[0]
    assert os.path.exists(cleanup.profile_path(33.8, FS, 240)[:-4] + '.prev.npz')
    # the standard window's file is untouched by the other windows
    assert not os.path.exists(cleanup.profile_path(33.8, FS)[:-4] + '.prev.npz')


def test_calibrate_without_window_in_meta_is_the_standard_window():
    f, y, step = _scan(96)
    meta = dict(gain=33.8, sample_rate=FS, created='2026-12-06 20:00:00')
    assert cleanup.calibrate(f, y, 0.5, step, meta)[0]
    assert cleanup.find_profile(33.8, FS)[0] is not None


def test_old_file_of_another_window_is_not_taken_for_the_standard_one():
    """Before V23.2 a calibration at Window Size 128 was written under the standard name."""
    f, y, step = _scan(128)
    meta = dict(gain=33.8, sample_rate=FS, created='2026-12-01 20:00:00')
    prof = cleanup.build_profile(f, y, 0.5, int(round(step / (FS / 128 / 1e6))), meta=dict(meta, window_size=128))
    cleanup.save_profile(prof, cleanup.profile_path(33.8, FS))
    prof, why = cleanup.find_profile(33.8, FS, window=96)
    assert prof is None and 'Window Size 128' in why, why
    # 28.12.2026 (owner): at 128 it is used (F-5)
    assert cleanup.find_profile(33.8, FS, window=128)[0] is not None


def test_status_text_tells_the_window():
    assert cleanup.status_text(33.8, FS, 480).startswith('Not calibrated for gain 33.8 dB at Window Size 480:')
    assert _calibrate(480)[0]
    text = cleanup.status_text(33.8, FS, 480)
    assert text.startswith('Calibrated 2026-12-06 20:00:00 at gain 33.8 dB') and 'Window Size 480' in text, text
    assert cleanup.status_text(33.8, FS, 96).startswith('Not calibrated for gain 33.8 dB:')


def test_calibration_files_belong_to_the_dongle_folder():
    assert dongles.CAL_FILE_RE.match('dongle_gain33.8_fs2400k_w480.npz')
    assert dongles.CAL_FILE_RE.match('dongle_gain33.8_fs2400k_w480.prev.npz')


def test_clean_uses_the_calibration_of_its_window():
    """The floor is levelled with the window's own calibration: no 'another tile step'."""
    f, y, step = _scan(480)
    assert _calibrate(480)[0]
    period = int(round(step / (FS / 480 / 1e6)))
    prof, why = cleanup.find_profile(33.8, FS, period, window=480)
    assert prof is not None, why
    yc, info = cleanup.clean(f, y + 3.0, 0.5, period, profile=prof, flatten=True)
    assert info.get('flatten') is not False


@pytest.mark.parametrize('code', ['rus', 'pol', 'ukr', 'bel'])
def test_the_window_messages_are_translated(code):
    from wwb_scanner.ui.pyside import i18n
    for text in ('no calibration for gain 33.8 dB at Window Size 480 (Scan settings > Calibrate dongle)',
                 'no calibration for gain 33.8 dB (Scan settings > Calibrate dongle); calibrated at Window Size 480, 960',
                 'Not calibrated for gain 33.8 dB at Window Size 480: the floor is not levelled. '
                 'Spurs and ripple are removed without calibration.',
                 ' Made at Window Size 480.',
                 'calibration was made at Window Size 128, the scan uses 96'):
        got = i18n.translate_message(text, code)
        assert got != text and 'Window Size' in got and '%' not in got, (code, got)
        assert 'calibrat' not in got.lower().replace('window size', ''), (code, got)


@pytest.mark.parametrize('window', [96, 480])
def test_the_scanner_asks_for_the_calibration_of_its_window(monkeypatch, window):
    import sim
    from profile_scan import make, scan
    asked = []
    real = cleanup.find_profile

    def spy(gain, sample_rate, period_bins=None, window=None):
        asked.append(window)
        return real(gain, sample_rate, period_bins, window)
    monkeypatch.setattr(cleanup, 'find_profile', spy)
    conf = make('rtlsdr', processing={'clean_floor': True, 'clean_ripple': True, 'clean_spurs': True},
                sampling={'window_size': window})
    sc, _ = scan(monkeypatch, conf, sim.Air(noise=0.002))
    assert asked and set(asked) == {window}, asked
    info = getattr(sc.spectrum, 'cleanup_info', None) or {}
    assert 'no calibration' in str(info.get('floor_skipped', '')), info


def test_a_calibration_of_the_window_under_the_standard_name_is_used():
    """F-5: made before V23.2 at Window Size 128, it is under the standard name and still belongs to 128."""
    f, y, step = _scan(128)
    period = int(round(step / (FS / 128 / 1e6)))
    meta = dict(gain=33.8, sample_rate=FS, window_size=128, created='2026-12-01 20:00:00')
    prof = cleanup.build_profile(f, y, 0.5, period, meta=meta)
    cleanup.save_profile(prof, cleanup.profile_path(33.8, FS))
    got, why = cleanup.find_profile(33.8, FS, period, window=128)
    assert why == '' and got['meta']['window_size'] == 128
    assert cleanup.find_profile(33.8, FS, window=192)[0] is None
