# -*- coding: utf-8 -*-
"""Graph speed on this computer: how long the program paints the curves (wwb_scanner/ui/pyside/plot_item.py).

    python tools/qa_graph_bench.py            some seconds, prints a table and writes graph_bench_report.md
    python tools/qa_graph_bench.py --quick    a test of the script

No dongle needed. The processor paints, with antialiasing on, as in the program; the time to hand the image to
the graphics card is not included. Sizes: 1920x1010 and 3840x2020 pixels (4K or 200 % scale). A line has about
one point per pixel of the window (1700); 15000 is the most a line can have.
"""
import argparse
import os
import platform
import sys
import time

if platform.system() == 'Linux' and not os.environ.get('DISPLAY'):
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

SIZES = ((1920, 1010, 1.), (3840, 2020, 2.))
POINTS = (1700, 15000)


def _curve(n, seed):
    import numpy as np
    rs = np.random.RandomState(seed)
    x = np.linspace(470., 800., n)
    u = (x - 470.) / 330.
    y = -100. + 6. * rs.randn(n) + 30. * np.exp(-((u - .3) / .02) ** 2) + 25. * np.exp(-((u - .7) / .05) ** 2)
    return x, y


def bench(w, h, ratio, n, repeats):
    """(median, worst) ms of one curve, line 2 px of the window."""
    import numpy as np
    from PySide6.QtGui import QColor
    from wwb_scanner.ui.pyside import plot_item
    x, y = _curve(n, 1)
    t = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        px, py = plot_item.curve_pixels(x, y, (470., 800.), (-130., -40.), w, h)
        plot_item.paint_curve(px, py, w, h, 2. * ratio, QColor('#38bdf8'))
        t.append((time.perf_counter() - t0) * 1000.)
    return float(np.median(t)), float(np.max(t))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--quick', action='store_true')
    ap.add_argument('--out', default=None)
    args = ap.parse_args(argv)
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    lines = ['# Graph speed', '', 'Computer: %s, Python %s' % (platform.platform(), platform.python_version()), '',
             'One curve, antialiasing on, ms.', '', '| size | points | median | worst |', '|---|---|---|---|']
    rows = []
    for w, h, ratio in ((640, 360, 1.),) if args.quick else SIZES:
        for n in (300,) if args.quick else POINTS:
            median, worst = bench(w, h, ratio, n, 2 if args.quick else 15)
            rows.append({'size': '%dx%d' % (w, h), 'n': n, 'median': median, 'worst': worst})
            lines.append('| %dx%d | %d | %.1f | %.1f |' % (w, h, n, median, worst))
            print(lines[-1], flush=True)
    out = args.out or os.path.join(os.getcwd(), 'graph_bench_report.md')
    with open(out, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print('\nОтчёт: %s' % out)
    del app
    return rows


if __name__ == '__main__':
    main()
