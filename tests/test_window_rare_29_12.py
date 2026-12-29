"""29.12.2026, rare cases in the window: the frequency of the cursor follows a zoom made without the mouse
(audit of 22.12.2026, B-7); the zoom has a narrowest view; a text that is not a number changes no frequency."""
from test_window_audit_2712 import HEAD, _child

CODE = r'''
from PySide6.QtTest import QTest
with open('scan.csv', 'w') as f:
    for i in range(4001):
        f.write('%.3f,%.1f\n' % (500 + 0.025 * i, -100 + (i % 50)))
win.setWidth(1400); win.setHeight(900); pump(0.5)
js('chartWrapper.loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('scan.csv')).toString()))
pump(1.0)
(plot,) = [o for o in items('crosshairArea') if o.isVisible()]
(view,) = [o for o in win.findChildren(QtCore.QObject) if o.objectName() == 'graphViewController']
pos = plot.mapToScene(QtCore.QPointF(plot.width() * 0.8, plot.height() * 0.5)).toPoint()
QTest.mouseMove(win, pos + QtCore.QPoint(-3, 0)); pump(0.2)
QTest.mouseMove(win, pos); pump(0.6)
before = js('chartWrapper.mouseDataPoint.x')
assert before > 560, before

def zoom(factor):
    QtCore.QMetaObject.invokeMethod(view, 'zoomXBy', QtCore.Q_ARG('QVariant', factor)); pump(0.8)

zoom(0.2)       # the keys and the buttons: the view shrinks around its middle, the mouse does not move
after = js('chartWrapper.mouseDataPoint.x')
# 80 % of the width of a view of 20 MHz around 550: 556 MHz
assert abs(after - 556.0) < 1.0, (before, after)

for _ in range(30):
    QtCore.QMetaObject.invokeMethod(view, 'zoomXBy', QtCore.Q_ARG('QVariant', 0.5))
pump(1.0)
expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(view), view, 'viewScale.valueSize.x')
span = qt.js_value(expr.evaluate())
assert 0.049 <= span < 0.2, span

start = js('scanConfig.startFreq')
(field,) = [o for o in items('startFreqField') if o.isVisible()]
text = [o for o in field.findChildren(QtCore.QObject) if o.metaObject().indexOfSignal('editingFinished()') >= 0][0]
text.setProperty('text', 'abc')
QtCore.QMetaObject.invokeMethod(field, 'commit'); pump(0.4)
assert js('scanConfig.startFreq') == start, (start, js('scanConfig.startFreq'))
print('child ok', flush=True)
'''


def test_cursor_after_a_zoom_the_narrowest_view_and_a_bad_number(tmpdir):
    _child(HEAD % 'en' + CODE, tmpdir)
