"""V23.1 (owner, 03.12.2026): "Scan these 3 ranges" scanned the whole span 518-865 MHz.
Start / End send a value when they lose the focus, also when nothing was typed;
that cleared the chosen Bands ranges, and the scan went from the start to the end."""
from tests.test_v2215_window import _START_END, _child

_PREFIX = _START_END.split("for name, prop, typed, value in")[0]

_CODE = _PREFIX + r'''
RANGES = '[[518, 542], [596, 670], [823, 865]]'
for name in ('Start Freq', 'End Freq'):
    # as BandsDialog.onAccepted does
    cfg("config.scanRanges = '%s'; config.startFreq = 518; config.endFreq = 865" % RANGES)
    pump(0.3)
    assert controls.property('rangeCount') == 3
    text, item = field(name)
    text.editingFinished.emit()               # the field lost the focus, nothing typed
    pump(0.3)
    assert controls.property('rangeCount') == 3, name
    assert cfg('config.startFreq') == 518 and cfg('config.endFreq') == 865
    # the same number typed again (a decimal comma too) is no change either
    text.setProperty('text', '518,0' if name == 'Start Freq' else '865.0')
    text.editingFinished.emit()
    pump(0.3)
    assert controls.property('rangeCount') == 3, name
# a different value still gives the ranges up (V22.15)
text, item = field('Start Freq')
text.setProperty('text', '520')
text.editingFinished.emit()
pump(0.3)
assert controls.property('rangeCount') == 0 and cfg('config.startFreq') == 520
print('child ok', flush=True)
'''


def test_bands_ranges_stay_when_a_field_only_loses_the_focus(tmpdir):
    _child(_CODE, tmpdir)
