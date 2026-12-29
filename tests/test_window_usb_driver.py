"""The button that installs the dongle driver, in the real window (with a pretended dongle)."""
from test_v2215_window import _child, _WINDOW

_CODE = _WINDOW + r'''
from wwb_scanner import usb_driver as ud
devices = [('USB\\VID_0BDA&PID_2838&MI_00', '')]
ud.helper_path = lambda: 'helper'
ud.present_usb_devices = lambda: devices

def q(src):
    e = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(win), win, src)
    r = e.evaluate()
    assert not e.hasError(), e.error().toString()
    pump(0.8)
    return r

def named_one(n):
    f = [i for i in below(win.contentItem()) if i.objectName() == n] or named(n)
    assert f, n
    return f[0]

q('usbDriver.check()')
assert q('usbDriver.needed')
q('chartWrapper.showStartGuide = true')
assert named_one('guideDriver').property('visible')
named_one('guideDriver').clicked.emit()
pump(0.8)
assert q('driverDialog.visible')
q('driverDialog.close()')
import logging
logging.getLogger('wwb_scanner.status').error('No RTL-SDR dongle found. Plug the dongle in (close other SDR programs) and press Start again.')
pump(1.0)
assert named_one('errorAction_driver').property('visible')
devices[:] = [('USB\\VID_0BDA&PID_2838&MI_00', 'WinUSB')]
q('usbDriver.check()')
assert not named_one('errorAction_driver').property('visible')
assert not named_one('guideDriver').property('visible')
print('child ok')
'''

def test_install_the_driver_button_in_the_window(tmpdir):
    _child(_CODE, tmpdir)
