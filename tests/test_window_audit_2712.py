"""27.12.2026, audit of the windows, items D3, D4 and D6: a switch that an Airspy scan skips can not be moved; a mark of
a line left in the scan is a tick in a wide view, not a line over the curve; the status line of a warning keeps its
text and has the button of the whole report; the legend of the side panel stays inside the window."""
import pytest

from test_v2214_window import _child as _run
from test_window_scan_aids import _WINDOW_AIDS


def _child(code, tmpdir):
    r = _run(code, tmpdir)
    assert r.returncode == 0 and 'child ok' in r.stdout, (r.stdout + r.stderr)[-3000:]


HEAD = _WINDOW_AIDS[:_WINDOW_AIDS.index('# a scan 500-510 MHz')].replace(
    'engine = QtQml.QQmlApplicationEngine()', '''from wwb_scanner.ui.pyside import i18n
i18n.install(app, %r)
engine = QtQml.QQmlApplicationEngine()''')

SWITCHES = r'''
from wwb_scanner.ui.pyside.device_config import DeviceInfo
win.setWidth(1920); win.setHeight(1030); pump(0.5)
si = [o for o in win.findChildren(QtCore.QObject)
      if o.metaObject().indexOfMethod('measureFrequencyError()') >= 0][0]
names = ('cleanImagesSwitch', 'cleanRippleSwitch', 'bandGainSwitch')
js('scanControlsDialog.open()'); pump(0.8)
before = [items(n)[0].property('checked') for n in names]
assert all(items(n)[0].property('enabled') for n in names)
d = DeviceInfo(); d.driver = 'airspy'; si.deviceInfo = d; pump(0.6)
for n in names:
    o = items(n)[0]
    assert not o.property('enabled') and '(RTL)' in o.property('text'), n
    assert o.property('implicitWidth') <= o.property('width') + 1, (n, o.property('implicitWidth'), o.property('width'))
assert all(items(n)[0].property('enabled') for n in ('cleanSpursSwitch', 'cleanFloorSwitch', 'autoGainSwitch',
                                                     'verifyPeaksSwitch', 'markOverlapsSwitch'))
# the settings of the RTL-SDR are kept, and come back with it
assert [items(n)[0].property('checked') for n in names] == before
d = DeviceInfo(); si.deviceInfo = d; pump(0.6)
assert all(items(n)[0].property('enabled') for n in names)
print('child ok', flush=True)
'''

MARKS = r'''
import logging
win.setWidth(1920); win.setHeight(1030); pump(0.5)
with open('scan.csv', 'w') as f:
    for i in range(12001):
        f.write('%.3f,%.1f\n' % (400 + 0.025 * i, -100))
js('chartWrapper.loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('scan.csv')).toString()))
pump(1.0)
from wwb_scanner.ui.pyside.graph import SpectrumGraphData
sg = [g for g in win.findChildren(SpectrumGraphData) if g.spectrum is not None][-1]
sg.spectrum.cleanup_info = {'spurs': True, 'spurs_removed': [504.0], 'spurs_kept': [[518.4, 32.0]]}
sg._update_marks(); pump(0.4)
def lines():
    return [o for o in items('spurLine') if o.isVisible()]
(tick,) = lines()
assert tick.property('height') <= 20 and tick.property('width') == 2, tick.property('height')
view = [o for o in win.findChildren(QtCore.QObject) if o.metaObject().indexOfMethod('showRange(QVariant,QVariant)') >= 0][0]
# the two switches do not depend on each other
js('chartWrapper.showSpurs = false'); pump(0.3)
assert not lines()
js('uiSettings.showHiddenSpurMarks = true'); pump(0.3)
assert len(lines()) == 1 and lines()[0].property('height') == 10
js('themeSelect.showSpurs = true'); js('chartWrapper.showSpurs = true'); js('uiSettings.showHiddenSpurMarks = false'); pump(0.3)
QtCore.QMetaObject.invokeMethod(view, 'showRange', QtCore.Q_ARG('QVariant', 515.0), QtCore.Q_ARG('QVariant', 522.0)); pump(0.6)
(line,) = lines()
assert line.property('height') > 200, line.property('height')

# the text about intermittent signals is longer than the side panel: it wraps
sg._intermittent = [{'f': 600.0, 'db': 5.0}]; sg._n_marks.emit()
panel = items('sidePanel')[0]
js('uiSettings.showIntermittentMarks = true'); pump(0.5)
(row,) = [o for o in items('intermittentLegend') if o.isVisible()]
right = lambda o: o.mapToScene(QtCore.QPointF(0, 0)).x() + o.width()
assert right(row) <= right(panel), (right(row), right(panel))

# a warning: its beginning and the button of the whole text
logging.getLogger('wwb_scanner.status').warning('y' * 300); pump(0.4)
assert items('reportButton')[0].isVisible() and items('statusLine')[0].isVisible()
assert items('statusLine')[0].property('width') > 400
logging.getLogger('wwb_scanner.status').warning('short'); pump(0.4)
assert not items('reportButton')[0].isVisible() and items('statusLine')[0].isVisible()
print('child ok', flush=True)
'''


@pytest.mark.parametrize('code', ['eng', 'rus', 'pol', 'ukr', 'bel'])
def test_switches_the_airspy_skips_can_not_be_moved(tmpdir, code):
    _child(HEAD % code + SWITCHES, tmpdir)


def test_a_kept_line_is_a_tick_in_a_wide_view_and_a_warning_has_the_report(tmpdir):
    _child(HEAD % 'rus' + MARKS, tmpdir)
