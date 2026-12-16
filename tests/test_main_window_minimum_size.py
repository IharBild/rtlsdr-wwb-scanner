"""The window can not be made smaller than the layout needs (owner, 16.12.2026, video).

Dragged to a small size the window overlapped its texts and hid parts of the
toolbar and the graph wrongly. It has a minimum size now."""
from tests.test_v2215_window import _WINDOW, _child

_MIN = _WINDOW + r'''
assert win.minimumWidth() >= 960 and win.minimumHeight() >= 600, (win.minimumWidth(), win.minimumHeight())
# (the offscreen platform has no window manager that would stop a resize; Windows does, from these two values)
# a small window stored by an earlier version comes back at the minimum
expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(win), win,
    'JSON.stringify(fitPlacement({x: 0, y: 0, width: 300, height: 200}, {x: 0, y: 0, width: 1920, height: 1080}))')
got = json.loads(qt.js_value(expr.evaluate()))
assert got['width'] >= 960 and got['height'] >= 600, got
print('child ok', flush=True)
'''


def test_the_window_has_a_minimum_size(tmpdir):
    _child(_MIN, tmpdir)
