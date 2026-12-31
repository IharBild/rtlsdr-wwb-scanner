"""29.12.2026, fixes before the release: Cancel of the Theme window takes its changes back (audit of the
windows, D13); before the first scan the window warns about DC voltage on the antenna input (second deep test);
a dongle with other gain steps does not overwrite the saved gain (audit of 22.12, B-6)."""
from test_window_audit_2712 import HEAD, _child

THEME = r'''
pump(0.3)
print('START', js('uiSettings.darkWindow'), js('themeSelect.tvPlan'), flush=True)
js('themeSelect.open()'); pump(0.5)
js('themeSelect.darkWindow = false'); js('themeSelect.tvPlan = "US"'); pump(0.3)
js('themeSelect.reject()'); pump(0.5)
assert js('uiSettings.darkWindow') is True and js('themeSelect.tvPlan') == 'EU'
js('themeSelect.open()'); pump(0.5)
js('themeSelect.darkWindow = false'); js('themeSelect.accept()'); pump(0.5)
assert js('uiSettings.darkWindow') is False
print('child ok', flush=True)
'''

DC = r'''
win.setWidth(1000); win.setHeight(700); pump(0.6)
(note,) = [o for o in items('dcWarning') if o.isVisible()]
assert 'DC' in note.property('text'), note.property('text')
right = note.mapToScene(QtCore.QPointF(note.width(), 0)).x()
assert right <= win.width() - items('sidePanel')[0].width(), (right, win.width())
print('child ok', flush=True)
'''

GAIN = r'''
from wwb_scanner.ui.pyside.device_config import DeviceInfo
pump(0.3)
popup = js('device_config')
def receiver(gains, serial):
    d = DeviceInfo()
    d.device_index, d.device_serial, d.tuner_type, d.gains = 0, serial, 'R828D', gains
    popup.setProperty('device', d); pump(0.5)
    return d
js('device_config.gain = 33.8')
keep = [receiver([0.0, 19.7, 37.2], 'a')]
assert abs(js('device_config.scanGain') - 37.2) < 0.01, js('device_config.scanGain')
assert abs(js('device_config.gain') - 33.8) < 0.01, js('device_config.gain')
keep.append(receiver([0.0, 19.7, 33.8, 37.2], 'b'))
assert abs(js('device_config.scanGain') - 33.8) < 0.01, js('device_config.scanGain')
print('child ok', flush=True)
'''


def test_cancel_of_the_theme_window(tmpdir):
    _child(HEAD % 'en' + THEME, tmpdir)


def test_before_the_first_scan_the_window_warns_about_dc(tmpdir):
    _child(HEAD % 'en' + DC, tmpdir)


def test_the_saved_gain_stays_when_another_dongle_has_other_steps(tmpdir):
    _child(HEAD % 'en' + GAIN, tmpdir)
