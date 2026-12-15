"""Diagonal hatching for the graph without a QML Canvas (15.12.2026).

The Canvas of V23.2 stroked the whole hatched area on the CPU, again at every change of its size. On the
owner's PC (Windows, Direct3D 11) that kept the GUI thread busy for ~35 s at the first scan after the start.
HatchPaint draws ONE small tile of lines once per tone and gap and repeats it over the area, which is a
copy of pixels. Only the look of the plot changes nothing else: no data is touched."""
from wwb_scanner.ui.pyside.qt import QtCore, QtGui, QtQml, QtQuick, Property, Signal

_TILES = {}


def hatch_tile(tone, gap):
    """A ``gap`` x ``gap`` image with the line that runs from the bottom left to the top right. Two more
    pieces of it at the corners, so that the line goes on over the edge of the tile when it is repeated."""
    g = max(2, int(round(gap)))
    key = (tone.rgba(), g)
    tile = _TILES.get(key)
    if tile is None:
        tile = QtGui.QImage(g, g, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
        tile.fill(QtCore.Qt.GlobalColor.transparent)
        p = QtGui.QPainter(tile)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        pen = QtGui.QPen(tone)
        pen.setWidthF(1.0)
        p.setPen(pen)
        for dx in (-g, 0, g):
            p.drawLine(QtCore.QPointF(dx, g), QtCore.QPointF(dx + g, 0))
        p.end()
        if len(_TILES) > 64:
            _TILES.clear()
        _TILES[key] = tile
    return tile


class HatchPaint(QtQuick.QQuickPaintedItem):
    _n_tone = Signal()
    _n_gap = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._tone = QtGui.QColor('#8a919b')
        self._gap = 8.0

    def _g_tone(self): return self._tone
    def _s_tone(self, value):
        value = QtGui.QColor(value)
        if value != self._tone:
            self._tone = value
            self._n_tone.emit()
            self.update()
    tone = Property(QtGui.QColor, _g_tone, _s_tone, notify=_n_tone)

    def _g_gap(self): return self._gap
    def _s_gap(self, value):
        if value != self._gap:
            self._gap = float(value)
            self._n_gap.emit()
            self.update()
    gap = Property(float, _g_gap, _s_gap, notify=_n_gap)

    def paint(self, painter):
        w, h = int(self.width()), int(self.height())
        if w < 1 or h < 1:
            return
        tile = hatch_tile(self._tone, self._gap)
        # the lines start at the bottom of the area, as the Canvas hatching did
        painter.drawTiledPixmap(QtCore.QRect(0, 0, w, h), QtGui.QPixmap.fromImage(tile),
                                QtCore.QPoint(0, -(h % tile.height())))


def register_qml_types():
    QtQml.qmlRegisterType(HatchPaint, 'GraphUtils', 1, 0, 'HatchPaint')
