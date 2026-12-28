"""Audit W-10: own frequencies that stand close together (an imported show) are short ticks at the top and do not
cover the curve; one that stands alone keeps its line and its name."""
from test_v2215_window import _child, _WINDOW

_DENSE = _WINDOW + r'''
with open('scan.csv', 'w') as f:
    f.write(''.join('%.3f,-100\n' % (500 + 0.025 * i) for i in range(1601)))        # 500-540 MHz
js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('scan.csv')).toString()))
pump(1.0)
own = ['%.3f Mic %d' % (501 + 0.1 * i, i) for i in range(20)] + ['530.000 Alone']
ev = lambda code: js(code)
QtQml.QQmlExpression(engine.rootContext(), win, 'bandSettings.own = %s' % json.dumps('\n'.join(own))).evaluate()
expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(graph), graph,
                            'ownFrequencies = %s' % json.dumps([dict(mhz=float(l.split()[0]), name=l.split(' ', 1)[1]) for l in own]))
expr.evaluate()
pump(0.5)
marks = [i for i in below(win.contentItem()) if i.objectName() == 'ownMark']
assert len(marks) == 21, len(marks)
plot = marks[0].height()
seen = {}
for m in marks:
    line = [c for c in m.childItems() if c.objectName() == 'ownLine'][0]
    name = [c for c in m.childItems() if c.objectName() == 'ownName'][0]
    seen[name.property('text')] = (line.height(), name.isVisible())
assert seen['Alone'] == (plot, True), (plot, seen['Alone'])
assert all(seen['Mic %d' % i] == (12, False) for i in range(20)), seen
print('child ok', flush=True)
'''


def test_close_own_frequencies_are_ticks(tmpdir):
    _child(_DENSE, tmpdir)
