"""Screenshot of the real window (for UI work): python tools/ui_shot.py out.png [scan.csv]
Run under Xvfb (xvfb-run). Uses the installed/importable wwb_scanner and its QML."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
import qa_ui                                   # portable QML copy + fake dongle
from wwb_scanner.ui.pyside import qt
from wwb_scanner.ui.pyside.qt import QtCore, QtQml, QApplication
from wwb_scanner.ui.pyside import main as ui_main


def main():
    out = sys.argv[1]
    csv = sys.argv[2] if len(sys.argv) > 2 else None
    if hasattr(ui_main, 'apply_window_theme'):
        ui_main.apply_window_theme(None)
    if hasattr(qt, 'menus_in_window'):
        qt.menus_in_window()                # as the program does on macOS
    app = QApplication(sys.argv[:1])
    app.setOrganizationName('rtlsdr-wwb-scanner-shot')
    app.setApplicationName('wwb_scanner')
    ui_main.setup_settings('rtlsdr-wwb-scanner-shot', 'wwb_scanner')    # V22.0: INI in the data folder
    if hasattr(ui_main, 'apply_style'):
        ui_main.apply_style()
    qml_dir = qa_ui.portable_qml_copy()
    engine = QtQml.QQmlApplicationEngine()
    engine.setBaseUrl(str(qml_dir)); engine.addImportPath(str(qml_dir))
    engine.addImportPath(qt.compat_qml_dir(qml_dir))
    ui_main.register_qml_types()
    engine.load(str(qml_dir / 'main.qml'))
    win = engine.rootObjects()[0]
    win.setWidth(int(os.environ.get('SHOT_W', 1600))); win.setHeight(int(os.environ.get('SHOT_H', 900))); win.show()
    if os.environ.get('SHOT_LIGHT'):
        win.setProperty('darkUi', False)
    if os.environ.get('SHOT_SCAN_DIALOG'):
        d = [o for o in win.findChildren(QtCore.QObject) if o.property('title') == 'Scan settings']
        if d:
            QtCore.QMetaObject.invokeMethod(d[0], 'open')
    if os.environ.get('SHOT_SUGGEST_GAIN'):       # V20.6: press Suggest gain in Scan settings
        qa_ui.pump(app, 0.5)
        b = win.findChild(QtCore.QObject, 'suggestGainButton')
        if b is not None:
            QtCore.QMetaObject.invokeMethod(b, 'clicked')
            qa_ui.pump(app, 0.5)
            si = [o for o in win.findChildren(QtCore.QObject) if o.metaObject().indexOfMethod('suggestGain(bool)') >= 0]
            print('suggest gain: scanner gain', si[0].property('gain') if si else None,
                  win.findChild(QtCore.QObject, 'calibrationLabel').property('text')[:40])
    tipn = os.environ.get('SHOT_INFOTIP')        # V20.7.2: show the n-th (i) tip
    if tipn:
        qa_ui.pump(app, 0.5)
        tips = [o for o in win.findChildren(QtCore.QObject) if o.objectName() == 'infoTip']
        if tips:
            tips[int(tipn) % len(tips)].setProperty('visible', True)
        qa_ui.pump(app, 0.5)
    if os.environ.get('SHOT_THEME_DIALOG'):
        d = [o for o in win.findChildren(QtCore.QObject) if o.property('title') == 'Theme']
        if d:
            QtCore.QMetaObject.invokeMethod(d[0], 'open')
    qa_ui.pump(app, 1.0)
    if csv:
        g = qa_ui.find(win, lambda o: o.metaObject().indexOfSignal('loadFromFile(QUrl)') >= 0)
        g[0].loadFromFile.emit(QtCore.QUrl.fromLocalFile(csv))
        qa_ui.pump(app, 3.0)
    marks = os.environ.get('SHOT_MARKS')     # V20.2: JSON {"loss_bands": [...], "image_marks": [...]}
    if marks:
        import json
        from wwb_scanner.ui.pyside.graph import SpectrumGraphData
        m = json.loads(marks)
        for sg in win.findChildren(SpectrumGraphData):
            if sg.spectrum is not None:
                sg.spectrum.loss_bands = m.get('loss_bands', [])
                sg.spectrum.image_marks = m.get('image_marks', [])
                sg.spectrum.unmeasurable_bands = m.get('unmeasurable_bands', [])
                sg._update_marks()
        qa_ui.pump(app, 1.0)
    zoom = os.environ.get('SHOT_ZOOM')       # e.g. "470,800"
    if zoom:
        lo, hi = [float(x) for x in zoom.split(',')]
        objs = win.findChildren(QtCore.QObject)
        ax = [o for o in objs if o.metaObject().indexOfProperty('labelFormat') >= 0
              and 'MHz' in str(o.property('labelFormat'))]
        print('axes', len(ax))
        for a in ax:
            a.setProperty('min', lo); a.setProperty('max', hi)
        qa_ui.pump(app, 1.5)
    if os.environ.get('SHOT_STATUS'):
        import logging
        logging.getLogger('wwb_scanner.status').info(os.environ['SHOT_STATUS'])
        qa_ui.pump(app, 0.5)
    if os.environ.get('SHOT_RECTS'):          # stage 9: geometry of visible items, to compare with the mockup
        import json
        rows = []
        for o in win.findChildren(QtCore.QObject):
            if not (hasattr(o, 'mapToScene') and hasattr(o, 'isVisible') and o.isVisible()):
                continue
            w, h = o.width(), o.height()
            if w < 2 or h < 2:
                continue
            p = o.mapToScene(QtCore.QPointF(0, 0))
            f = o.property('font')
            rows.append([o.metaObject().className().split('_')[0], o.objectName(), round(p.x()), round(p.y()),
                         round(w), round(h), str(o.property('text') or '')[:28],
                         f.pixelSize() if f is not None and f.pixelSize() > 0 else (round(f.pointSizeF() * 96 / 72, 1) if f is not None else None),
                         f.family() if f is not None else None])
        json.dump(rows, open(os.environ['SHOT_RECTS'], 'w'))
    img = win.grabWindow()
    if img.width() == 0:            # software backend under xvfb: grab the screen instead
        qa_ui.pump(app, 1.0)
        img = app.primaryScreen().grabWindow(0, int(win.x()), int(win.y()), int(win.width()), int(win.height()))
    print('saved', out, img.save(out), img.width(), img.height())


if __name__ == '__main__':
    main()
