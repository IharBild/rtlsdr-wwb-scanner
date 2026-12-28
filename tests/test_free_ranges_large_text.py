"""Audit W-12: with "Larger" text the Free ranges window is as wide as its rows, not wider than the screen."""
from test_v2215_window import _child, _WINDOW

_LARGE = _WINDOW.replace("engine = QtQml.QQmlApplicationEngine()", """from wwb_scanner.ui.pyside import textsize
QtCore.QSettings().setValue('ui/text_size', 'larger')
textsize.install_saved(app)
engine = QtQml.QQmlApplicationEngine()""") + r'''
def ev(obj, code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(obj), obj, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value[0] if isinstance(value, tuple) else value

sp_size = app.font().pointSizeF()
ev(win, "language.select('rus')")
dialog = [o for o in win.findChildren(QtCore.QObject)
          if o.metaObject().indexOfMethod('setThreshold(QVariant)') >= 0][0]
for width in (960, 1280):
    win.resize(width, 700); pump(0.4)
    ev(dialog, 'open()'); pump(0.8)
    out = []
    for i in below(dialog.property('contentItem')):
        if i.metaObject().indexOfSignal('clicked()') >= 0 and i.property('text'):
            r = i.mapRectToScene(QtCore.QRectF(0, 0, i.width(), i.height()))
            if r.right() > win.width() + 1 or r.left() < 0:
                out.append((i.property('text'), r.left(), r.right()))
    assert not out, (width, dialog.property('width'), out)
    ev(dialog, 'close()'); pump(0.3)
print('child ok', flush=True)
'''


def test_the_buttons_stay_on_the_screen_with_larger_text(tmpdir):
    _child(_LARGE, tmpdir)
