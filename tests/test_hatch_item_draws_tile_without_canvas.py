"""15.12.2026: the hatching drew its whole area with a QML Canvas (stroking on the CPU). On the owner's PC
(Windows, Direct3D 11) it froze the window for ~35 s at the first scan after the start (py-spy: the GUI
thread inside QPainter::strokePath; the same build with a flat fill had no pause). HatchPaint repeats one
small tile of lines and uses no Canvas."""
import os

import pytest

from wwb_scanner.ui.pyside.qt import QtCore, QtGui, QtQml, QtQuick, QApplication

QML_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       'wwb_scanner', 'ui', 'pyside', 'qml')


def test_hatch_item_draws_tile_has_lines_on_the_diagonal_only():
    from wwb_scanner.ui.pyside.hatch_item import hatch_tile
    tile = hatch_tile(QtGui.QColor('#c8d0d6'), 10)
    assert (tile.width(), tile.height()) == (10, 10)
    opaque = sum(1 for x in range(10) for y in range(10) if QtGui.QColor.fromRgba(tile.pixel(x, y)).alpha() > 0)
    assert 8 <= opaque <= 45, opaque          # a line or two, not a filled square


def test_hatch_item_draws_tile_the_tone_with_alpha_is_kept():
    from wwb_scanner.ui.pyside.hatch_item import hatch_tile
    tile = hatch_tile(QtGui.QColor.fromRgba(0x60d84040), 8)
    alphas = [QtGui.QColor.fromRgba(tile.pixel(x, y)).alpha() for x in range(8) for y in range(8)]
    assert max(alphas) <= 0x60 + 2 and max(alphas) > 0x20, max(alphas)


def test_hatch_item_draws_tile_in_a_window(tmp_path):
    from wwb_scanner.ui.pyside import main as ui_main
    app = QApplication.instance() or QApplication(['t'])
    ui_main.register_qml_types()
    qml = tmp_path / 'h.qml'
    qml.write_text('import QtQuick 2.12\nimport GraphUtils 1.0\n'
                   'Rectangle { width: 200; height: 120; color: "#000000"\n'
                   '  HatchPaint { anchors.fill: parent; tone: "#ffffff"; gap: 10 } }\n')
    view = QtQuick.QQuickView()
    view.setSource(QtCore.QUrl.fromLocalFile(str(qml)))
    view.show()
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(600, loop.quit)
    loop.exec()
    img = view.grabWindow()
    view.close()
    white = sum(1 for x in range(0, 200, 1) for y in range(0, 120, 1) if QtGui.QColor.fromRgba(img.pixel(x, y)).red() > 100)
    assert 0.05 * 200 * 120 < white < 0.5 * 200 * 120, white


def test_hatch_item_draws_tile_no_canvas_in_hatch_qml():
    src = open(os.path.join(QML_DIR, 'Hatch.qml')).read()
    assert 'Canvas' not in src and 'HatchPaint' in src
