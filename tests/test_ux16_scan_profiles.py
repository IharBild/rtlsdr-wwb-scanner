"""V23.6 (expert review UX-16): three scan profiles (Fast, Standard, Precise) in Scan settings. A profile changes only
the number of sweeps per tile (the time and the noise of a tile); the window (25 kHz resolution) and the
other values stay. Standard is the tested default."""
import re
from pathlib import Path

from wwb_scanner.scanner import config

QML = Path(__file__).resolve().parents[1] / 'wwb_scanner' / 'ui' / 'pyside' / 'qml' / 'ScanControlsDialog.qml'


def test_profiles_are_ordered_and_standard_is_the_tested_value():
    p = config.PROFILES
    assert list(p) == ['fast', 'standard', 'precise']
    assert p['standard'] == config.TESTED['sweeps_per_scan']
    assert 1 <= p['fast'] < p['standard'] < p['precise'] <= 100000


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
assert js('scanControlsDialog.sweepsPerScan') == 20
for name, want in (('profilePrecise', 40), ('profileFast', 10), ('profileStandard', 20)):
    b = items(name)[0]
    b.click() if hasattr(b, 'click') else QtCore.QMetaObject.invokeMethod(b, 'clicked')
    pump(0.4)
    assert js('scanControlsDialog.sweepsPerScan') == want, (name, js('scanControlsDialog.sweepsPerScan'))
print('profiles ok', flush=True)
'''


def test_profile_buttons_set_the_sweeps(tmpdir):
    r = _child(_HEAD + _BODY, tmpdir)
    assert r.returncode == 0 and 'profiles ok' in r.stdout, (r.returncode, r.stdout[-2000:], r.stderr[-3000:])
