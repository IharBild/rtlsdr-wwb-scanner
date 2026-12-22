# -*- coding: utf-8 -*-
"""Graph speed on this computer (V23.6 item 4): what a QImage layer of the curves would gain over QtCharts.

    python tools/qa_graph_bench.py            about 1 minute, prints a table and writes graph_bench_report.md
    python tools/qa_graph_bench.py --quick    a few seconds (a test of the script)

No dongle needed. The processor does all the drawing here, as in the program (QtCharts paints on the CPU).
Measured, with antialiasing ON (the owner does not turn it off):
  A  QtCharts: three curves (the scan, two references) of N points, a window of the size of the graph; time of one full redraw.
  B  The same curves drawn by QPainter into a QImage (ARGB32 and ARGB32_PM), time of one full redraw.
  C  B, but only the newest 1 % of the live curve added to the finished layer (what a growing scan needs).
Sizes: 1920x1010 and 3840x2020 pixels (4K or 200 % scale). N: 1700 and 15000 points.
"""
from __future__ import print_function

import argparse
import importlib
import os
import platform
import sys
import time

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen' if not os.environ.get('DISPLAY') and platform.system() == 'Linux' else
                      os.environ.get('QT_QPA_PLATFORM', ''))
if not os.environ['QT_QPA_PLATFORM']:
    del os.environ['QT_QPA_PLATFORM']

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

SIZES = ((1920, 1010), (3840, 2020))
POINTS = (1700, 15000)


def _curve(n, seed):
    import numpy as np
    rs = np.random.RandomState(seed)
    x = np.linspace(0., 1., n)
    y = -100. + 6. * rs.randn(n) + 30. * np.exp(-((x - .3) / .02) ** 2) + 25. * np.exp(-((x - .7) / .05) ** 2)
    return x, y


def median_ms(fn, repeats):
    import numpy as np
    t = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        fn()
        t.append((time.perf_counter() - t0) * 1000.)
    return float(np.median(t)), float(np.max(t))


def bench_image(fmt_name, w, h, n, repeats, part=1.0, width=2.0):
    from PySide6.QtGui import QImage, QPainter, QPen, QColor, QPolygonF
    from PySide6.QtCore import QPointF, Qt
    fmt = getattr(QImage.Format, fmt_name)
    img = QImage(w, h, fmt)
    curves = []
    for k in range(3):
        x, y = _curve(n, k)
        lo = 0 if part >= 1.0 else int(n * (1. - part))
        pts = [QPointF(float(a) * w, float(1. - (b + 140.) / 90.) * h) for a, b in zip(x[lo:], y[lo:])]
        curves.append(QPolygonF(pts))

    def draw():
        if part >= 1.0:
            img.fill(QColor(20, 20, 20))
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        for k, poly in enumerate(curves):
            pen = QPen(QColor(80 + 60 * k, 200 - 50 * k, 120 + 40 * k))
            pen.setWidthF(width)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)          # as the curves of the program (SpectrumGraph.qml)
            pen.setJoinStyle(Qt.PenJoinStyle.BevelJoin)
            p.setPen(pen)
            p.drawPolyline(poly)
        p.end()
    return median_ms(draw, repeats)


def bench_charts(w, h, n, repeats):
    """QtCharts, three series, antialiasing on, one full paint of the chart into an image (the CPU paint of the program)."""
    qc = importlib.import_module('PySide6.QtCharts')
    from PySide6.QtGui import QPainter
    from PySide6.QtCore import QPointF
    chart = qc.QChart()
    chart.legend().hide()
    for k in range(3):
        s = qc.QLineSeries()
        x, y = _curve(n, k)
        s.replace([QPointF(float(a), float(b)) for a, b in zip(x, y)])
        chart.addSeries(s)
    chart.createDefaultAxes()
    view = qc.QChartView(chart)
    view.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    view.resize(w, h)
    view.show()
    from PySide6.QtWidgets import QApplication
    QApplication.processEvents()

    def paint():
        view.grab()                           # a full paint of the chart on the CPU
    paint()                                   # the first one builds the geometry
    result = median_ms(paint, repeats)
    view.close()
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--quick', action='store_true')
    ap.add_argument('--out', default=None)
    args = ap.parse_args(argv)
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    sizes = ((640, 360),) if args.quick else SIZES
    points = (300,) if args.quick else POINTS
    repeats = 2 if args.quick else 5
    rows = []
    for (w, h) in sizes:
        for n in points:
            row = {'size': '%dx%d' % (w, h), 'n': n}
            repeats = min(repeats, 2) if n > 5000 else repeats        # one frame of 15000 points takes seconds
            try:
                row['A'] = bench_charts(w, h, n, repeats)
            except Exception as exc:            # QtCharts missing in this installation
                row['A'] = None
                row['A_error'] = '%s: %s' % (type(exc).__name__, exc)
            row['B_argb'] = bench_image('Format_ARGB32', w, h, n, repeats)
            row['B_pm'] = bench_image('Format_ARGB32_Premultiplied', w, h, n, repeats)
            row['B_w1'] = bench_image('Format_ARGB32_Premultiplied', w, h, n, repeats, width=1.0)
            row['C'] = bench_image('Format_ARGB32_Premultiplied', w, h, n, repeats, part=0.01)
            rows.append(row)
            print('%s N=%d  QtCharts %s | QImage ARGB32 %.0f | ARGB32_PM %.0f | PM line 1 px %.0f | +1 %% %.1f ms (median)' % (
                row['size'], n, ('%.0f' % row['A'][0]) if row['A'] else 'n/a', row['B_argb'][0], row['B_pm'][0], row['B_w1'][0], row['C'][0]))
    lines = ['# Graph speed (V23.6 item 4)', '', 'Computer: %s, Python %s, %s' % (platform.platform(), platform.python_version(),
             os.environ.get('QT_QPA_PLATFORM') or 'native'),
             '', 'Median / worst, ms of one full redraw of 3 curves, antialiasing on.', '',
             '| size | points | A QtCharts | B QImage ARGB32, line 2 px | B ARGB32_PM, line 2 px | B ARGB32_PM, line 1 px | C +1 % on the layer |', '|---|---|---|---|---|---|---|']
    for r in rows:
        def cell(v):
            return 'n/a' if not v else '%.0f / %.0f' % v
        lines.append('| %s | %d | %s | %s | %s | %s | %.1f / %.1f |' % (r['size'], r['n'], cell(r['A']), cell(r['B_argb']),
                                                                         cell(r['B_pm']), cell(r['B_w1']), r['C'][0], r['C'][1]))
    for r in rows:
        if r.get('A_error'):
            lines.append('\nQtCharts: %s' % r['A_error'])
            break
    out = args.out or os.path.join(os.getcwd(), 'graph_bench_report.md')
    with open(out, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print('\nОтчёт: %s' % out)
    return rows


if __name__ == '__main__':
    main()
