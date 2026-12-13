"""Max hold (several passes), own frequencies and the free ranges in the window."""

from test_v208 import _isolated, WINDOW

AIR = """
    sdrwrapper.RtlSdr = lambda serial_number=None, device_index=None: sim.FakeRtlSdr(
        serial_number=serial_number, air=sim.Air(noise=0.02))
"""


def test_three_passes_in_the_window_give_one_max_hold_scan():
    _isolated(WINDOW + AIR + """
    si = make()
    si.passes = 3
    seen, progress = [], []
    si._n_passNow.connect(lambda: seen.append(si.passNow))
    si._n_progress.connect(lambda: progress.append(si.progress))
    si.start()
    wait_done(si)
    sp = si.spectrum
    assert len(sp.passes) == 3 and sp.pass_view == 'max_hold' and sp.sample_data.size == 161
    assert seen == [1, 2, 3, 0], seen
    assert progress == sorted(progress) and progress[-1] > 0.9, progress
    assert si.last_result.passes == 3 and si.last_result.ok
    index = dbstore.db_store.get_all_scans()
    assert list(index) == [sp.eid] and index[sp.eid]['passes'] == 3, index
    print('ALL_OK')
    """)


def test_stop_ends_all_passes_and_keeps_what_was_measured():
    _isolated(WINDOW + AIR + """
    si = make()
    si.passes = 10
    def stop_in_pass_two():
        if si.passNow == 2:
            si.stop()
    si._n_passNow.connect(stop_in_pass_two)
    si.start()
    wait_done(si)
    assert 1 <= len(si.spectrum.passes if si.spectrum.passes is not None else [0]) <= 2
    assert si.spectrum.sample_data.size == 161 and si.passNow == 0
    assert list(dbstore.db_store.get_all_scans()) == [si.spectrum.eid]
    print('ALL_OK')
    """)


def test_one_pass_and_calibrations_do_not_use_passes():
    _isolated(WINDOW + AIR + """
    si = make()
    assert si.passes == 1
    si.start()
    wait_done(si)
    assert si.spectrum.passes is None
    si.passes = 3
    si.calibrating = True
    assert si.passes_of_next_scan() == 1
    si.calibrating = False
    assert si.passes_of_next_scan() == 3
    print('ALL_OK')
    """)


def test_marks_of_every_pass_are_kept():
    from wwb_scanner import service

    class SP(object):
        pass
    a, b = SP(), SP()
    a.loss_bands = [{'lo': 1., 'hi': 2., 'db': 6.}]
    b.loss_bands = [{'lo': 1., 'hi': 2., 'db': 6.}, {'lo': 5., 'hi': 6., 'db': 3.}]
    b.unmeasurable_bands = [{'lo': 8., 'hi': 9., 'clip': .5}]
    sp = SP()
    service.merge_marks(sp, [a, b])
    assert [(m['lo'], m['hi']) for m in sp.loss_bands] == [(1., 2.), (5., 6.)]
    assert sp.unmeasurable_bands == b.unmeasurable_bands
    assert not hasattr(sp, 'image_marks')


_WINDOW_AIDS = r'''
import json, os, time
from wwb_scanner.ui.pyside import qt, main as ui_main
from wwb_scanner.ui.pyside.qt import QtCore, QtQml, QApplication

app = QApplication(['ui'])
ui_main.apply_style()
app.setOrganizationName('wwb-test-aids')
app.setApplicationName('wwb_scanner')
ui_main.setup_settings('wwb-test-aids', 'wwb_scanner')
engine = QtQml.QQmlApplicationEngine()
engine.addImportPath(str(ui_main.QML_PATH))
engine.addImportPath(qt.compat_qml_dir(ui_main.QML_PATH))
ui_main.register_qml_types()
engine.load(str(ui_main.QML_PATH / 'main.qml'))
win = engine.rootObjects()[0]
win.show()

def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents(QtCore.QEventLoop.AllEvents, 50)
        time.sleep(0.005)

pump(1.0)
qt.load_charts()

def js(code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(win), win, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value

def items(name):
    out, todo = [], [win.contentItem()]
    while todo:
        it = todo.pop()
        if it.objectName() == name:
            out.append(it)
        todo.extend(it.childItems())
    return out

# a scan 500-510 MHz: a carrier at 505, nothing measured at 507-508
with open('scan.csv', 'w') as f:
    for i in range(401):
        mhz = 500 + 0.025 * i
        if 507 < mhz < 508:
            continue
        f.write('%.3f,%.1f\n' % (mhz, -50 if abs(mhz - 505) < 0.01 else -100))
js('chartWrapper.loadFromFile(%s)' % json.dumps(
    QtCore.QUrl.fromLocalFile(os.path.abspath('scan.csv')).toString()))
pump(1.0)

assert not items('thresholdLine')[0].isVisible()
js('bandSettings.own = "505.000 Vocal\\n502.5 IEM\\nrubbish"')
pump(0.3)
assert js('chartWrapper.ownFrequencies.length') == 2
assert len(items('ownMark')) == 2

js('freeDialog.open()')
pump(0.8)
assert js('freeDialog.threshold') == -90
assert items('thresholdLine')[0].isVisible()
text = js('freeDialog.reportText')
assert '505.000 Vocal: 40.0 dB above the threshold' in text, text
assert '502.500 IEM: below the threshold' in text, text
assert 'Not measured: 507.0' in text, text
y_low = items('thresholdLine')[0].y()
js('freeDialog.setThreshold(-40)')
pump(0.3)
assert '505.000 Vocal: below the threshold' in js('freeDialog.reportText')
assert items('thresholdLine')[0].y() < y_low
js('language.select("rus")')
pump(0.5)
assert 'ниже порога' in js('freeDialog.reportText'), js('freeDialog.reportText')
js('language.select("eng")')
js('freeDialog.setThreshold(-60)')     # -40 is above the top of the plot: its line is out of view
js('freeDialog.close()')
pump(0.5)
# Stitch mockups, stage 5: the threshold stays on the graph after the window is closed, the cross of
# its row takes it off
assert items('thresholdLine')[0].isVisible()
js('freeDialog.hideThreshold()')
pump(0.5)
assert not items('thresholdLine')[0].isVisible()

# the TV grid follows the country, "off" stays off
assert js('themeSelect.tvPlan') == 'EU'
js('bandSettings.country = "US"'); pump(0.3)
assert js('themeSelect.tvPlan') == 'US'
js('bandSettings.country = "PL"'); pump(0.3)
assert js('themeSelect.tvPlan') == 'EU'
js('themeSelect.tvPlan = "off"')
js('bandSettings.country = "US"'); pump(0.3)
assert js('themeSelect.tvPlan') == 'off'
js('bandSettings.country = "PL"')

# max hold: the button of the header sets the scanner
assert js('scanner.passes') == 1
js('scanControls.passesChosen(3)'); pump(0.2)
assert js('scanner.passes') == 3 and js('uiSettings.passes') == 3
js('scanControls.passesChosen(1)')
print('aids ok', flush=True)
'''


def test_threshold_own_frequencies_and_passes_in_the_window(tmpdir):
    from test_v2214_window import _child
    r = _child(_WINDOW_AIDS, tmpdir)
    assert r.returncode == 0 and 'aids ok' in r.stdout, (r.returncode, r.stdout[-2000:], r.stderr[-3000:])
