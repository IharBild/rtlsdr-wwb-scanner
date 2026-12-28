"""16.12.2026: the two tabs of the settings window after the Stitch mockups: 920 x 650, Scan settings in two
columns without scrolling, "Reset to tested values" in the footer, Receiver with the rate and the gain in one row."""
from test_v2215_window import _child, _WINDOW

_CODE = _WINDOW + r'''
win.setWidth(1920); win.setHeight(1080); pump(0.8)
def box(o):
    p = o.mapToScene(QtCore.QPointF(0, 0)); return round(p.x()), round(p.y()), round(o.property('width')), round(o.property('height'))
def one(name):
    found = named(name)
    assert found, name
    return found[0]

js('scanControlsDialog.open()'); pump(1.2)
assert js('scanControlsDialog.width') == 920 and js('scanControlsDialog.height') == 650
# 27.12.2026: the window parameters are in the first card, the calibrations have the room
sweep, cal, clean = [box(one(n)) for n in ('sweepCard', 'calibrationCard', 'cleanScanBox')]
assert sweep[0] == cal[0] and clean[0] >= sweep[0] + sweep[2] + 8, (sweep, clean)
assert abs(clean[1] - sweep[1]) <= 2 and sweep[1] + sweep[3] <= cal[1]
s = one('scanSettingsScroller')
assert s.property('contentHeight') <= s.property('height') + 1, (s.property('contentHeight'), s.property('height'))
top, h = js('scanControlsDialog.y'), 650
r = box(one('resetButton'))
assert r[1] > top + h - 64, (r, top)
assert js('scanControlsDialog.standardButton(Dialog.Ok).text').endswith('Apply settings')
assert js('scanControlsDialog.standardButton(Dialog.Cancel).text') == 'Cancel'
assert r[0] + r[2] < js('scanControlsDialog.standardButton(Dialog.Cancel).mapToItem(null, 0, 0).x')
# the cross is Cancel
js('scanControlsDialog.windowSize = 128')
close = [i for i in below(js('scanControlsDialog.header')) if i.objectName() == 'settingsClose'][0]
QtCore.QMetaObject.invokeMethod(close, 'clicked'); pump(0.6)
assert not js('scanControlsDialog.visible') and js('scanConfig.windowSize') != 128

js('device_config.open()'); pump(1.2)
assert js('device_config.width') == 920 and js('device_config.height') == 650
rate, gain, dev = box(one('sampleRateField')), box(one('gainSelect')), box(one('deviceSelect'))
assert abs(rate[1] - gain[1]) <= 2 and gain[0] >= rate[0] + rate[2], (rate, gain)
assert rate[3] == 36 and gain[3] == 36 and dev[3] == 36 and dev[2] >= 870, (rate, gain, dev)
assert one('gainAdvice').isVisible()
assert js('device_config.standardButton(Dialog.Cancel).text') == 'Cancel'
js('device_config.reject()'); pump(0.5)

# a small window: the dialog fits into it
win.setWidth(1000); win.setHeight(620); pump(0.8)
js('scanControlsDialog.open()'); pump(1.2)
assert js('scanControlsDialog.width') <= 984 and js('scanControlsDialog.height') <= 604
js('scanControlsDialog.reject()'); pump(0.5)
print('child ok', flush=True)
'''


def test_the_settings_window_of_the_mockups(tmpdir):
    _child(_CODE, tmpdir)
