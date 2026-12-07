"""Redesign stage 3: Receiver and Scan settings are two tabs of one window.
OK keeps and Cancel drops the changes of both tabs."""
from test_v2215_window import _child, _WINDOW

_CODE = _WINDOW + r'''
def run(code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(win), win, code)
    value = expr.evaluate()
    assert not expr.hasError(), (code, expr.error().toString())
    return qt.js_value(value[0] if isinstance(value, tuple) else value)

def state():
    return (run('device_config.sampleRate'), run('scanConfig.windowSize'))

def visible():
    return (run('device_config.visible'), run('scanControlsDialog.visible'))

start = state()
assert start[0] == 2400

def change_both(first, second):
    run(first + '.open()'); pump(0.4)
    run(first + '.toPeer()'); pump(0.4)
    assert visible() == ((True, False) if second == 'device_config' else (False, True))
    run('device_config.sampleRate = 2048')
    run('scanControlsDialog.windowSize = 128')

for first, second in (('device_config', 'scanControlsDialog'), ('scanControlsDialog', 'device_config')):
    for last in (first, second):
        # Cancel on either tab drops both
        change_both(first, second)
        if last == first:
            run(second + '.toPeer()'); pump(0.4)
        run(last + '.reject()'); pump(0.4)
        assert visible() == (False, False)
        assert state() == start, (first, last, state(), start)
        # OK on either tab keeps both
        change_both(first, second)
        if last == first:
            run(second + '.toPeer()'); pump(0.4)
        run(last + '.accept()'); pump(0.4)
        assert state() == (2048, 128), (first, last, state())
        run('device_config.sampleRate = %d; scanConfig.windowSize = %d' % start)

# both tabs are the same window: same place and size
run('device_config.open()'); pump(0.4)
a = run('[device_config.x, device_config.y, device_config.width, device_config.height]')
run('device_config.toPeer()'); pump(0.4)
b = run('[scanControlsDialog.x, scanControlsDialog.y, scanControlsDialog.width, scanControlsDialog.height]')
assert all(abs(x - y) < 2 for x, y in zip(a, b)), (a, b)
run('scanControlsDialog.reject()'); pump(0.4)

# a suggested gain is dropped by Cancel on the other tab
gain = run('device_config.gain')
run('scanControlsDialog.open()'); pump(0.4)
run('scanControlsDialog.gainAtOpen = device_config.gain; scanControlsDialog.gainSuggested(12.5)')
run('scanControlsDialog.toPeer()'); pump(0.4)
run('device_config.reject()'); pump(0.4)
assert run('device_config.gain') == gain
print('child ok', flush=True)
'''


def test_stage3_settings_tabs(tmpdir):
    _child(_CODE, tmpdir)
