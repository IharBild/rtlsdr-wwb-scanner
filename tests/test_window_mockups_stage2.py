"""Modernisation of the window after the Stitch mockups (13.12.2026), stage 2: the export
window and the error banner.

Export:  a window before the file dialog with the formats as cards (the recommended one marked,
         raw data apart) and what the scan is (range, step, points). NOT taken over from the
         mockups: "only what the country allows" and "without hidden spurs" (the export has no
         such option; they would change the data of the file) and the file size (not known).
Errors:  one banner above the graph instead of a modal window that hid the graph (audit v5, S1);
         the actions fit the kind of the error. The modal window stays for a refused action
         (a session that cannot be saved while a scan runs).
"""
import os

import numpy as np
import pytest

from test_v2215_window import _child, _WINDOW

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QML = os.path.join(ROOT, 'wwb_scanner', 'ui', 'pyside', 'qml')


def _text(name):
    with open(os.path.join(QML, name), encoding='utf-8') as f:
        return f.read()


# ---- Python side -------------------------------------------------------------------------

@pytest.fixture
def graph():
    pytest.importorskip('PySide6')
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from wwb_scanner.ui.pyside import graph as g
    return g


def _scan(f_khz):
    from wwb_scanner.scan_objects.spectrum import Spectrum
    sp = Spectrum()
    sp.name = 'scan'
    f = np.asarray(f_khz, float) / 1000.
    sp.add_sample_set(frequency=f, dbFS=np.full(f.size, -100.))
    return sp


def test_the_scan_describes_itself_for_the_export_window(graph):
    gd = graph.SpectrumGraphData()
    gd.spectrum = _scan(np.arange(626000, 628001, 25))
    s = gd.exportSummary()
    assert s['points'] == 81
    assert (s['lo'], s['hi']) == (626.0, 628.0)
    assert s['stepKhz'] == 25.0


def test_no_scan_no_summary(graph):
    assert graph.SpectrumGraphData().exportSummary() == {}


def test_a_failed_export_is_told_apart_from_a_receiver_problem():
    from wwb_scanner.ui.pyside import status
    kind = status.error_kind
    assert kind('No RTL-SDR dongle found. Plug the dongle in (close other SDR programs) and press Start again.') == 'receiver'
    assert kind('LIBUSB_ERROR_NO_DEVICE (-4) while reading') == 'receiver'
    assert kind('Could not save scan.sdb3: [Errno 28] No space left on device') == 'export'
    # a session is not an export: "Export again" would not help
    assert kind('Could not save session venue.wwbsession: disk full') == ''
    assert kind('Could not open scan.csv: bad format') == ''
    assert kind('') == ''


def test_the_hub_keeps_the_kind_of_the_last_message():
    pytest.importorskip('PySide6')
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from wwb_scanner.ui.pyside.qt import QtCore
    from wwb_scanner.ui.pyside import status
    app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication(['t'])
    hub = status.StatusHub()
    hub.post('error', 'disk full', 'export')
    app.processEvents()
    assert hub.property('kind') == 'export' and hub.property('level') == 'error'
    hub.post('info', 'done')                    # no kind given: none left over
    app.processEvents()
    assert hub.property('kind') == ''


def test_the_modal_window_no_longer_opens_for_every_error():
    main = _text('main.qml')
    assert 'ErrorBanner' in main
    # the hub's message handler must not open the modal window any more
    handler = main[main.index('StatusHub {'):main.index('function askExport')]
    assert 'errorDialog.open' not in handler
    assert 'sessionProblem' in main and 'errorDialog.open' in main      # a refused action still asks


# ---- window ------------------------------------------------------------------------------

_CODE = _WINDOW + r'''
d = str(ui_main.QML_PATH)

keep = []       # a component that goes out of scope takes its objects with it

def probe(src):
    comp = QtQml.QQmlComponent(engine)
    keep.append(comp)
    comp.setData(src.encode(), QtCore.QUrl.fromLocalFile(d + '/probe.qml'))
    obj = comp.create()
    assert obj is not None, comp.errors()
    pump(0.4)
    return obj

def find(root, name):
    # a dialog keeps its content in contentItem; the delegates of a Repeater are children of the drawn tree
    out = list(root.findChildren(QtCore.QObject, name))
    for top in (root, root.property('contentItem')):
        if top is not None and hasattr(top, 'childItems'):
            out += [i for i in below(top) if i.objectName() == name and i not in out]
    return out

def calc(obj, code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(obj), obj, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value

# --- the format window
host = probe("""
import QtQuick 2.12
Item {
    id: host
    property string got: ''
    property QtObject dlg: d
    ExportFormatDialog {
        id: d
        summary: ({points: 24001, lo: 400.0, hi: 1000.0, stepKhz: 25.0})
        onChosen: function(filter) { host.got = filter }
    }
}
""")
dlg = host.property('dlg')
for key in ('sdb3', 'sdb2', 'sdb', 'wsm', 'csv', 'npz'):
    assert find(dlg, 'exportFormat_' + key), key
assert calc(dlg, 'selected') == 'Shure WWB 7 (*.sdb3)', calc(dlg, 'selected')   # the recommended one first
assert find(dlg, 'exportRecommended')[0].property('text') == 'recommended'
# raw data is apart from the coordination formats
assert calc(dlg, 'rawFormats.length') == 1 and calc(dlg, 'rawFormats[0].key') == 'npz'
assert calc(dlg, 'coordFormats.length') == 5
# the summary says what the scan is: no file size (it is not known)
text = find(dlg, 'exportSummary')[0].property('text')
assert '400.0' in text and '1000.0' in text and '25' in text and '24001' in text.replace(' ', '').replace(' ', '').replace('\xa0', ''), text
assert 'KB' not in text and 'MB' not in text
# a click chooses, OK reports the choice with the exact name filter the file dialog knows
find(dlg, 'exportFormat_wsm')[0].clicked.emit()
pump(0.2)
assert calc(dlg, 'selected') == 'Sennheiser WSM CSV (*.csv)'
dlg.accept()
pump(0.2)
assert host.property('got') == 'Sennheiser WSM CSV (*.csv)', host.property('got')

# --- the file dialog shows only the chosen format
fd = named('exportDialog')[0]
assert len(calc(fd, 'nameFilters')) == 6
fd.setProperty('chosenFilter', 'Shure WWB 7 (*.sdb3)')
pump(0.2)
assert calc(fd, 'nameFilters') == ['Shure WWB 7 (*.sdb3)'], calc(fd, 'nameFilters')

# --- the error banner
host = probe("""
import QtQuick 2.12
Item {
    id: host
    width: 800; height: 300
    property QtObject banner: b
    property var fired: []
    ErrorBanner {
        id: b
        width: parent.width
        level: 'info'
        text: ''
        kind: ''
        onOpenDevice: host.fired = host.fired.concat(['device'])
        onLookAgain: host.fired = host.fired.concat(['again'])
        onExportAgain: host.fired = host.fired.concat(['export'])
        onShowDetails: host.fired = host.fired.concat(['details'])
    }
}
""")
b = host.property('banner')
shown = lambda: bool(calc(b, 'shown'))
assert not shown(), 'an info message must not make a banner'
b.setProperty('level', 'error'); b.setProperty('text', 'No RTL-SDR dongle found.'); b.setProperty('kind', 'receiver')
pump(0.2)
assert shown()
assert find(b, 'errorAction_device') and find(b, 'errorAction_lookAgain')
assert not any(i.property('visible') for i in find(b, 'errorAction_export'))
find(b, 'errorAction_device')[0].clicked.emit()
find(b, 'errorAction_lookAgain')[0].clicked.emit()
find(b, 'errorDetails')[0].clicked.emit()
pump(0.1)
assert calc(host, "fired.join(',')") == 'device,again,details', calc(host, "fired.join(',')")
# dismissed: gone, and a new error comes back
find(b, 'errorDismiss')[0].clicked.emit()
pump(0.2)
assert not shown()
b.setProperty('dismissed', False)
pump(0.2)
assert shown()
# an error of the export offers the export again (another folder), not the receiver
b.setProperty('kind', 'export'); b.setProperty('text', 'Could not save scan.sdb3: disk full')
pump(0.2)
assert any(i.property('visible') for i in find(b, 'errorAction_export'))
assert not any(i.property('visible') for i in find(b, 'errorAction_device'))
find(b, 'errorAction_export')[0].clicked.emit()
assert calc(host, "fired[fired.length - 1]") == 'export'
# a plain error has the details and nothing else
b.setProperty('kind', ''); pump(0.2)
assert shown() and not any(i.property('visible') for i in find(b, 'errorAction_export') + find(b, 'errorAction_device'))
print('child ok', flush=True)
'''


def test_export_format_window_and_error_banner(tmpdir):
    _child(_CODE, tmpdir)



_SUMMARY = _WINDOW + r'''
with open('whole.csv', 'w') as f:
    f.write(''.join('%.3f,%.1f\n' % (470 + 0.025 * i, -90 - i % 7) for i in range(2000)))
js('loadFromFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('whole.csv')).toString()))
pump(1.5)
# the wrapper of the scan passes the summary on, for the export window
assert js('typeof activeSpectrum.exportSummary') == 'function'
assert js('activeSpectrum.exportSummary().points') == 2000
print('child ok', flush=True)
'''


def test_export_summary_reaches_the_window_through_the_wrapper(tmpdir):
    _child(_SUMMARY, tmpdir)
