"""V22.15: the window.

Start / End   the first value typed while several Bands ranges are chosen was
              lost (also in V22.13).
WSM warning   "written as OCCUPIED" was replaced at once by "Exported ..." in
              the status line.
Large files   are read in a thread of their own.
"""
import os
import subprocess
import sys

import pytest

import wwb_scanner

PKG = os.path.dirname(os.path.abspath(wwb_scanner.__file__))


def _child(code, tmpdir, timeout=240):
    pytest.importorskip('wwb_scanner.ui.pyside.qt')
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software',
               WWB_SCANNER_DATA=str(tmpdir.join('data')),
               PYTHONPATH=os.pathsep.join([os.path.dirname(PKG), os.environ.get('PYTHONPATH', '')]))
    r = subprocess.run([sys.executable, '-c', code], cwd=str(tmpdir), env=env,
                       capture_output=True, text=True, timeout=timeout)
    assert r.returncode == 0 and 'child ok' in r.stdout, (r.returncode, r.stdout[-2000:], r.stderr[-3000:])


_WINDOW = r'''
import json, os, sys, time
from wwb_scanner.ui.pyside import qt, main as ui_main
from wwb_scanner.ui.pyside.qt import QtCore, QtQml, QApplication

app = QApplication(['ui'])
ui_main.apply_style()
app.setOrganizationName('wwb-test-v2215')
app.setApplicationName('wwb_scanner')
ui_main.setup_settings('wwb-test-v2215', 'wwb_scanner')
engine = QtQml.QQmlApplicationEngine()
engine.addImportPath(str(ui_main.QML_PATH))
engine.addImportPath(qt.compat_qml_dir(ui_main.QML_PATH))
ui_main.register_qml_types()
# 16.12.2026: a real Airspy on the PC running the tests became the chosen receiver (its gain is not in dB, so the
# "Receiver" button had no "dB"): the window of these tests is the one with RTL-SDR only
from wwb_scanner.ui.pyside import device_config as _dc
_dc.airspy_serials = lambda: []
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
graph = [o for o in win.findChildren(QtCore.QObject)
         if o.metaObject().indexOfMethod('removeSpectrum(QVariant)') >= 0][0]

def js(code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(graph), graph, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value

def named(name):
    return win.findChildren(QtCore.QObject, name)

def below(item):
    for child in item.childItems():
        yield child
        yield from below(child)

def active_series_points():
    return js('activeSpectrum ? activeSpectrum.series.count : -1')
'''


_START_END = _WINDOW + r'''
controls = [o for o in win.findChildren(QtCore.QObject)
            if o.metaObject().indexOfProperty('rangeCount') >= 0
            and o.metaObject().indexOfSignal('openBands()') >= 0][0]
def cfg(code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(controls), controls, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value

def field(name):
    item = [i for i in below(controls) if i.property('name') == name
            and i.metaObject().indexOfProperty('textValue') >= 0][0]
    return [i for i in below(item) if i.metaObject().indexOfSignal('editingFinished()') >= 0][0], item

for name, prop, typed, value in (('Start Freq', 'startFreq', '520', 520.), ('End Freq', 'endFreq', '812,5', 812.5)):
    cfg("config.scanRanges = '[[470, 534], [823, 832]]'")
    pump(0.3)
    assert controls.property('rangeCount') == 2
    text, item = field(name)
    text.setProperty('text', typed)
    text.editingFinished.emit()
    pump(0.3)
    assert cfg('config.scanRanges') == ''
    assert cfg('config.' + prop) == value, (name, cfg('config.' + prop))
    assert item.property('value') == value and float(text.property('text')) == value
print('child ok', flush=True)
'''


def test_the_first_value_typed_with_bands_ranges_is_kept(tmpdir):
    _child(_START_END, tmpdir)


_WSM = _WINDOW + r'''
import numpy as np
from wwb_scanner.ui.pyside.graph import SpectrumGraphData
line = [o for o in win.findChildren(QtCore.QObject, 'statusLine')][0]

def export(path, url_suffix=''):
    url = QtCore.QUrl.fromLocalFile(os.path.abspath(path)).toString() + url_suffix
    js('activeSpectrum.save_to_file(Qt.resolvedUrl(%s))' % json.dumps(url))
    pump(0.7)
    assert os.path.getsize(path) > 0
    return line.property('text')

# two measured parts with a gap between them
with open('gap.csv', 'w') as f:
    for lo in (470, 480):
        f.write(''.join('%.3f,%.1f\n' % (lo + 0.025 * i, -60 - i % 7) for i in range(200)))
js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('gap.csv')).toString()))
pump(1.0)
text = export('out_wsm.csv', '#wsm')
assert 'OCCUPIED' in text and 'Exported out_wsm.csv' in text, text
assert text.index('OCCUPIED') < text.index('Exported'), text
assert line.property('color').name() == '#f59e0b'
# an export without a gap says only that it was done
text = export('out.csv')
assert text.startswith('Exported out.csv') and 'OCCUPIED' not in text, text
assert line.property('color').name() != '#f59e0b'
print('child ok', flush=True)
'''


def test_the_wsm_warning_stays_in_the_status_line(tmpdir):
    _child(_WSM, tmpdir)


_LARGE = _WINDOW + r'''
from wwb_scanner.ui.pyside import graph as graph_module
from wwb_scanner.file_handlers import BaseImporter
import threading

loader = win.findChildren(QtCore.QObject, 'scanFileLoader')[0]
line = win.findChildren(QtCore.QObject, 'statusLine')[0]
count = 'spectrumGraphs.filter(function(g){ return !!g }).length'
graph_module.BACKGROUND_IMPORT_BYTES = 1000
real = BaseImporter.import_file.__func__
gate, seen = threading.Event(), []

def slow(cls, filename):
    seen.append(threading.current_thread() is threading.main_thread())
    assert gate.wait(30)
    return real(cls, filename)

BaseImporter.import_file = classmethod(slow)

def load(path):
    js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath(path)).toString()))

with open('big.csv', 'w') as f:
    f.write(''.join('%.3f,%.1f\n' % (470 + 0.025 * i, -60 - i % 7) for i in range(200)))
load('big.csv')
pump(0.5)
# the window runs while the file is read: nothing in the list yet
assert js(count) == 0 and loader.property('busy') is True
assert 'Opening big.csv' in line.property('text'), line.property('text')
gate.set()
pump(1.5)
assert seen == [False], seen
assert js(count) == 1 and loader.property('busy') is False
assert abs(js('activeSpectrum.maxValue.x') - 474.975) < 1e-6
assert 'Opened big.csv' in line.property('text'), line.property('text')

# a file that can not be read leaves nothing behind, the selected scan stays
before = js('activeSpectrum.index')
with open('bad.csv', 'w') as f:
    f.write('not;a;scan\n' * 200)
load('bad.csv')
pump(1.5)
assert js(count) == 1 and js('activeSpectrum.index') == before and loader.property('busy') is False
assert line.property('text').startswith('Could not open bad.csv'), line.property('text')

# a small file is read at once, as before
graph_module.BACKGROUND_IMPORT_BYTES = 4 * 1024 * 1024
seen[:] = []
load('big.csv')
assert seen == [True] and js(count) == 2
pump(0.5)

# closing while a file is still being read ends the program normally
graph_module.BACKGROUND_IMPORT_BYTES = 1000
gate.clear()
load('big.csv')
pump(0.3)
win.close()
pump(0.3)
print('child ok', flush=True)
'''


def test_a_large_file_is_read_in_the_background(tmpdir):
    _child(_LARGE, tmpdir)


# ------------------------------------------------------------------ DC on the coax

@pytest.mark.parametrize('path, words', [
    (('README.md',), ('no DC on the coax', 'DC-блок')),
    (('tools', 'portable', 'README_PORTABLE.txt'), ('no DC voltage on the antenna cable', 'DC-блок')),
])
def test_the_readmes_warn_about_dc_on_the_coax(path, words):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if not os.path.isfile(os.path.join(root, 'setup.cfg')):
        pytest.skip('not a source tree')
    with open(os.path.join(root, *path), encoding='utf-8') as f:
        text = f.read()
    for word in words:
        assert word in text, word


# ------------------------------------------------------------------ large scans on the graph

@pytest.mark.parametrize('n', [15001, 40000, 70000, 250000])
def test_a_large_scan_from_a_file_has_no_false_gaps(n):
    pytest.importorskip('wwb_scanner.ui.pyside.qt')
    np = pytest.importorskip('numpy')
    from wwb_scanner.ui.pyside import graph
    data = np.zeros(n, dtype=graph.GRAPH_DTYPE)
    data['x'] = 470. + 0.005 * np.arange(n)
    data['y'] = -98. + np.random.default_rng(n).normal(0, 1.2, n)
    hole = slice(n // 2, n // 2 + 400)                      # 2 MHz that were not measured
    data = np.delete(data, np.arange(n)[hole])
    got = []

    class Model:
        def set_from_graph_dtype(self, pts):
            got.append(pts)

    g = graph.SpectrumGraphData()
    g._model = Model()              # no chart: the points go to the model
    g.xy_data = data
    g._set_series_from_data()
    pts = got[-1]
    gaps = pts[pts['y'] == graph.GAP_Y]
    assert gaps.size == 2, gaps.size
    assert pts.size <= graph.MAX_GRAPH_POINTS + 2
    assert 470. + 0.005 * (n // 2) - 0.1 < gaps['x'][0] < gaps['x'][1] < 470. + 0.005 * (n // 2 + 400) + 0.1


# ------------------------------------------------------------------ small defects

def test_a_leak_at_0_hz_is_not_a_carrier_with_an_image():
    """The message was "images ... replaced: 28.800 (..., of 0.000)"."""
    from wwb_scanner.scanner import sample_processing as sp

    class Config:
        processing = {'clean_spurs': False, 'clean_images': True}
        sampling_config = {'auto_gain': False}

    class Scanner:
        spectrum = None
        config = Config()
        sampling_config = Config.sampling_config

    c = sp.SampleCollection.__new__(sp.SampleCollection)
    c.scanner = Scanner()
    c.aborted = False
    c.sample_sets = {}
    got = []
    c._replace_images = lambda zones, replace=True: got.append([z['carrier'] for z in zones])
    c.zone_floors = [({'carrier': 0.0}, None)]
    c.remove_images()
    assert got == []
    c.zone_floors = [({'carrier': 0.0}, None), ({'carrier': 638.2e6}, None)]
    c.remove_images()
    assert got == [[638.2e6]]


_IMPORT_MESSAGES = _WINDOW + r'''
line = win.findChildren(QtCore.QObject, 'statusLine')[0]

def load(path):
    js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath(path)).toString()))
    pump(1.0)
    return line.property('text')

with open('bad.csv', 'w') as f:
    f.write('not;a;scan\n')
text = load('bad.csv')
assert text.startswith('Could not open bad.csv') and text.count('bad.csv') == 1, text
assert line.property('color').name() == '#ff6b6b'
with open('good.csv', 'w') as f:
    f.write(''.join('%.3f,%.1f\n' % (470 + 0.025 * i, -60 - i % 7) for i in range(200)))
text = load('good.csv')
assert text.startswith('Opened good.csv'), text
assert line.property('color').name() != '#ff6b6b'
print('child ok', flush=True)
'''


def test_import_messages(tmpdir):
    _child(_IMPORT_MESSAGES, tmpdir)
