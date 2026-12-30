"""QA plan group U: run the real Qt window offscreen with the dongle simulator.

Run with PySide2 5.15 (Python 3.7-3.10) or PySide6 (Python 3.10+, V21.4):
    QT_QPA_PLATFORM=offscreen python tools/qa_ui.py [start end]
Prints one line per check; exit code 1 if a check failed.
"""
import os
import json
import re
import sys
import time
import types
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, os.path.join(ROOT, 'tests')]
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
TMP = tempfile.mkdtemp(prefix='qa_ui_')
os.environ['HOME'] = TMP

import numpy as np
import sim


def _ui_air():
    a = sim.Air(noise=0.03).tone(480.0e6, 0.02)
    for k in (17, 18, 19):                # own spurs 489.6 / 518.4 / 547.2 MHz (U15)
        a.tone(28.8e6 * k, 0.01)
    return a


class UIFakeRtlSdr(sim.FakeRtlSdr):
    """RtlSdr as the window uses it (device list, tuner type)."""
    gain_values = sim.R828D_GAINS
    air = None
    extra_kw = {}               # V20.5 (U25): e.g. gain_affects
    open_delay = 0.             # V22.8 (U44): opening takes this long (PC: ~1.6 s)
    def __init__(self, device_index=0, serial_number=None, device_serial=None, **kw):
        if UIFakeRtlSdr.open_delay:
            time.sleep(UIFakeRtlSdr.open_delay)
        kw.setdefault('air', UIFakeRtlSdr.air or _ui_air())
        for k, v in UIFakeRtlSdr.extra_kw.items():
            kw.setdefault(k, v)
        # QA_USB_DELAY=1: like the real V4 on Windows (V7 report: tune 0.053 s, data 0.042 s)
        if os.environ.get('QA_USB_DELAY') == '1':
            kw.setdefault('tune_delay', 0.053)
            kw.setdefault('read_delay', 0.021)
        sim.FakeRtlSdr.__init__(self, serial_number=serial_number, **kw)
    @staticmethod
    def get_device_serial_addresses():
        return ['00000001']
    @staticmethod
    def get_device_index_by_serial(serial):
        return 0
    def get_tuner_type(self):
        return 6


# QA_UI_REAL=1: the real dongle through the installed library (system test
# on the user's PC); otherwise the simulator
REAL = os.environ.get('QA_UI_REAL') == '1'
if not REAL:
    fake_mod = types.ModuleType('wwb_scanner.receivers.librtlsdr')
    fake_mod.RtlSdr = UIFakeRtlSdr
    sys.modules['wwb_scanner.receivers.librtlsdr'] = fake_mod

# V22.0: everything the window writes (history, logs, settings.ini) goes
# into the temporary folder, also on Windows (where HOME is not the home)
from wwb_scanner import paths              # noqa: E402
paths.set_data_dir(TMP)
from wwb_scanner.ui.pyside import qt       # noqa: E402
from wwb_scanner.ui.pyside.qt import QtCore, QtQml, QApplication  # noqa: E402

from wwb_scanner.ui.pyside import main as ui_main   # noqa: E402
from wwb_scanner.ui.pyside import scanner as ui_scanner, graph as ui_graph  # noqa: E402
from wwb_scanner.utils import dbstore      # noqa: E402

dbstore.DBStore.DB_PATH = os.path.join(TMP, 'db.json')
dbstore.DBStore.SCAN_DB_PATH = os.path.join(TMP, 'scan_db.json')

RESULTS = []
QML_WARNINGS = []


def check(name, ok, detail):
    RESULTS.append(ok)
    print('%s %-4s %s' % (name, 'OK' if ok else 'FAIL', detail), flush=True)


def handler(mode, context, message):
    if 'Implicitly defined onFoo' in message or 'QFontDatabase' in message:
        return      # QFontDatabase: no font folder for the offscreen platform on Windows (harmless)
    if 'missing font family' in message:
        return      # V23.2: the offscreen theme's "Monospace" on a Mac (CI), same kind
    level = qt.msg_level_name(mode)
    if level == 'FATAL':
        sys.stderr.write('QT FATAL: %s\n' % message)
    if level in ('WARNING', 'CRITICAL', 'FATAL'):
        QML_WARNINGS.append(message)


def pump(app, seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents(QtCore.QEventLoop.AllEvents, 50)
        time.sleep(0.005)


def find(root, pred):
    out = []
    for o in root.findChildren(QtCore.QObject):
        try:
            if pred(o):
                out.append(o)
        except Exception:
            pass
    return out


def has_method(sig):
    return lambda o: o.metaObject().indexOfMethod(QtCore.QMetaObject.normalizedSignature(sig).data().decode()) >= 0


def portable_qml_copy():
    """Copy of the QML folder (the window is tested from a copy).
    V21.4: the file dialogs keep their Settings in a property in the real
    QML now (Qt 5 FileDialog on Linux has no default property; Qt 6), so the
    copy is no longer rewritten."""
    import shutil
    from pathlib import Path
    dst = Path(TMP) / 'qml'
    shutil.copytree(str(ui_main.QML_PATH), str(dst))
    return dst


def main():
    start = float(sys.argv[1]) if len(sys.argv) > 2 else 0.5     # V22.8: the V4 tunes from 0.5 MHz (0 is refused)
    end = float(sys.argv[2]) if len(sys.argv) > 2 else 1766.0
    app = QApplication(sys.argv[:1])
    # V21.4: the style of the real window (Fusion). Qt 6 on Windows defaults to
    # the native "Windows" style, which refuses our customised controls and
    # warns (CI Windows + PySide6, 15.11.2026); Qt 5 and Linux did not show it.
    ui_main.apply_style()
    # V22.3.1: an organization name with nothing in the registry - with the
    # old one setup_settings copied the settings of earlier QA runs into the
    # temporary INI file and U29 could not check a first start (PC 18.11)
    app.setOrganizationName('rtlsdr-wwb-scanner-qa-ini')
    app.setApplicationName('wwb_scanner')
    QtCore.qInstallMessageHandler(handler)
    # V22.0: settings in an INI file in the (temporary) data folder, as the
    # window does (main.setup_settings)
    settings_path = ui_main.setup_settings('rtlsdr-wwb-scanner-qa-ini', 'wwb_scanner')
    print('settings file: %s' % settings_path, flush=True)
    # V20.8 (U29): are these the settings of a first start?
    fresh = not QtCore.QSettings().contains('Scan Config/windowSize')
    qml_dir = portable_qml_copy()
    engine = QtQml.QQmlApplicationEngine()
    engine.setBaseUrl(str(qml_dir))
    engine.addImportPath(str(qml_dir))
    engine.addImportPath(qt.compat_qml_dir(qml_dir))      # WwbCompat module
    print('Qt: %s' % qt.version_text(), flush=True)
    ui_main.register_qml_types()
    t0 = time.time()
    engine.load(str(qml_dir / 'main.qml'))
    roots = engine.rootObjects()
    check('U1', bool(roots) and not QML_WARNINGS, 'window loaded in %.2f s, QML warnings: %s'
          % (time.time() - t0, QML_WARNINGS[:3]))
    if not roots:
        return 1
    if os.environ.get('QA_UI_ONLY_U1') == '1':        # smoke: the window loads
        return 0 if all(RESULTS) else 1
    win = roots[0]
    win.show()
    pump(app, 1.0)

    scanners = find(win, lambda o: isinstance(o, ui_scanner.ScannerInterface))
    controls = find(win, has_method('scannerState(bool)'))
    configs = find(win, lambda o: isinstance(o, ui_scanner.ScanConfigData))
    check('U1b', bool(scanners and controls and configs), 'found scanner %d, controls %d, config %d'
          % (len(scanners), len(controls), len(configs)))
    si = scanners[0]
    cfg = si.scanConfig
    first_start = dict(sampleRate=si.sampleRate, gain=si.gain, windowSize=cfg.windowSize,
                       samplesPerSweep=cfg.samplesPerSweep, sweepsPerScan=cfg.sweepsPerScan,
                       sweepOverlapRatio=cfg.sweepOverlapRatio)
    if REAL:
        si.gain = float(os.environ.get('QA_UI_GAIN', '33.8'))
        print('real dongle, gain %.1f dB' % si.gain, flush=True)
    cfg.startFreq = start
    cfg.endFreq = end
    cfg.windowType = 'hann'
    cfg.windowSize = 96
    cfg.samplesPerSweep = 2048
    cfg.sweepsPerScan = 40
    cfg.sweepOverlapRatio = 0.65
    si.sampleRate = 2400.
    pump(app, 0.3)

    # U2/U3: press Start (same signal the button emits), measure the GUI
    gaps = []
    t_start = time.time()
    controls[0].scannerState.emit(True)
    last = time.time()
    finished_at = None
    seen_left = ''
    while time.time() - t_start < 900:
        app.processEvents(QtCore.QEventLoop.AllEvents, 50)
        now = time.time()
        gaps.append(now - last)
        last = now
        if not si.running and now - t_start > 1:
            finished_at = now
            break
        if not seen_left and now - t_start > 5:
            labels = find(win, lambda o: o.metaObject().indexOfProperty('text') >= 0
                          and str(o.property('text') or '').endswith(' left'))
            if labels:
                seen_left = str(labels[0].property('text'))
        time.sleep(0.002)
    dt = (finished_at or time.time()) - t_start
    gaps = np.array(gaps)
    spec = si.spectrum
    npts = spec.sample_data.size if spec is not None else 0
    check('U2', finished_at is not None, 'scan %.0f-%.0f MHz in window: %.1f s, %d points' % (start, end, dt, npts))
    check('U3', gaps.max() < 5.0, 'longest GUI freeze %.2f s (99th pct %.3f s), >0.5 s freezes: %d'
          % (gaps.max(), np.percentile(gaps, 99), (gaps > 0.5).sum()))
    pump(app, 2.0)
    gds = find(win, lambda o: isinstance(o, ui_graph.SpectrumGraphData))
    counts = [g._series.count for g in gds if g._series is not None]
    # the line has about one point per pixel of the plot (at least VIEW_MIN_POINTS), never more than
    # the old limit; the scan itself keeps every point (npts)
    chart_items = find(win, lambda o: o.metaObject().indexOfProperty('plotArea') >= 0)
    px = int(chart_items[0].property("plotArea").width()) if chart_items else 0
    want = max(px, ui_graph.VIEW_MIN_POINTS)
    check('U7', bool(counts) and 0.5 * min(want, npts) <= max(counts) <= min(1.3 * want, ui_graph.MAX_GRAPH_POINTS + 1),
          'chart series points %s (plot %d px, scan %d points)' % (counts, px, npts))
    # U8: the curves of the visible scans are painted: an image with pixels of the line's colour
    from wwb_scanner.ui.pyside import plot_item
    painted = [plot_item._images.get(g._series._id) for g in gds if g._series is not None and g._series.count > 1]
    good = [im is not None and im.width() > 10 and im.height() > 10 for im in painted]
    check('U8', bool(good) and all(good), 'curves painted: %s' % [
        '%dx%d' % (im.width(), im.height()) if im is not None else None for im in painted])
    shot = os.environ.get('QA_SHOT')
    if shot:
        img = win.grabWindow()
        print('screenshot', shot, img.save(shot), img.width(), img.height())

    # U6: export through the graph object (what File > Export calls)
    live = find(win, lambda o: isinstance(o, ui_graph.SpectrumGraphData) and o.spectrum is not None)
    ok6 = []
    for ext in ('csv', 'sdb2'):
        p = os.path.join(TMP, 'ui_export.' + ext)
        try:
            live[-1].save_to_file(QtCore.QUrl.fromLocalFile(p))
            ok6.append('%s %d bytes' % (ext, os.path.getsize(p)))
        except Exception as exc:
            ok6.append('%s %r' % (ext, exc))
    check('U6', all('bytes' in s for s in ok6), 'export: %s' % ok6)

    # U9: File > Export the way the dialog does it (ExportDialog.doExport in QML,
    # scan of the window as graphData, every format of the dialog, name typed
    # without extension)
    dlg = find(win, lambda o: o.metaObject().indexOfProperty('nameFilters') >= 0
               and 'sdb2' in ' '.join(o.property('nameFilters') or []) and o.metaObject().indexOfMethod('doExport(QVariant,QVariant)') >= 0)
    ok9 = []
    if not dlg or not live:
        ok9.append('no export dialog with doExport (V11.1 QML not installed?)')
    else:
        d = dlg[0]
        d.setProperty('graphData', live[-1])
        ctx = QtQml.QQmlEngine.contextForObject(d)
        for n, filt in enumerate(list(d.property('nameFilters'))):
            ext = re.search(r'\*\.(\w+)', filt).group(1)
            base = os.path.join(TMP, 'ui_dialog_export_%d_%s' % (n, ext))
            js = 'doExport(%s, %s)' % (json.dumps(QtCore.QUrl.fromLocalFile(base).toString()), json.dumps(filt))
            e = QtQml.QQmlExpression(ctx, d, js)
            v = e.evaluate()
            err = e.error().toString() if e.hasError() else ''
            p = base + '.' + ext
            if os.path.exists(p) and ext == 'csv':
                # V19: two CSV layouts, the chosen filter decides
                head = open(p, newline='').read(9)
                want_wsm = 'WSM' in filt
                if want_wsm != head.startswith('Receiver;'):
                    ok9.append('csv WRONG LAYOUT for %r: starts %r' % (filt, head))
                    continue
                ext = 'csv-wsm' if want_wsm else 'csv-wwb'
            ok9.append('%s %s' % (ext, ('%d bytes' % os.path.getsize(p)) if os.path.exists(p) else 'NOT SAVED %r %s' % (v, err)))
    check('U9', bool(ok9) and all('bytes' in s for s in ok9), 'File > Export via dialog code: %s' % ok9)

    # U57 (V23.2): a scan with gaps goes to WSM only after the question; Cancel
    # writes nothing, OK writes the file with the gaps as OCCUPIED
    try:
        from wwb_scanner.scan_objects.spectrum import Spectrum
        asked = find(win, lambda o: o.objectName() == 'wsmGapConfirm')
        if not asked or not dlg:
            check('U57', False, 'no wsmGapConfirm dialog or no export dialog')
        else:
            q, d = asked[0], dlg[0]
            fq = np.r_[np.arange(626000, 627001, 25), np.arange(627200, 628001, 25)] / 1000.
            sp = Spectrum()
            sp.name = 'gaps'
            sp.add_sample_set(frequency=fq, dbFS=np.full(fq.size, -100.))
            gd = ui_graph.SpectrumGraphData()
            gd.spectrum = sp
            d.setProperty('graphData', gd)
            ctx = QtQml.QQmlEngine.contextForObject(d)
            base = os.path.join(TMP, 'ui_wsm_gaps')
            out = base + '.csv'
            if os.path.exists(out):
                os.remove(out)
            wsm_filt = [f for f in d.property('nameFilters') if 'WSM' in f][0]
            js = 'doExport(%s, %s)' % (json.dumps(QtCore.QUrl.fromLocalFile(base).toString()), json.dumps(wsm_filt))
            QtQml.QQmlExpression(ctx, d, js).evaluate()
            pump(app, 0.3)
            asked_ranges = q.property('gaps')
            not_yet = not os.path.exists(out)
            QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(q), q, 'reject()').evaluate()
            pump(app, 0.3)
            after_cancel = not os.path.exists(out)
            QtQml.QQmlExpression(ctx, d, js).evaluate()
            pump(app, 0.3)
            QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(q), q, 'accept()').evaluate()
            pump(app, 0.5)
            text = open(out, newline='').read() if os.path.exists(out) else ''
            check('U57', asked_ranges == '627.025-627.175' and not_yet and after_cancel
                  and text.startswith('Receiver;') and '627100;100;48;' in text,
                  'WSM export with a gap: asked about %r, nothing written before OK %s, after Cancel %s, '
                  'after OK %d bytes, gap row occupied %s' % (asked_ranges, not_yet, after_cancel, len(text),
                                                              '627100;100;48;' in text))
    except Exception as exc:
        check('U57', False, 'error: %r' % (exc,))

    # U4: import a 70 000-point CSV into the window
    att = '/mnt/user-data/attachments/050ccbf1-1a7a-5f20-9122-2d859dde1399/387d523b-NEW6-2_SDR_RTL_470-800_test.csv'
    if os.path.exists(att):
        t0 = time.time()
        try:
            g = ui_graph.SpectrumGraphData()
            g.load_from_file(QtCore.QUrl.fromLocalFile(att))
            pump(app, 0.5)
            check('U4', True, 'load 69 401-point CSV: %.1f s, %d points'
                  % (time.time() - t0, g.xy_data.size))
        except Exception as exc:
            check('U4', False, 'load CSV failed: %r' % (exc,))
    # second scan right after the first (Start again)
    t_start = time.time()
    cfg.startFreq, cfg.endFreq = 470.0, 480.0
    controls[0].scannerState.emit(True)
    pump(app, 0.5)
    while si.running and time.time() - t_start < 60:
        pump(app, 0.1)
    check('U5', not si.running, 'second scan after the first: %.1f s' % (time.time() - t_start))
    v16_checks(app, win, controls, si, seen_left)
    v17_checks(app, win, controls, si)
    v18_checks(app, win, controls, si)
    v181_checks(app, win, controls, si)
    v203_checks(app, win)
    v204_checks(app, win, controls, si)
    v205_checks(app, win, si)
    v206_checks(app, win, si)
    v207_checks(app, win, si)
    v210_checks(app, win)
    v211_checks(app, win, si)
    v212_checks(app, win, si)
    v224_checks(app, win, si)
    v227_checks(app, win, si)
    v228_checks(app, win, si)
    v229_checks(app, win, si)
    v2212_checks(app, win, si)
    v2214_dongle_checks(app, win)
    v2214_window_checks(app, win, si)
    v23_airspy_checks(app, win, controls, si)
    v209_checks(app, win, si)
    v208_checks(app, win, controls, si, fresh, first_start)
    win.close()
    pump(app, 0.3)
    return 0 if all(RESULTS) else 1


def v16_checks(app, win, controls, si, seen_left):
    """V16: status line / error dialog, spur marks, presets, time left."""
    import logging
    import threading
    try:
        from wwb_scanner.ui.pyside import status as ui_status
    except ImportError:
        check('U10', False, 'no wwb_scanner.ui.pyside.status (V16 not installed)')
        return
    hubs = find(win, lambda o: isinstance(o, ui_status.StatusHub))
    if not hubs:
        check('U10', False, 'no StatusHub in the window')
        return
    hub = hubs[0]
    th = threading.Thread(target=lambda: logging.getLogger('wwb_scanner.qa').warning('qa warning from scan thread'))
    th.start(); th.join()
    pump(app, 0.3)
    ok_warn = hub.text == 'qa warning from scan thread' and hub.level == 'warning'
    logging.getLogger('wwb_scanner.qa').error('qa error message')
    pump(app, 0.3)
    # 13.12.2026: an error is shown by the banner above the graph (ErrorBanner), not by a modal window
    banner = [o for o in win.findChildren(QtCore.QObject) if o.objectName() == 'errorBanner']
    opened = bool(banner) and bool(banner[0].property('shown'))
    check('U10', ok_warn and opened and hub.level == 'error',
          'status line %r (%s), error banner shown %s, log %s' % (hub.text, hub.level, opened, hub.logFile))
    # U11: spur marks drawn inside the visible range
    def walk(item):
        for c in item.childItems():
            yield c
            for g in walk(c):
                yield g
    marks = [o for o in walk(win.contentItem())
             if o.metaObject().indexOfProperty('f') >= 0 and o.metaObject().indexOfProperty('span') >= 0]
    vis = [round(float(m.property('f')), 1) for m in marks if m.property('visible')]
    want, cleaned = 16, False
    try:
        # V20.9: a scan cleaned of spurs brings its own marks (hidden and kept),
        # any other scan gets the 16 known frequencies
        gr = [o for o in win.findChildren(QtCore.QObject) if o.metaObject().indexOfMethod('spurMarkModel()') >= 0]
        if gr:
            want = int(_qml_eval(gr[0], 'spurMarkModel().length'))
            cleaned = bool(_qml_eval(gr[0], 'activeSpectrum ? activeSpectrum.spursCleaned : false'))
    except Exception:
        pass
    check('U11', len(marks) == want and (cleaned or want == 16),
          'spur marks: %d drawn, %d expected (%s), %d visible in the current view %s'
          % (len(marks), want, 'of this scan' if cleaned else 'known frequencies', len(vis), vis[:4]))
    # U12: preset sets the range
    combos = find(win, lambda o: o.metaObject().indexOfSignal('activated(int)') >= 0
                  and str(o.property('displayText') or '').startswith('Preset'))
    cfg = si.scanConfig
    if combos:
        combos[0].activated.emit(2)
        pump(app, 0.3)
    check('U12', bool(combos) and cfg.startFreq == 470 and cfg.endFreq == 800,
          'preset "UHF 470-800" -> %.1f-%.1f MHz (%d presets)' % (cfg.startFreq, cfg.endFreq,
                                                             combos[0].property('count') if combos else 0))
    check('U13', bool(seen_left), 'time left during the scan: %r' % (seen_left,))
    if QML_WARNINGS:
        print('QML warnings so far:', QML_WARNINGS[:5])


def v17_checks(app, win, controls, si):
    """V17: clean scan options, calibration, cleaned scan."""
    try:
        from wwb_scanner.scanner import cleanup
    except ImportError:
        check('U14', False, 'no wwb_scanner.scanner.cleanup (V17 not installed)')
        return
    names = ['cleanSpursSwitch', 'cleanRippleSwitch', 'cleanFloorSwitch', 'autoGainSwitch']
    def by_name(n):
        objs = win.findChildren(QtCore.QObject, n)
        return objs[0] if objs else None
    dlg = [o for o in win.findChildren(QtCore.QObject) if o.property('title') == 'Scan settings']
    if dlg:
        QtCore.QMetaObject.invokeMethod(dlg[0], 'open')
        pump(app, 0.5)
    sw = {n: by_name(n) for n in names}
    lbl = by_name('calibrationLabel')
    states = {n: (bool(o.property('checked')) if o is not None else None) for n, o in sw.items()}
    check('U14', bool(dlg) and all(states.values()) and lbl is not None and by_name('calibrateButton') is not None,
          'scan settings: %s; calibration: %r' % (states, lbl.property('text') if lbl is not None else None))
    if dlg:
        QtCore.QMetaObject.invokeMethod(dlg[0], 'close')
        pump(app, 0.3)
    # U15 (kit-8.1): a scan long enough to hold own spurs (480-560 MHz:
    # 489.6, 518.4, 547.2) is cleaned, the values as measured are kept
    t0 = time.time()
    si.scanConfig.startFreq, si.scanConfig.endFreq = 480.0, 560.0
    controls[0].scannerState.emit(True)
    pump(app, 0.5)
    while si.running and time.time() - t0 < 300:
        pump(app, 0.1)
    sp = si.spectrum
    info = getattr(sp, 'cleanup_info', None) if sp is not None else None
    raw = getattr(sp, 'raw_dbFS', None) if sp is not None else None
    gone = (info or {}).get('spurs_removed') or []
    check('U15', bool(info) and info.get('spurs') and raw is not None and raw.size == sp.sample_data.size
          and (len(gone) >= 1 or REAL) and info.get('ripple') == 'scan',   # on air a spur can sit under a signal
          'scan 480-560 in %.0f s: spurs removed %s, ripple %s (%s dB), floor levelled %s%s'
          % (time.time() - t0, gone, (info or {}).get('ripple'), (info or {}).get('ripple_pp_db'),
             (info or {}).get('flatten'), ('; ' + info['floor_skipped']) if (info or {}).get('floor_skipped') else ''))
    # U16: calibration (shortened range in the simulator), then a levelled scan
    if REAL:
        check('U16', True, 'skipped with the real dongle (calibration needs the antenna removed)')
        return
    old = cleanup.CALIBRATION_RANGE_MHZ
    cleanup.CALIBRATION_RANGE_MHZ = (400.0, 720.0)
    hubs = [o for o in win.findChildren(QtCore.QObject) if o.metaObject().indexOfProperty('logFile') >= 0]
    try:
        t0 = time.time()
        si.calibrate()
        pump(app, 0.5)
        while si.running and time.time() - t0 < 300:
            pump(app, 0.1)
        pump(app, 0.5)
        text = hubs[0].property('text') if hubs else ''
        saved = os.path.exists(cleanup.profile_path(si.gain, si.sampleRate * 1e3))
        lbl_text = lbl.property('text') if lbl is not None else ''
        si.scanConfig.startFreq, si.scanConfig.endFreq = 470.0, 490.0
        controls[0].scannerState.emit(True)
        pump(app, 0.5)
        while si.running and time.time() - t0 < 400:
            pump(app, 0.1)
        info = getattr(si.spectrum, 'cleanup_info', None) or {}
        check('U16', saved and 'Calibration saved' in str(text) and info.get('flatten'),
              'calibration %.0f s: %r; label %r; next scan levelled: %s'
              % (time.time() - t0, text, lbl_text[:60], info.get('flatten')))
    finally:
        cleanup.CALIBRATION_RANGE_MHZ = old
    if QML_WARNINGS:
        print('QML warnings so far:', QML_WARNINGS[:5])


def v18_checks(app, win, controls, si):
    """V18: Bands dialog (systems + country), scan of several ranges in the
    window, regulation strip, back to one range."""
    try:
        from wwb_scanner import bands
    except ImportError:
        check('U17', False, 'no wwb_scanner.bands (V18 not installed)')
        return
    dlg = [o for o in win.findChildren(QtCore.QObject) if o.property('title') == 'Bands: your systems and the country']
    sets = [o for o in win.findChildren(QtCore.QObject) if o.metaObject().indexOfProperty('selected') >= 0
            and o.metaObject().indexOfProperty('country') >= 0]
    if not dlg or not sets:
        check('U17', False, 'Bands dialog %d, settings %d' % (len(dlg), len(sets)))
        return
    d, st = dlg[0], sets[0]
    if os.environ.get('QA_SHOT_BANDS'):
        win.setWidth(1500)
        win.setHeight(900)
    st.setProperty('country', 'PL')
    st.setProperty('selected', '[]')
    n_warn = len(QML_WARNINGS)
    QtCore.QMetaObject.invokeMethod(d, 'open')
    pump(app, 0.8)
    ctx = QtQml.QQmlEngine.contextForObject(d)
    def js(code):
        e = QtQml.QQmlExpression(ctx, d, code)
        v = e.evaluate()
        return (v[0] if isinstance(v, tuple) else v), (e.error().toString() if e.hasError() else '')
    errs = []
    for sid in ('Shure|BLX|K3E', 'Shure|PSM 300|S8', 'Shure|PSM 300|T11'):
        errs.append(js('setChosen(%s, true)' % json.dumps(sid))[1])
    pump(app, 0.3)
    count, e1 = js('info.count')
    rows, e2 = js('rowCount')
    text, e3 = js('info.text')
    shot = os.environ.get('QA_SHOT_BANDS')
    if shot:
        img = win.grabWindow()
        print('screenshot', shot, img.save(shot), img.width(), img.height())
    check('U17', count == 3 and rows == len(bands.SYSTEMS) and not any(errs + [e1, e2, e3])
          and len(QML_WARNINGS) == n_warn,
          'dialog: %s rows, %s ranges chosen; plan: %r; errors %s; new QML warnings %s'
          % (rows, count, str(text)[:120], [x for x in errs + [e1, e2, e3] if x], QML_WARNINGS[n_warn:][:3]))
    QtCore.QMetaObject.invokeMethod(d, 'accept')
    pump(app, 0.5)
    cfg = si.scanConfig
    graphs = [o for o in win.findChildren(QtCore.QObject) if o.metaObject().indexOfProperty('regRegions') >= 0]
    regs = graphs[0].property('regRegions') if graphs else None
    if hasattr(regs, 'toVariant'):
        regs = regs.toVariant()
    btn = [o for o in win.findChildren(QtCore.QObject) if str(o.property('text') or '').startswith('Bands: ')
           and str(o.property('text') or '').endswith(' ranges')]
    check('U18', cfg.scanRanges.count('[') == 4 and cfg.startFreq == 606 and cfg.endFreq == 865
          and bool(regs) and bool(btn),
          'after "Scan these ranges": scanRanges %r, range %.0f-%.0f, regulation regions %d, button %r'
          % (cfg.scanRanges, cfg.startFreq, cfg.endFreq, len(regs or []),
             btn[0].property('text') if btn else None))
    t0 = time.time()
    controls[0].scannerState.emit(True)
    pump(app, 0.5)
    while si.running and time.time() - t0 < 300:
        pump(app, 0.1)
    pump(app, 1.0)
    sp = si.spectrum
    f = np.asarray(sp.sample_data.frequency, float) if sp is not None else np.zeros(0)
    in_gap = int(((f > 630.01) & (f < 822.99)).sum() + ((f > 832.01) & (f < 862.99)).sum())
    gds = [g for g in find(win, lambda o: isinstance(o, ui_graph.SpectrumGraphData))
           if getattr(g, 'spectrum', None) is sp and getattr(g, 'xy_data', None) is not None]
    drops = 0
    if gds:
        drops = int((ui_graph.with_gaps(ui_graph.decimate_max(gds[0].xy_data, gds[0]._decim_k))['y'] < -200).sum())
    hubs = [o for o in win.findChildren(QtCore.QObject) if o.metaObject().indexOfProperty('logFile') >= 0]
    status = str(hubs[0].property('text')) if hubs else ''
    shot = os.environ.get('QA_SHOT_MULTI')
    if shot:
        img = win.grabWindow()
        print('screenshot', shot, img.save(shot), img.width(), img.height())
    check('U19', f.size > 0 and in_gap == 0 and f.min() >= 605.9 and f.max() <= 865.1 and drops == 4
          and 'ranges' in status,
          'scan of 3 ranges in %.0f s: %d points, %d in the gaps, %d gap points on the chart; status %r'
          % (time.time() - t0, f.size, in_gap, drops, status[:100]))
    acts = [o for o in win.findChildren(QtCore.QObject) if str(o.property('text') or '') == 'Scan &one range again']
    if acts:
        QtCore.QMetaObject.invokeMethod(acts[0], 'trigger')
        pump(app, 0.3)
    check('U20', bool(acts) and cfg.scanRanges == '', 'Bands > Scan one range again: scanRanges %r' % cfg.scanRanges)


def v181_checks(app, win, controls, si):
    """V18.1 (audit): a damaged file gives a message in the window and leaves
    it working; U22 (V21.0): no Smoothing / Scaling, a short scan ends."""
    hubs = [o for o in win.findChildren(QtCore.QObject) if o.metaObject().indexOfProperty('logFile') >= 0]
    if not hubs:
        check('U21', False, 'no status hub')
        return
    msgs = []
    hubs[0].message.connect(lambda level, text: msgs.append((level, text)))
    import tempfile
    bad = os.path.join(tempfile.mkdtemp(prefix='qa_ui_'), 'damaged.sdb3')
    with open(bad, 'wb') as fh:
        fh.write(b'//@ShureScan{"BitWidth": 24, "BinarySchema": []}@Binary:' + os.urandom(200))
    gds = [g for g in find(win, lambda o: isinstance(o, ui_graph.SpectrumGraphData))
           if hasattr(g, 'load_from_file')]
    err = None
    try:
        gds[0].load_from_file(QtCore.QUrl.fromLocalFile(bad))
    except Exception as exc:
        err = exc
    pump(app, 0.5)
    got = [t for lvl, t in msgs if lvl == 'error' and 'Could not open' in t]
    check('U21', err is None and bool(got) and bool(gds),
          'damaged .sdb3 opened from the window: exception %r; messages %s' % (err, got[:1] or msgs[-2:]))
    # U22. Until V20.9: a scan too short for smoothing. V21.0: Smoothing and
    # Scaling are gone from the window; a short scan ends and is left as measured.
    cfg = si.scanConfig
    gone = not hasattr(cfg, 'smoothingEnabled') and not hasattr(cfg, 'scalingEnabled') \
        and not hasattr(si, 'smooth_scan') and not hasattr(si, 'scale_scan')
    dlg_sw = win.findChild(QtCore.QObject, 'cleanSpursSwitch')
    in_dialog = None
    if dlg_sw is not None:
        try:
            in_dialog = str(_qml_eval(dlg_sw, "typeof root.smoothingEnabled + '/' + typeof root.scalingEnabled"))
        except Exception as exc:
            in_dialog = 'error: %s' % exc
    if os.environ.get('QA_UI_REAL'):
        check('U22', gone and in_dialog == 'undefined/undefined',
              'Smoothing and Scaling removed: settings %s, dialog %s (short scan skipped with the real dongle)'
              % (gone, in_dialog))
        return
    old = (cfg.startFreq, cfg.endFreq, cfg.scanRanges)
    cfg.scanRanges = ''
    cfg.startFreq, cfg.endFreq = 863.0, 865.0
    del msgs[:]
    t0 = time.time()
    controls[0].scannerState.emit(True)
    pump(app, 0.5)
    while si.running and time.time() - t0 < 120:
        pump(app, 0.1)
    pump(app, 1.0)
    bad = [t for lvl, t in msgs if 'Smoothing' in t or 'Scaling' in t or lvl == 'error']
    n = int(si.spectrum.sample_data.size) if si.spectrum is not None else 0
    check('U22', not si.running and gone and in_dialog == 'undefined/undefined' and not bad and n == 81,
          'Smoothing and Scaling removed: settings %s, dialog %s; scan 863-865 MHz: %d points, window running=%s '
          'after %.0f s, messages %s' % (gone, in_dialog, n, si.running, time.time() - t0, bad[:2]))
    cfg.startFreq, cfg.endFreq, cfg.scanRanges = old


def v203_checks(app, win):
    """U23: View > Lost sensitivity bands / Removed image marks hide and show the V20.2 marks."""
    acts = {}
    for o in win.findChildren(QtCore.QObject):
        t = str(o.property('text') or '')
        if t in ('&Lost sensitivity bands', 'Removed &image marks', '&Image marks') \
                and 'Action' in o.metaObject().className():
            acts[t] = o
    graphs = [o for o in win.findChildren(QtCore.QObject) if o.metaObject().indexOfProperty('showLossBands') >= 0
              and o.metaObject().indexOfProperty('activeSpectrum') >= 0]
    reps = {n: win.findChild(QtCore.QObject, n) for n in ('lossBandRepeater', 'imageMarkRepeater')}
    image_action = '&Image marks' if '&Image marks' in acts else 'Removed &image marks'   # V20.9: renamed
    if len(acts) != 2 or not graphs or None in reps.values():
        check('U23', False, 'View actions %s, graphs %d, repeaters %s' % (sorted(acts), len(graphs), reps))
        return
    from wwb_scanner.ui.pyside.graph import SpectrumGraphData
    marked = 0
    for sg in win.findChildren(SpectrumGraphData):
        if sg.spectrum is not None:
            sg.spectrum.loss_bands = [{'lo': 600., 'hi': 610., 'db': 20., 'signal': 605.}]
            sg.spectrum.image_marks = [{'f': 607.4, 'of': 605.}]
            sg._update_marks()
            marked += 1
    pump(app, 0.3)

    def counts():
        return tuple(int(reps[n].property('count')) for n in ('lossBandRepeater', 'imageMarkRepeater'))
    shown = counts()
    seq = []
    for t in ('&Lost sensitivity bands', image_action):
        QtCore.QMetaObject.invokeMethod(acts[t], 'trigger')
        pump(app, 0.2)
        seq.append((bool(acts[t].property('checked')), counts()))
    for t in ('&Lost sensitivity bands', image_action):
        QtCore.QMetaObject.invokeMethod(acts[t], 'trigger')
        pump(app, 0.2)
    back = counts()
    pump(app, 1.0)    # Qt.labs.settings writes after a short delay
    s = QtCore.QSettings()
    s.beginGroup('User Interface')
    stored = (s.value('showLossBands'), s.value('showImageMarks'))
    s.endGroup()
    ok = (marked > 0 and shown[0] >= 1 and shown[1] >= 1 and seq[0] == (False, (0, shown[1]))
          and seq[1] == (False, (0, 0)) and back == shown
          and [str(v).lower() for v in stored] == ['true', 'true'])
    check('U23', ok, 'marks on %d spectra; shown %s, bands off %s, images off %s, both on %s; saved %s'
          % (marked, shown, seq[0], seq[1], back, stored))


def v204_checks(app, win, controls, si):
    """U24: File > Export while a scan is running asks first (the file would
    hold only the part measured so far); after the scan it does not."""
    if os.environ.get('QA_UI_REAL'):
        check('U24', True, 'INFO: skipped with the real dongle (needs a running scan)')
        return
    dlg = win.findChild(QtCore.QObject, 'exportUnfinishedDialog')
    act = [o for o in win.findChildren(QtCore.QObject)
           if str(o.property('text') or '') == '&Export' and 'Action' in o.metaObject().className()]
    if dlg is None or not act:
        check('U24', False, 'dialog %r, export action %d' % (dlg, len(act)))
        return
    cfg = si.scanConfig
    old = (cfg.startFreq, cfg.endFreq, cfg.scanRanges)
    cfg.scanRanges = ''
    # V21.3.1: 470-1000 (was 470-560): with the fast Welch the simulated
    # 470-560 scan could end before Export was pressed (CI, 15.11.2026)
    cfg.startFreq, cfg.endFreq = 470.0, 1000.0
    t0 = time.time()
    controls[0].scannerState.emit(True)
    pump(app, 0.3)
    while not si.running and time.time() - t0 < 10:
        pump(app, 0.1)
    pump(app, 0.5)
    was_running = bool(si.running)
    QtCore.QMetaObject.invokeMethod(act[0], 'trigger')
    pump(app, 0.3)
    during = bool(dlg.property('opened')) or bool(dlg.property('visible'))
    QtCore.QMetaObject.invokeMethod(dlg, 'reject')
    pump(app, 0.3)
    while si.running and time.time() - t0 < 120:
        pump(app, 0.1)
    pump(app, 1.0)
    fd = [o for o in win.findChildren(QtCore.QObject)
          if o.metaObject().indexOfProperty('graphData') >= 0 and o.metaObject().indexOfProperty('folder') >= 0]
    after_ok = None
    if fd:
        QtCore.QMetaObject.invokeMethod(act[0], 'trigger')
        pump(app, 0.5)
        after_ok = not (bool(dlg.property('opened')) or bool(dlg.property('visible')))
        try:
            QtCore.QMetaObject.invokeMethod(fd[0], 'close')
        except Exception:
            pass
        pump(app, 0.3)
    cfg.startFreq, cfg.endFreq, cfg.scanRanges = old
    check('U24', was_running and during and after_ok is not False,
          'scan running %s; Export during the scan asks first %s; after the scan asks %s'
          % (was_running, during, None if after_ok is None else not after_ok))


def v205_checks(app, win, si):
    """U25: Scan settings > Calibrate gain steps: survey + steps, table saved,
    status and the calibration label say so (simulator: 470-640 MHz)."""
    if REAL:
        check('U25', True, 'INFO: skipped with the real dongle (writes the table of your dongle)')
        return
    from wwb_scanner.scanner import gain_cal
    btn = win.findChild(QtCore.QObject, 'calibrateGainsButton')
    lbl = win.findChild(QtCore.QObject, 'calibrationLabel')
    hubs = [o for o in win.findChildren(QtCore.QObject) if o.metaObject().indexOfProperty('logFile') >= 0]
    old = (gain_cal.GAIN_CAL_RANGE_MHZ, UIFakeRtlSdr.air, UIFakeRtlSdr.extra_kw)
    gain_cal.GAIN_CAL_RANGE_MHZ = (470.0, 640.0)
    UIFakeRtlSdr.extra_kw = {'gain_affects': True}
    UIFakeRtlSdr.air = (sim.Air(noise=0.002).band(474e6, 482e6, 0.3).band(530e6, 538e6, 0.06)
                        .band(602e6, 610e6, 0.2).band(626e6, 634e6, 0.05))
    try:
        t0 = time.time()
        si.calibrateGains()
        pump(app, 0.5)
        while si.running and time.time() - t0 < 300:
            pump(app, 0.1)
        pump(app, 0.5)
        dt = time.time() - t0
        path = gain_cal.table_path(si.sampleRate * 1e3)
        saved = os.path.exists(path)
        text = str(hubs[0].property('text')) if hubs else ''
        lbl_text = ''
        if lbl is not None:
            try:
                lbl_text = str(si.calibrationStatus())
            except Exception:
                lbl_text = str(lbl.property('text'))
        check('U25', btn is not None and saved and 'Gain steps calibrated' in text
              and 'Gain steps calibrated' in lbl_text and not si.running,
              'gain %.1f dB; button %s; %.0f s; table saved %s; status %r; label %r'
              % (si.gain, btn is not None, dt, saved, text[:90], lbl_text[-90:]))
    finally:
        gain_cal.GAIN_CAL_RANGE_MHZ, UIFakeRtlSdr.air, UIFakeRtlSdr.extra_kw = old
        try:
            os.remove(gain_cal.table_path(si.sampleRate * 1e3))     # later checks: nominal steps
        except OSError:
            pass


def _qml_eval(obj, js):
    ctx = QtQml.QQmlEngine.contextForObject(obj)
    expr = QtQml.QQmlExpression(ctx, obj, js)
    val = qt.js_value(expr.evaluate())   # PySide2: (value, valueIsUndefined)
    if expr.hasError():
        raise RuntimeError(expr.error().toString())
    return val


def v207_checks(app, win, si):
    """U27: Clean scan block - short calibration lines with a state dot and
    (i) help; U28: a scan in the list is renamed and deleted."""
    box = win.findChild(QtCore.QObject, 'cleanScanBox')
    names = ['calibrationLabel', 'gainStepsLabel', 'floorCalDot', 'gainStepsDot', 'suggestGainButton']
    objs = {n: win.findChild(QtCore.QObject, n) for n in names}
    tips = [o for o in win.findChildren(QtCore.QObject) if o.metaObject().className().startswith('InfoTip')]
    info = {}
    try:
        info = dict(si.calibrationInfo())
    except Exception as exc:
        info = {'error': str(exc)}
    texts = [str(objs[n].property('text')) for n in ('calibrationLabel', 'gainStepsLabel') if objs[n] is not None]
    ok = (box is not None and str(box.property('title')) == 'Clean scan' and all(objs.values())
          and len(tips) >= 8 and info.get('floorState') in ('ok', 'warn', 'none')
          and info.get('stepsState') in ('ok', 'warn', 'none')
          and all(t and len(t) <= 120 and '\n' not in t for t in texts))
    check('U27', ok, 'title %r; %d info tips; states %s/%s; lines %r'
          % (box.property('title') if box is not None else None, len(tips), info.get('floorState'),
             info.get('stepsState'), texts))
    # U28
    cs = [o for o in win.findChildren(QtCore.QObject) if o.metaObject().indexOfMethod('renameItem(QVariant,QVariant)') >= 0]
    gr = [o for o in win.findChildren(QtCore.QObject) if o.metaObject().indexOfMethod('removeSpectrum(QVariant)') >= 0]
    if not cs or not gr:
        check('U28', False, 'scan list %s, graph %s' % (bool(cs), bool(gr)))
        return
    cs, gr = cs[0], gr[0]
    try:
        n0 = int(_qml_eval(gr, 'spectrumGraphs.filter(function(s){ return !!s; }).length'))
        if n0 < 2:      # one more graph to delete
            _qml_eval(gr, "addModel({})")
            pump(app, 0.5)
            n0 = int(_qml_eval(gr, 'spectrumGraphs.filter(function(s){ return !!s; }).length'))
        idx = int(_qml_eval(gr, 'spectrumGraphs.filter(function(s){ return !!s && !(s.scanner && s.scanner.running); })[0].index'))
        renamed = bool(_qml_eval(cs, "renameItem(%d, '  mics off, 17:20  ')" % idx))
        pump(app, 0.2)
        name = str(_qml_eval(gr, 'spectrumGraphs[%d].name' % idx))
        row_name = str(_qml_eval(cs, 'itemName(%d)' % idx))
        empty_refused = not bool(_qml_eval(cs, "renameItem(%d, '   ')" % idx))
        removed = bool(_qml_eval(gr, 'removeSpectrum(spectrumGraphs[%d])' % idx))
        pump(app, 0.3)
        n1 = int(_qml_eval(gr, 'spectrumGraphs.filter(function(s){ return !!s; }).length'))
        rows = int(_qml_eval(cs, 'itemCount()'))
        active_ok = bool(_qml_eval(gr, '!!activeSpectrum && activeSpectrum.index != %d' % idx))
        ok = (renamed and name == 'mics off, 17:20' and row_name == name and empty_refused and removed
              and n1 == n0 - 1 and rows == n1 and active_ok)
        check('U28', ok, 'renamed %s -> %r (list %r), empty name refused %s; deleted %s: graphs %d -> %d, '
              'list rows %d, another graph active %s' % (renamed, name, row_name, empty_refused, removed,
                                                        n0, n1, rows, active_ok))
    except Exception as exc:
        check('U28', False, 'error: %s' % exc)


def v208_checks(app, win, controls, si, fresh, first_start):
    """V20.8 (audit of 11.11.2026). U29: a first start has the tested settings;
    U30: untouched old factory settings are replaced once, touched ones never;
    U31: Scan settings fits the window and scrolls to "Suggest gain";
    U32: Start and Calibrate without a dongle say so and leave nothing behind."""
    factory = getattr(ui_scanner, 'FACTORY', None)
    if factory is None:
        check('U29', False, 'no FACTORY in ui/pyside/scanner.py (V20.8 not installed)')
        return
    # U29
    if fresh:
        same = all(abs(float(first_start[k]) - float(v)) < 1e-6 for k, v in factory.items())
        check('U29', same, 'settings of a first start: %s' % first_start)
    else:
        check('U29', True, 'INFO: settings of earlier QA runs are stored on this PC, first start not checked')
    # U30
    try:
        def state():
            return [float(_qml_eval(win, e)) for e in (
                'device_config.sampleRate', 'device_config.gain', 'scanConfig.windowSize',
                'scanConfig.samplesPerSweep', 'scanConfig.sweepsPerScan', 'scanConfig.sweepOverlapRatio')]
        def put(rate, gain, win_size, per_sweep, sweeps, overlap):
            _qml_eval(win, 'device_config.sampleRate = %r' % rate)
            _qml_eval(win, 'device_config.setGain(%r)' % gain)
            _qml_eval(win, 'scanConfig.windowSize = %r' % win_size)
            _qml_eval(win, 'scanConfig.samplesPerSweep = %r' % per_sweep)
            _qml_eval(win, 'scanConfig.sweepsPerScan = %r' % sweeps)
            _qml_eval(win, 'scanConfig.sweepOverlapRatio = %r' % overlap)
            _qml_eval(win, 'defaultsSettings.version = 0')
            pump(app, 0.1)
        before = state()
        new = [2400., 33.8, 96., 2048., 20., 0.65]       # V23.1: Sweeps Per Scan default 40 -> 20
        put(2048, 0.0, 128, 8192, 20, 0.5)
        replaced = bool(_qml_eval(win, 'replaceOldFactorySettings()'))
        pump(app, 0.2)
        after_old = state()
        again = bool(_qml_eval(win, 'replaceOldFactorySettings()'))
        put(2048, 20.7, 128, 8192, 20, 0.5)         # the user chose another gain: hands off
        touched = bool(_qml_eval(win, 'replaceOldFactorySettings()'))
        after_touched = state()
        put(*before)
        _qml_eval(win, 'defaultsSettings.version = 208')
        pump(app, 0.2)
        ok = (replaced and all(abs(a - b) < 1e-6 for a, b in zip(after_old, new)) and not again
              and not touched and after_touched == [2048., 20.7, 128., 8192., 20., 0.5]
              and abs(float(si.gain) - before[1]) < 1e-6)
        check('U30', ok, 'old factory settings -> %s (replaced %s, second call %s); gain changed by the user: '
              'replaced %s, stays %s' % (after_old, replaced, again, touched, after_touched))
    except Exception as exc:
        check('U30', False, 'error: %s' % exc)
    # U31
    scroller = win.findChild(QtCore.QObject, 'scanSettingsScroller')
    if scroller is None:
        check('U31', False, 'no scroll area in Scan settings')
    else:
        try:
            sizes = []
            for h in (768, 600):
                win.setHeight(h)
                pump(app, 0.3)
                _qml_eval(scroller, 'root.open()')
                pump(app, 0.5)
                dlg_h = float(_qml_eval(scroller, 'root.height'))
                over_h = float(_qml_eval(win, 'window.height'))
                _qml_eval(scroller, 'scroller.contentY = Math.max(0, scroller.contentHeight - scroller.height)')
                pump(app, 0.2)
                y = float(_qml_eval(scroller, 'suggestGainBtn.mapToItem(scroller, 0, 0).y'))
                view_h = float(_qml_eval(scroller, 'scroller.height'))
                btn_h = float(_qml_eval(scroller, 'suggestGainBtn.height'))
                top = float(_qml_eval(scroller, 'root.y'))
                sizes.append((h, dlg_h, over_h, top, 0 <= y and y + btn_h <= view_h + 1))
                _qml_eval(scroller, 'root.close()')
                pump(app, 0.3)
            ok = all(d <= o and t >= 0 and vis for _h, d, o, t, vis in sizes)
            check('U31', ok, '; '.join('window %d: dialog %.0f of %.0f px, top %.0f, "Suggest gain" reachable %s'
                                       % x for x in sizes))
        except Exception as exc:
            check('U31', False, 'error: %s' % exc)
    # U32 (last: it takes the dongle away from the window)
    try:
        from wwb_scanner.ui.pyside import status as ui_status
        hub = (find(win, lambda o: isinstance(o, ui_status.StatusHub)) or [None])[0]
        gr = [o for o in win.findChildren(QtCore.QObject) if o.metaObject().indexOfMethod('removeSpectrum(QVariant)') >= 0][0]
        n0 = int(_qml_eval(gr, 'spectrumGraphs.filter(function(s){ return !!s; }).length'))
        dev = si.deviceInfo
        si.deviceInfo = None
        pump(app, 0.2)
        controls[0].scannerState.emit(True)
        pump(app, 0.6)
        text = str(hub.text) if hub is not None else ''
        n1 = int(_qml_eval(gr, 'spectrumGraphs.filter(function(s){ return !!s; }).length'))
        started = bool(si.running)
        si.calibrate()
        pump(app, 0.2)
        cal = bool(si.calibrating)
        si.calibrateGains()
        pump(app, 0.2)
        gcal = bool(si._gain_calibrating)
        si.deviceInfo = dev
        # Start looks for a dongle plugged in after the program started
        looks = bool(_qml_eval(win, "typeof device_config.refreshDevices === 'function'"))
        ok = ('No RTL-SDR dongle found' in text and not started and n1 == n0 and not cal and not gcal
              and getattr(si, 'scan_init_thread', None) is None and looks)
        check('U32', ok, 'Start without a dongle: %r; running %s; graphs %d -> %d; calibration flags left %s/%s; '
              'Start looks for a new dongle %s' % (text[:60], started, n0, n1, cal, gcal, looks))
    except Exception as exc:
        check('U32', False, 'error: %s' % exc)


def v210_checks(app, win):
    """V21.0 (audit A5, step 1). U36: the level is named dBFS/Hz on the axis
    and in the readout, with an explanation; U37: an export is confirmed in
    the status line with what the numbers in the file are."""
    try:
        gr = [o for o in win.findChildren(QtCore.QObject) if o.metaObject().indexOfMethod('spurMarkModel()') >= 0]
        readout = win.findChild(QtCore.QObject, 'levelReadout')
        tip = win.findChild(QtCore.QObject, 'levelUnitTip')
        if not gr or readout is None or tip is None:
            check('U36', False, 'graph %s, readout %s, tip %s (V21.0 not installed)'
                  % (bool(gr), readout is not None, tip is not None))
            return
        axis = gr[0].property('levelAxis')
        plot = [o for o in gr[0].findChildren(QtCore.QObject) if o.metaObject().indexOfProperty('titleY') >= 0]
        title = str(plot[0].property('titleY')) if plot else None
        fmt_wide = str(axis.property('labelFormat'))
        keep = (float(axis.property('min')), float(axis.property('max')))
        axis.setProperty('min', -99.5)
        axis.setProperty('max', -97.5)
        pump(app, 0.2)
        step = float(axis.property('tickInterval'))
        fmt_narrow = str(axis.property('labelFormat'))
        axis.setProperty('min', keep[0])
        axis.setProperty('max', keep[1])
        pump(app, 0.2)
        text = str(readout.property('text'))
        tip_text = str(tip.property('text'))
        ok = (title == 'dBFS/Hz' and text.endswith('dBFS/Hz') and 'NOT dBm' in tip_text
              and fmt_wide == '%.0f' and (step >= 1 or fmt_narrow == '%.1f'))
        check('U36', ok, 'axis title %r, readout %r, labels %r, zoomed to 2 dB: tick %.2f dB, labels %r; '
              'explanation %d characters' % (title, text, fmt_wide, step, fmt_narrow, len(tip_text)))
    except Exception as exc:
        check('U36', False, 'error: %s' % exc)
    try:
        from wwb_scanner.ui.pyside import status as ui_status
        from wwb_scanner.ui.pyside.graph import SpectrumGraphData
        hub = (find(win, lambda o: isinstance(o, ui_status.StatusHub)) or [None])[0]
        sgs = [g for g in win.findChildren(SpectrumGraphData) if g.spectrum is not None]
        if hub is None or not sgs:
            check('U37', False, 'status hub %s, scans %d' % (hub is not None, len(sgs)))
            return
        import tempfile
        d = tempfile.mkdtemp(prefix='qa_ui_')
        got = []
        for name, frag in (('u37.csv', ''), ('u37.sdb2', ''), ('u37wsm.csv', 'wsm')):
            url = QtCore.QUrl.fromLocalFile(os.path.join(d, name))
            if frag:
                url.setFragment(frag)
            sgs[-1].save_to_file(url)
            pump(app, 0.3)
            got.append((name, os.path.exists(os.path.join(d, name)), str(hub.text)))
        # V22.15: a scan with gaps (3 ranges, left by U19 when the dongle is real) makes the
        # WSM export warn that the unmeasured points are written as OCCUPIED (V22.14): that
        # warning comes first in the line; a whole scan gets the "above the floor" note
        wsm = got[2][2]
        ok = (all(e for _, e, _ in got) and all(t.startswith('Exported ' + n) for n, _, t in got[:2])
              and 'dBFS/Hz' in got[0][2] and 'not dBm' in got[1][2]
              and ('above the floor' in wsm or ('not measured' in wsm and 'OCCUPIED' in wsm)))
        check('U37', ok, '; '.join('%s: %r' % (n, t[:95]) for n, _, t in got))
    except Exception as exc:
        check('U37', False, 'error: %s' % exc)


def v211_checks(app, win, si):
    """V21.1. U38: Device Settings - the sample rate field takes kHz or MHz,
    refuses nonsense, Cancel puts gain and sample rate back; U39: the status
    line is one line; Stop only asks the scan to end."""
    dlg = win.findChild(QtCore.QObject, 'deviceConfigPopup')
    if dlg is None or dlg.metaObject().indexOfMethod('parseSampleRate(QVariant)') < 0:
        check('U38', False, 'Device Settings without parseSampleRate (V21.1 not installed)')
        return
    try:
        got = [str(_qml_eval(dlg, 'String(parseSampleRate(%r))' % t)) for t in ('2400', '2.4', '2,048', '250', '5', 'abc', '400')]
        want = ['2400', '2400', '2048', '250', 'NaN', 'NaN', 'NaN']
        before = (float(dlg.property('gain')), float(dlg.property('sampleRate')))
        _qml_eval(dlg, 'open()')
        pump(app, 0.3)
        dlg.setProperty('sampleRate', 2048.)
        _qml_eval(dlg, 'setGain(12.5)')
        pump(app, 0.1)
        changed = (float(dlg.property('gain')), float(dlg.property('sampleRate')))
        _qml_eval(dlg, 'reject()')
        pump(app, 0.3)
        after = (float(dlg.property('gain')), float(dlg.property('sampleRate')))
        check('U38', got == want and after == before and changed != before,
              'field: %s; Cancel: %s -> %s -> %s' % (got, before, changed, after))
    except Exception as exc:
        check('U38', False, 'error: %s' % exc)
    try:
        line = win.findChild(QtCore.QObject, 'statusLine')
        from wwb_scanner.scanner import main as scan_main
        # one line since the Stitch mockups (16.12.2026): the whole text is in the tip and behind a click
        ok = line is not None and int(line.property('maximumLineCount')) == 1 and \
            hasattr(scan_main.Scanner, 'request_stop')
        check('U39', ok, 'status line: %s lines; Stop asks without waiting: %s' % (
            line.property('maximumLineCount') if line is not None else None, hasattr(scan_main.Scanner, 'request_stop')))
    except Exception as exc:
        check('U39', False, 'error: %s' % exc)


def v212_checks(app, win, si):
    """V21.2. U40: "Check peaks with less gain" is on at first, reaches the
    scan settings, and calibrations never use it; U41: a product of the
    dongle found by the check is drawn as a mark with its label."""
    from wwb_scanner.ui.pyside.graph import SpectrumGraphData
    sw = win.findChild(QtCore.QObject, 'verifyPeaksSwitch')
    if sw is None or not hasattr(SpectrumGraphData, 'productMarks'):
        check('U40', False, 'no "Check peaks with less gain" switch (V21.2 not installed)')
        return
    try:
        sc = si.scanConfig
        old = bool(sc.property('verifyPeaks'))
        first = bool(si.build_scan_config().sampling.verify_peaks)
        got = []
        for on in (False, True):
            _qml_eval(sw, 'root.open()')
            pump(app, 0.3)
            sw.setProperty('checked', on)
            pump(app, 0.1)
            _qml_eval(sw, 'root.accept()')
            pump(app, 0.3)
            got.append(bool(si.build_scan_config().sampling.verify_peaks) == on)
        cal = []
        for attr in ('calibrating', '_gain_calibrating'):
            keep = getattr(si, attr)
            setattr(si, attr, True)
            try:
                cal.append(bool(si.build_scan_config().sampling.verify_peaks))
            finally:
                setattr(si, attr, keep)
        sc.setProperty('verifyPeaks', old)
        check('U40', all(got) and first and not any(cal),
              'on at start %s; off/on reach the scan %s; calibrations use it %s' % (first, got, cal))
    except Exception as exc:
        check('U40', False, 'error: %s' % exc)
    try:
        rep = win.findChild(QtCore.QObject, 'productMarkRepeater')
        sgs = [g for g in win.findChildren(SpectrumGraphData) if g.spectrum is not None]
        if rep is None or not sgs:
            check('U41', True, 'INFO: no scan on the graph, product marks not checked (repeater %s)'
                  % (rep is not None))
            return
        gr = [o for o in win.findChildren(QtCore.QObject) if o.metaObject().indexOfMethod('spurMarkModel()') >= 0][0]
        active = _qml_eval(gr, 'activeSpectrum')
        sg = active.findChild(SpectrumGraphData) if active is not None else None
        if sg is None or sg.spectrum is None:
            sg = sgs[-1]
        sp = sg.spectrum
        keep = getattr(sp, 'product_marks', None)
        f = [float(v) for v in sp.sample_data['frequency']]
        mid = round((min(f) + max(f)) / 2., 3)
        sp.product_marks = [{'f': mid, 'delta': 19.6, 'drop': 10.9}]
        sg._update_marks()
        pump(app, 0.3)
        n = int(rep.property('count'))
        def walk(item):
            for c in item.childItems():
                yield c
                for g in walk(c):
                    yield g
        labels = [str(o.property('text')) for o in walk(win.contentItem())
                  if o.metaObject().indexOfProperty('text') >= 0
                  and str(o.property('text') or '').startswith('dongle product')]
        sp.product_marks = keep or []
        sg._update_marks()
        pump(app, 0.2)
        if not bool(_qml_eval(gr, 'activeSpectrum ? true : false')):
            check('U41', True, 'INFO: no active spectrum, product marks not checked')
            return
        check('U41', n == 1 and 'dongle product (-20 dB at -11 dB gain)' in labels,
              'marks %d, labels %s' % (n, labels))
    except Exception as exc:
        check('U41', False, 'error: %s' % exc)


def v224_checks(app, win, si):
    """V22.4. U42: the calibrations used are those of the chosen dongle
    (its serial number names the folder and the line in Scan settings), and
    the scan settings carry the dongle's index."""
    try:
        from wwb_scanner import dongles, paths
    except ImportError:
        check('U42', False, 'no wwb_scanner/dongles.py (V22.4 not installed)')
        return
    try:
        dev = si.deviceInfo
        serial = getattr(dev, 'device_serial', None) if dev is not None else None
        info = si.calibrationInfo()
        text = str(info.get('dongleText', ''))
        folder = paths.calibration_dir()
        lbl = win.findChild(QtCore.QObject, 'calDongleLbl')
        conf = si.user_scan_config()
        ok = (serial is not None and dongles.active() == serial and
              os.path.basename(folder) == dongles.key(serial) and serial in text and
              lbl is not None and conf.device.device_index == dev.device_index)
        check('U42', ok, 'dongle %r, folder %s, Scan settings %r, index in the scan %r'
              % (serial, os.path.basename(folder), text, conf.device.device_index))
    except Exception as exc:
        check('U42', False, 'error: %s' % exc)


def v227_checks(app, win, si):
    """V22.6 / V22.7. U43: three FFT windows; the switch "Own gain per band"
    reaches the scan settings (V22.12: on by default; V23.2: off by default)."""
    try:
        sw = win.findChild(QtCore.QObject, 'bandGainSwitch')
        sc = si.scanConfig
        default = bool(sc.bandGain)
        sc.bandGain = True
        on = si.user_scan_config().sampling.band_gain
        sc.bandGain = False
        off = si.user_scan_config().sampling.band_gain
        sc.bandGain = default
        from wwb_scanner.scanner.sample_processing import WINDOW_TYPES
        ok = sw is not None and on is True and off is False and default is False and \
            WINDOW_TYPES == ['hann', 'blackmanharris', 'flattop']
        check('U43', ok, 'switch %s, on -> %r, off -> %r, default %r, windows %s'
              % ('found' if sw is not None else 'MISSING', on, off, default, WINDOW_TYPES))
    except Exception as exc:
        check('U43', False, 'error: %s' % exc)


def v228_checks(app, win, si):
    """V22.8 (external audit 22.11.2026). U44: Stop pressed while the dongle
    is being opened ends the scan before its first tile (V22.7: the request
    was lost and the whole range was scanned). U45: closing the window during
    a scan stops it and waits for its threads; the dongle is closed by the
    scan (V22.7: the process ended with 0xC0000409)."""
    try:
        from wwb_scanner.ui.pyside import scanner as S
    except ImportError as exc:
        check('U44', False, 'error: %s' % exc)
        return
    if not hasattr(S, 'shutdown_all'):
        check('U44', False, 'no scanner.shutdown_all (V22.8 not installed)')
        return
    cfg = si.scanConfig
    old = (cfg.startFreq, cfg.endFreq)
    try:
        UIFakeRtlSdr.open_delay = 0. if REAL else 0.8
        cfg.startFreq, cfg.endFreq = 470.0, 520.0
        si.start()
        pump(app, 0.2)
        early = si.scanner is not None and not si.scanner._running.is_set()
        si.stop()
        t0 = time.time()
        while si.running and time.time() - t0 < 30:
            pump(app, 0.1)
        pump(app, 0.3)
        res = si.last_result
        ok = (early and not si.running and res is not None and res.stopped_by_user
              and res.tiles_done == 0)
        check('U44', ok, 'Stop %s the dongle opened: stopped %s, tiles %s of %s, %.1f s'
              % ('before' if early else 'AFTER', getattr(res, 'stopped_by_user', None),
                 getattr(res, 'tiles_done', None), getattr(res, 'tiles_total', None), time.time() - t0))
    except Exception as exc:
        check('U44', False, 'error: %s' % exc)
    finally:
        UIFakeRtlSdr.open_delay = 0.
    try:
        cfg.startFreq, cfg.endFreq = 470.0, 700.0
        si.start()
        t0 = time.time()
        while time.time() - t0 < 20 and not (si.scanner is not None and si.scanner._running.is_set()):
            pump(app, 0.05)
        pump(app, 0.5)
        sc = si.scanner
        running = sc is not None and sc._running.is_set()
        t1 = time.time()
        done = S.shutdown_all(15.)
        dt = time.time() - t1
        dev = getattr(getattr(sc, 'sdr_wrapper', None), 'sdr', 'n/a')
        while si.running and time.time() - t1 < 20:
            pump(app, 0.1)
        ok = running and done and sc.stop_requested and sc._stopped.is_set() and dev is None \
            and not si.running
        check('U45', ok, 'window closed during a scan: scan stopped %s, threads ended %s in %.1f s, '
              'dongle closed %s' % (getattr(sc, 'stop_requested', None), done, dt, dev is None))
    except Exception as exc:
        check('U45', False, 'error: %s' % exc)
    finally:
        cfg.startFreq, cfg.endFreq = old


def v2212_checks(app, win, si):
    """U47. V22.12 switched "Own gain per band" on once in old settings; V23.2
    switches it off once instead (off by default again); a later "on" of the
    user stays."""
    try:
        if not _qml_eval(win, 'typeof disableBandGainOnce === "function"'):
            check('U47', False, 'no disableBandGainOnce in main.qml (V23.2 not installed)')
            return
        was_flag = bool(_qml_eval(win, 'defaultsSettings.bandGainOff232'))
        was_on = bool(_qml_eval(win, 'scanConfig.bandGain'))
        _qml_eval(win, 'defaultsSettings.bandGainOff232 = false')
        _qml_eval(win, 'scanConfig.bandGain = true')
        pump(app, 0.1)
        first = bool(_qml_eval(win, 'disableBandGainOnce()'))
        pump(app, 0.1)
        off_after = (not bool(_qml_eval(win, 'scanConfig.bandGain'))
                     and not bool(si.user_scan_config().sampling.band_gain))
        _qml_eval(win, 'scanConfig.bandGain = true')           # the user switches it on
        second = bool(_qml_eval(win, 'disableBandGainOnce()'))
        stays_on = bool(_qml_eval(win, 'scanConfig.bandGain'))
        _qml_eval(win, 'scanConfig.bandGain = %s' % ('true' if was_on else 'false'))
        _qml_eval(win, 'defaultsSettings.bandGainOff232 = %s' % ('true' if was_flag else 'false'))
        pump(app, 0.1)
        ok = first and off_after and not second and stays_on
        check('U47', ok, 'old settings with the switch on: switched off %s (off %s); second call %s, the '
              'user\'s "on" stays %s' % (first, off_after, second, stays_on))
    except Exception as exc:
        check('U47', False, 'error: %s' % exc)


def v229_checks(app, win, si):
    """V22.9. U46: a scan stopped before its first tile leaves no empty entry
    in the list of scans (V22.8: an empty line stayed)."""
    try:
        from wwb_scanner.ui.pyside.graph import LiveSpectrumGraphData
    except ImportError as exc:
        check('U46', False, 'error: %s' % exc)
        return
    if not hasattr(LiveSpectrumGraphData, 'scanEmpty'):
        check('U46', False, 'no LiveSpectrumGraphData.scanEmpty (V22.9 not installed)')
        return
    cfg = si.scanConfig
    old = (cfg.startFreq, cfg.endFreq)
    try:
        controls = find(win, has_method('scannerState(bool)'))
        gr = [o for o in win.findChildren(QtCore.QObject)
              if o.metaObject().indexOfMethod('removeSpectrum(QVariant)') >= 0][0]
        count = 'spectrumGraphs.filter(function(s){ return !!s; }).length'
        n0 = int(_qml_eval(gr, count))
        UIFakeRtlSdr.open_delay = 0. if REAL else 0.8
        cfg.startFreq, cfg.endFreq = 470.0, 520.0
        controls[0].scannerState.emit(True)
        pump(app, 0.2)
        n_run = int(_qml_eval(gr, count))
        controls[0].scannerState.emit(False)
        t0 = time.time()
        while si.running and time.time() - t0 < 30:
            pump(app, 0.1)
        pump(app, 1.8)              # the empty graph goes 1 s after the end of the scan
        n1 = int(_qml_eval(gr, count))
        res = si.last_result
        tiles = getattr(res, 'tiles_done', None)
        ok = n_run == n0 + 1 and (n1 == n0 if not tiles else n1 == n0 + 1)
        check('U46', ok, 'Stop at once: graphs %d -> %d while running -> %d after (tiles %s)'
              % (n0, n_run, n1, tiles))
    except Exception as exc:
        check('U46', False, 'error: %s' % exc)
    finally:
        UIFakeRtlSdr.open_delay = 0.
        cfg.startFreq, cfg.endFreq = old


def v2214_dongle_checks(app, win):
    """V22.14. U48: Device Settings stores the chosen dongle (its serial number
    and index), and of two dongles with one number takes the stored one."""
    dlg = win.findChild(QtCore.QObject, 'deviceConfigPopup')
    if dlg is None or dlg.metaObject().indexOfMethod('storedDevice(QVariant)') < 0:
        check('U48', False, 'Device Settings without storedDevice (V22.14 not installed)')
        return
    keep = None
    try:
        keep = (str(dlg.property('deviceSerial')), float(dlg.property('deviceIndex')))
        pick = ('(function(){ var d = storedDevice([{device_index: 0, device_serial: "A"}, '
                '{device_index: 1, device_serial: "A"}, {device_index: 2, device_serial: "B"}]); '
                'return d ? d.device_index : -1; })()')
        got = []
        for serial, index in (('A', 1), ('A', 5), ('B', 0), ('', 2), ('gone', 1)):
            dlg.setProperty('deviceSerial', serial)
            dlg.setProperty('deviceIndex', float(index))
            got.append(int(_qml_eval(dlg, pick)))
        want = [1, 0, 2, 2, 0]
        orig, gain = dlg.property('device'), float(dlg.property('gain'))
        dlg.setProperty('device', {'device_index': 3, 'device_serial': 'Z', 'gains': [0.0, gain]})
        pump(app, 0.1)
        stored = (str(dlg.property('deviceSerial')), int(dlg.property('deviceIndex')))
        if orig is not None:
            dlg.setProperty('device', orig)
            pump(app, 0.1)
        check('U48', got == want and stored == ('Z', 3),
              'stored dongle picked %s (want %s); a chosen dongle is stored as %r (want Z, 3)'
              % (got, want, stored))
    except Exception as exc:
        check('U48', False, 'error: %s' % exc)
    finally:
        if keep is not None:
            dlg.setProperty('deviceSerial', keep[0])
            dlg.setProperty('deviceIndex', keep[1])


def v23_airspy_checks(app, win, controls, si):
    """V23, stage 7. U56: an Airspy (stand-in for libairspy, no device) is in
    the device list; choosing it shows its gain index and sample rates, the
    RTL-SDR values are kept, a scan from the window runs through the Airspy
    backend, and choosing the dongle again brings its values back."""
    from fake_airspy import FakeAirspyLib
    from wwb_scanner.receivers import airspy
    from wwb_scanner.scanner import sdrwrapper
    from wwb_scanner.ui.pyside import device_config as DC
    dlg = win.findChild(QtCore.QObject, 'deviceConfigPopup')
    rates = win.findChild(QtCore.QObject, 'sampleRateList')
    if dlg is None or rates is None:
        check('U56', False, 'Device Settings without the Airspy (V23 stage 7 not installed)')
        return
    lib = FakeAirspyLib(air=_ui_air())

    class Backend(object):
        def __call__(self, serial_number=None, device_index=None):
            return airspy.AirspyReceiver(serial_number, device_index, lib=lib)

        def get_device_serial_addresses(self):
            return airspy.serial_numbers(lib)

    old = (sdrwrapper.Airspy, DC.airspy_serials)
    cfg = si.scanConfig
    old_range = (cfg.startFreq, cfg.endFreq)
    rtl = (float(si.gain), float(si.sampleRate))
    sdrwrapper.Airspy = Backend()
    DC.airspy_serials = lambda: airspy.serial_numbers(lib)
    try:
        _qml_eval(rates, 'root.open()')
        _qml_eval(rates, 'root.refreshDevices()')
        pump(app, 0.5)
        # evaluated on a child: the ids of the dialog are known inside it
        pick = ('(function(){ for (var i=0;i<device_list.devices.length;i++){'
                ' if (device_list.devices[i].driver === "%s") { root.device = device_list.devices[i];'
                ' root.showDevice(); return true; } } return false; })()')
        found = bool(_qml_eval(rates, pick % 'airspy'))
        pump(app, 0.5)
        shot = os.environ.get('QA_UI_SHOT_AIRSPY')
        if shot:
            win.grabWindow().save(shot)
        air = (float(si.gain), float(si.sampleRate), [float(r) for r in _qml_eval(rates, 'model')],
               bool(rates.property('visible')))
        _qml_eval(rates, 'root.accept()')
        pump(app, 0.3)
        texts = lambda: (str(win.findChild(QtCore.QObject, 'suggestGainLabel').property('text')),
                         str(win.findChild(QtCore.QObject, 'levelUnitTip').property('text')))
        air_texts = texts()
        cfg.startFreq, cfg.endFreq = 470., 482.
        pump(app, 0.2)
        controls[0].scannerState.emit(True)
        t0 = time.time()
        while time.time() - t0 < 60:
            pump(app, 0.1)
            if not si.running and time.time() - t0 > 1:
                break
        result = si.last_result
        scan = (result is not None and result.ok, getattr(result, 'points', None),
                getattr(result, 'error', None))
        _qml_eval(rates, pick % 'rtlsdr')
        pump(app, 0.5)
        back = (float(si.gain), float(si.sampleRate), bool(rates.property('visible')))
        rtl_texts = texts()
        words = (air_texts[0] == 'Gain now: index 10' and '33.8 dB gain' not in air_texts[1]
                 and 'gain index' in air_texts[1]
                 and rtl_texts[0] == 'Gain now: %.1f dB' % rtl[0] and '33.8 dB gain' in rtl_texts[1])
        ok = (found and air == (10., 6000., [3000., 6000.], True) and scan[0]
              and 'airspy_set_freq' in lib.names() and lib.open_handles == 0
              and back == (rtl[0], rtl[1], False) and words)
        check('U56', ok, 'listed %s; Airspy: gain %s, %s kHz, rates %s; scan ok %s, %s points, %s; '
              'dongle again: %s (before %s)' % (found, air[0], air[1], air[2], scan[0], scan[1],
                                                scan[2], back[:2], rtl)
              + '; gain labels %s: %r then %r' % (words, air_texts[0], rtl_texts[0]))
    except Exception as exc:
        check('U56', False, 'error: %r' % exc)
    finally:
        sdrwrapper.Airspy = old[0]
        DC.airspy_serials = old[1]
        cfg.startFreq, cfg.endFreq = old_range
        _qml_eval(rates, 'root.refreshDevices()')
        pump(app, 0.3)


def v2214_window_checks(app, win, si):
    """V22.14, the window. U49: a window function chosen in the list is stored.
    U50: a number typed with a comma is taken; a value set by the program
    replaces an unfinished text. U51: zoom in and back is "not zoomed". U52:
    Bands without a stored country. U53: a file that can not be read leaves no
    empty scan. U54: the list of scans after one of them is deleted. U55: the
    program icon."""
    cfg = si.scanConfig

    def has_prop(o, name):
        return o.metaObject().indexOfProperty(name) >= 0

    def first(pred):
        found = find(win, pred)
        if not found:
            raise RuntimeError('object not found')
        return found[0]

    def key(k):
        for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
            app.sendEvent(win, qt.QtGui.QKeyEvent(kind, k, QtCore.Qt.NoModifier))

    # U49
    try:
        dlg = first(lambda o: o.metaObject().indexOfMethod('commitSettings()') >= 0
                    and has_prop(o, 'windowType'))
        old = cfg.windowType
        cfg.windowType = 'hann'
        _qml_eval(dlg, 'open()')
        pump(app, 0.5)
        combo = first(lambda o: has_prop(o, 'textValue') and has_prop(o, 'currentText'))
        win.requestActivate()
        _qml_eval(combo, 'forceActiveFocus()')
        pump(app, 0.2)
        key(QtCore.Qt.Key_Down)
        pump(app, 0.2)
        shown = str(combo.property('currentText'))
        chosen = str(dlg.property('windowType'))
        _qml_eval(dlg, 'accept()')
        pump(app, 0.5)
        stored = cfg.windowType
        used = si.build_scan_config().sampling.window_type
        check('U49', shown == chosen == stored == used == 'blackmanharris',
              'window chosen in the list: shown %s, dialog %s, stored %s, scan %s' % (shown, chosen, stored, used))
        cfg.windowType = old
    except Exception as exc:
        check('U49', False, 'error: %r' % (exc,))

    # U50
    try:
        old = cfg.startFreq
        box = first(lambda o: has_prop(o, 'floatPrecision') and o.property('name') == 'Start Freq')
        field = [o for o in find(box, lambda o: has_prop(o, 'maximumLength') and has_prop(o, 'text'))][0]
        field.setProperty('text', '470,5')
        _qml_eval(field, 'editingFinished()')
        pump(app, 0.2)
        comma = (cfg.startFreq, str(field.property('text')))
        field.setProperty('text', '5')              # typed, not finished
        cfg.startFreq = 823.0                       # a preset
        pump(app, 0.3)
        preset = str(field.property('text'))
        check('U50', comma == (470.5, '470.500') and preset == '823.000',
              '"470,5" gives %s, field %r; a preset over a typed text shows %r' % (comma[0], comma[1], preset))
        cfg.startFreq = old
        pump(app, 0.2)
    except Exception as exc:
        check('U50', False, 'error: %r' % (exc,))

    # U51
    try:
        scales = find(win, lambda o: has_prop(o, 'isZoomed') and isinstance(o.property('scaleFactor'), float))
        got = []
        for sc in scales:
            _qml_eval(sc, 'zoom(0.9)')
            zoomed = bool(sc.property('isZoomed'))
            for f in ('0.9', '0.9', '1/0.9', '1/0.9', '1/0.9'):
                _qml_eval(sc, 'zoom(%s)' % f)
            got.append((zoomed, bool(sc.property('isZoomed')), float(sc.property('scaleFactor'))))
        pump(app, 0.3)
        check('U51', bool(got) and all(g == (True, False, 1.0) for g in got),
              'zoomed after one step / after back / factor: %s' % got)
    except Exception as exc:
        check('U51', False, 'error: %r' % (exc,))

    # U52
    try:
        bd = first(lambda o: o.metaObject().indexOfMethod('fill()') >= 0 and has_prop(o, 'countries'))
        st = bd.property('settings')
        old = str(st.property('country'))
        got = []
        for code in ('', 'XX', 'DE'):
            st.setProperty('country', code)
            _qml_eval(bd, 'load()')
            pump(app, 0.2)
            now = str(st.property('country'))
            combo = first(lambda o: has_prop(o, 'currentIndex') and o.property('textRole') == 'text'
                          and 'Poland' in str(o.property('displayText') or o.property('currentText'))
                          + str(_qml_eval(o, 'count > 20 ? "Poland" : ""')))
            shown = int(combo.property('currentIndex'))
            got.append((code, now, int(_qml_eval(bd, 'countries[%d].code == settings.country ? 1 : 0' % shown))))
        st.setProperty('country', old)
        _qml_eval(bd, 'load()')
        check('U52', got == [('', 'PL', 1), ('XX', 'PL', 1), ('DE', 'DE', 1)],
              'Bands: stored country -> used, list shows it: %s' % got)
    except Exception as exc:
        check('U52', False, 'error: %r' % (exc,))

    # U53, U54
    try:
        graph = first(lambda o: o.metaObject().indexOfMethod('removeSpectrum(QVariant)') >= 0)
        chart_list = first(lambda o: o.metaObject().indexOfMethod('itemCount()') >= 0)

        def count():
            return int(_qml_eval(chart_list, 'itemCount()'))

        def active():
            return int(_qml_eval(graph, 'activeSpectrum ? activeSpectrum.index : -1'))

        def load(path):
            url = QtCore.QUrl.fromLocalFile(path).toString()
            _qml_eval(graph, 'loadFromFile(%s)' % json.dumps(url))
            pump(app, 0.8)

        def close_errors():
            for o in find(win, lambda o: has_prop(o, 'opened') and has_prop(o, 'standardButtons')):
                if o.property('opened'):
                    _qml_eval(o, 'close()')
            pump(app, 0.3)

        bad = os.path.join(TMP, 'v2214_bad.csv')
        with open(bad, 'w') as f:
            f.write('not;a;scan\n')
        before = (count(), active())
        load(bad)
        after = (count(), active())
        close_errors()
        check('U53', before == after, 'unreadable file: scans/active before %s, after %s' % (before, after))

        added = []
        for n in (1, 2):
            good = os.path.join(TMP, 'v2214_good%d.csv' % n)
            with open(good, 'w') as f:
                f.write(''.join('%.3f,%.1f\n' % (470 + 0.025 * i, -60 - i % 7) for i in range(200)))
            load(good)
            added.append(active())
        n_two = count()
        _qml_eval(graph, 'removeSpectrum(spectrumGraphs[%d])' % added[0])
        pump(app, 0.5)

        def checked():
            # the rows are items of the list view, not QObject children
            todo, out = [chart_list], []
            while todo:
                item = todo.pop()
                todo.extend(item.childItems())
                if has_prop(item, 'itemIndex') and item.property('checked') and item.property('visible'):
                    out.append(int(item.property('itemIndex')))
            return sorted(out)

        _qml_eval(graph, 'setActiveSpectrum(spectrumGraphs[%d])' % added[1])
        pump(app, 0.5)
        got = (n_two - count(), active(), checked())
        _qml_eval(graph, 'removeSpectrum(spectrumGraphs[%d])' % added[1])
        if before[1] >= 0:
            _qml_eval(graph, 'setActiveSpectrum(spectrumGraphs[%d])' % before[1])
        pump(app, 0.5)
        want = (1, added[1], [added[1]])
        check('U54', got == want and count() == before[0],
              'after deleting a scan: removed, active, checked row %s (want %s)' % (got, want))
    except Exception as exc:
        check('U53', False, 'error: %r' % (exc,))

    # U55
    try:
        ok = ui_main.apply_icon(app)
        sizes = sorted(s.width() for s in app.windowIcon().availableSizes())
        check('U55', ok and 16 in sizes and 256 in sizes and not win.icon().isNull(),
              'program icon %s, sizes %s' % (ui_main.ICON_PATH.name, sizes))
    except Exception as exc:
        check('U55', False, 'error: %r' % (exc,))


def v209_checks(app, win, si):
    """V20.9. U33: "Hide dongle's own spurs" and "Hide images of strong
    signals" (off unless switched on) reach the scan settings; U34: the graph
    marks what the spur cleaning hid and what it kept; U35: an image mark
    says whether the image was left in the scan."""
    from wwb_scanner.ui.pyside.graph import SpectrumGraphData
    sw_s = win.findChild(QtCore.QObject, 'cleanSpursSwitch')
    sw_i = win.findChild(QtCore.QObject, 'cleanImagesSwitch')
    if sw_i is None or not hasattr(SpectrumGraphData, 'spur_marks_of'):
        check('U33', False, 'no "Hide images of strong signals" switch (V20.9 not installed)')
        return
    # U33
    try:
        sc = si.scanConfig
        old = (bool(sc.property('cleanSpurs')), bool(sc.property('cleanImages')))
        first = bool(si.build_scan_config().processing.clean_images)
        got = []
        for spurs, images in ((True, True), (False, False), (True, False)):
            _qml_eval(sw_i, 'root.open()')
            pump(app, 0.3)
            sw_s.setProperty('checked', spurs)
            sw_i.setProperty('checked', images)
            pump(app, 0.1)
            _qml_eval(sw_i, 'root.accept()')
            pump(app, 0.3)
            pc = si.build_scan_config().processing
            got.append((spurs, images) == (bool(pc.clean_spurs), bool(pc.clean_images)))
        sc.setProperty('cleanSpurs', old[0])
        sc.setProperty('cleanImages', old[1])
        text = str(sw_s.property('text'))
        check('U33', all(got) and text.startswith('Hide') and not (first and not old[1]),
              'spur switch %r; images hidden at start %s; three settings reach the scan %s' % (text, first, got))
    except Exception as exc:
        check('U33', False, 'error: %s' % exc)
    # U34 / U35
    try:
        rep = win.findChild(QtCore.QObject, 'spurMarkRepeater')
        irep = win.findChild(QtCore.QObject, 'imageMarkRepeater')
        gr = [o for o in win.findChildren(QtCore.QObject) if o.metaObject().indexOfMethod('spurMarkModel()') >= 0][0]
        active = _qml_eval(gr, 'activeSpectrum')
        sg = active.findChild(SpectrumGraphData) if active is not None else None
        if sg is None or sg.spectrum is None:
            sgs = [g for g in win.findChildren(SpectrumGraphData) if g.spectrum is not None]
            sg = sgs[-1] if sgs else None
        if rep is None or sg is None:
            check('U34', False, 'repeater %s, spectrum %s' % (rep is not None, sg is not None))
            return
        sp = sg.spectrum
        keep = (getattr(sp, 'cleanup_info', None), getattr(sp, 'image_marks', None))
        # the known frequencies are those of the RTL-SDR; an earlier step may leave an Airspy scan active
        receiver = getattr(sp, 'receiver_info', None)
        sp.receiver_info = {}
        n_known = len(list(_qml_eval(gr, 'spurFreqs').toVariant()))
        sp.cleanup_info = {'spurs': True, 'spurs_removed': [489.6, 504.0], 'spurs_kept': [[518.4, 32.0]]}
        sp.image_marks = [{'f': 607.4, 'of': 605., 'hidden': False}]
        sg._update_marks()
        pump(app, 0.3)
        is_active = bool(_qml_eval(gr, 'activeSpectrum ? activeSpectrum.spursCleaned : false'))
        # hidden lines are marked only when asked (View > Marks of hidden spurs)
        gr.setProperty('showHiddenSpurs', True)
        pump(app, 0.3)
        n_scan = int(rep.property('count'))
        model = _qml_eval(gr, 'JSON.stringify(spurMarkModel())')
        def texts(start):
            def walk(item):
                for c in item.childItems():
                    yield c
                    for g in walk(c):
                        yield g
            return [str(o.property('text')) for o in walk(win.contentItem())
                    if o.metaObject().indexOfProperty('text') >= 0
                    and str(o.property('text') or '').startswith(start)]
        labels = texts(('on spur grid', 'image'))
        sp.cleanup_info = {'spurs': False}
        sp.image_marks = [{'f': 607.4, 'of': 605., 'hidden': True}]
        sg._update_marks()
        pump(app, 0.3)
        n_raw = int(rep.property('count'))
        labels2 = texts('image')
        if keep[0] is None:
            del sp.cleanup_info
        else:
            sp.cleanup_info = keep[0]
        sp.image_marks = keep[1] or []
        if receiver is None:
            del sp.receiver_info
        else:
            sp.receiver_info = receiver
        sg._update_marks()
        pump(app, 0.2)
        if not is_active:
            check('U34', True, 'INFO: the changed spectrum is not the active one, marks not checked')
            return
        ok = n_scan == 3 and n_raw == n_known and any(t == 'on spur grid +32 dB: kept' for t in labels)
        check('U34', ok, 'cleaned scan: %d marks %s, labels %s; scan without spur cleaning: %d known frequencies'
              % (n_scan, model, [t for t in labels if t.startswith('on spur')], n_raw))
        if irep is not None and int(irep.property('count') or 0) >= 0:
            ok = 'image? of 605.000' in labels and 'image of 605.000 (hidden)' in labels2
            check('U35', ok, 'left in the scan: %s; hidden: %s' % (
                [t for t in labels if t.startswith('image')], labels2))
    except Exception as exc:
        check('U34', False, 'error: %s' % exc)


def v206_checks(app, win, si):
    """U26: Scan settings > Suggest gain sets the gain of Device Settings from
    the gain profile, with and without auto gain, and says why."""
    btn = win.findChild(QtCore.QObject, 'suggestGainButton')
    lbl = win.findChild(QtCore.QObject, 'suggestGainLabel')
    sw = win.findChild(QtCore.QObject, 'autoGainSwitch')
    if btn is None or lbl is None or sw is None:
        check('U26', False, 'button %s, label %s, switch %s' % (btn is not None, lbl is not None, sw is not None))
        return
    old_gain, old_auto = si.gain, sw.property('checked')
    got = []
    try:
        for auto in (True, False):
            sw.setProperty('checked', auto)
            want = si.suggestGain(auto)
            QtCore.QMetaObject.invokeMethod(btn, 'clicked')
            pump(app, 0.3)
            got.append((auto, want[0], si.gain, str(lbl.property('text'))))
        ok = all(w >= 0 and abs(g - w) < 0.05 and t.startswith('Set to') for _, w, g, t in got)
        check('U26', ok, '; '.join('auto %s: suggested %.1f, set %.1f, %r' % (a, w, g, t[:70])
                                   for a, w, g, t in got))
    finally:
        sw.setProperty('checked', old_auto)
        dc = [o for o in win.findChildren(QtCore.QObject) if o.metaObject().indexOfProperty('deviceSerial') >= 0]
        if dc and old_gain is not None:
            dc[0].setProperty('gain', old_gain)
        pump(app, 0.2)


def _save_coverage():
    """os._exit skips coverage's own exit hook: save it here when measured."""
    try:
        import coverage
        cov = coverage.Coverage.current()
        if cov is not None:
            cov.stop()
            cov.save()
    except Exception:
        pass


if __name__ == '__main__':
    code = main()
    _save_coverage()
    os._exit(code)
