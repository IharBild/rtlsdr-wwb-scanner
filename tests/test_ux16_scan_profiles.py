"""V23.6 (expert review UX-16): three scan profiles (Fast, Standard, Precise) in Scan settings. A profile sets samples
per sweep, sweeps per scan, overlap ratio and window size (decision of the owner, 22.12.2026: Precise looks at 12.5 kHz
points and reads twice as long, so its noise stays that of Standard). The window type and the other settings stay.
Standard is the tested default."""
import re
from pathlib import Path

from wwb_scanner.scanner import config

QML = Path(__file__).resolve().parents[1] / 'wwb_scanner' / 'ui' / 'pyside' / 'qml' / 'ScanControlsDialog.qml'


KEYS = ('samples_per_sweep', 'sweeps_per_scan', 'sweep_overlap_ratio', 'window_size')


def test_standard_is_the_tested_configuration():
    p = config.PROFILES
    assert list(p) == ['fast', 'standard', 'precise']
    assert p['standard'] == {k: config.TESTED[k] for k in KEYS}


def test_the_values_of_the_profiles():
    got = {name: tuple(v[k] for k in KEYS) for name, v in config.PROFILES.items()}
    assert got == {'fast': (2048, 10, 0.65, 96), 'standard': (2048, 20, 0.65, 96), 'precise': (2048, 40, 0.65, 192)}


def test_no_profile_changes_the_step_of_the_tiles():
    # the file of a floor calibration is named by gain, sample rate and window only: a profile with another step
    # would break the levelling, and its new calibration would overwrite the one of the same window
    assert len({v['sweep_overlap_ratio'] for v in config.PROFILES.values()}) == 1


def test_precise_averages_as_many_segments_as_standard():
    def segments(v):
        return config.welch_segments(v['samples_per_sweep'] * v['sweeps_per_scan'], v['window_size'])
    p = config.PROFILES
    assert abs(segments(p['precise']) - segments(p['standard'])) <= 1


def test_profile_buttons_are_in_scan_settings_and_text_is_not_below_9_pt():
    src = QML.read_text(encoding='utf-8')
    assert "objectName: 'profile' + modelData.key" in src         # profileFast, profileStandard, profilePrecise
    assert all(k in src for k in ("key: 'fast'", "key: 'standard'", "key: 'precise'"))
    assert not re.search(r'labelFontSize:\s*8\b', src)


from test_window_scan_aids import _WINDOW_AIDS
from test_v2214_window import _child

_HEAD = _WINDOW_AIDS[:_WINDOW_AIDS.index('# a scan 500-510 MHz')]
_BODY = r'''
js('scanControlsDialog.open()'); pump(0.8)
FIELDS = ('samplesPerSweep', 'sweepsPerScan', 'sweepOverlapRatio', 'windowSize')
NAMES = ('profileFast', 'profileStandard', 'profilePrecise')


def values():
    return tuple(round(float(js('scanControlsDialog.' + f)), 3) for f in FIELDS)


def active():
    return [n for n in NAMES if items(n)[0].property('checked')]


def press(name):
    QtCore.QMetaObject.invokeMethod(items(name)[0], 'click')
    pump(0.4)


assert values() == (2048, 20, 0.65, 96), values()
assert active() == ['profileStandard'], active()
for name, want in (('profilePrecise', (2048, 40, 0.65, 192)), ('profileFast', (2048, 10, 0.65, 96)),
                   ('profileStandard', (2048, 20, 0.65, 96))):
    press(name)
    assert values() == want, (name, values())
    assert active() == [name], (name, active())
# the button of the profile in use pressed again: it stays marked
press('profileStandard')
assert active() == ['profileStandard'], active()
# another profile after changes by hand: all four values are set, the window type is left alone
js("scanControlsDialog.samplesPerSweep = 4096; scanControlsDialog.sweepOverlapRatio = 0.5")
js("scanControlsDialog.windowType = 'blackmanharris'")
pump(0.4)
assert active() == [], active()
press('profilePrecise')
assert values() == (2048, 40, 0.65, 192), values()
assert js('scanControlsDialog.windowType') == 'blackmanharris'
# one value changed by hand: it is no profile any more
js('scanControlsDialog.windowSize = 96'); pump(0.4)
assert active() == [], active()
# Precise applied: the settings of the program get all four values
press('profilePrecise')
js('scanControlsDialog.accept()'); pump(0.8)
assert [round(float(js('scanControlsDialog.config.' + f)), 3) for f in FIELDS] == [2048, 40, 0.65, 192]
print('profiles ok', flush=True)
'''


def test_profile_buttons_set_all_four_values(tmpdir):
    r = _child(_HEAD + _BODY, tmpdir)
    assert r.returncode == 0 and 'profiles ok' in r.stdout, (r.returncode, r.stdout[-2000:], r.stderr[-3000:])
