"""The curves and the axes of the graph (30.12.2026, instead of Qt Charts).

Qt Charts exists only under GPL v3 or a commercial licence and this program is GPL v2; Qt Graphs, its
successor, is the same. The graph uses only what the free part of Qt offers under GPL v2:

* ``PlotAxis``  - the range of an axis, its ticks and their texts;
* ``PlotSeries`` - one curve: its points are painted into an image as large as the curve on the screen;
* PlotView.qml  - puts the images, the grid and the texts together.

A curve is painted in the thread of the window, and the scene graph gets a finished image from an image
provider: no Python code runs in the render thread of Qt (expert review of 17.12.2026, ARCH-1: such calls
could stop the window for good). Every curve has an image of its own, so a running scan paints only the
curve that grows. Antialiasing is always on (owner, 16.12.2026).

The pieces of a line are painted one by one with square ends: QPainter strokes a polyline of some thousand
points as one outline, which takes tens of times longer. The square ends close the gaps at the corners."""
import itertools
import math

import numpy as np

from wwb_scanner.ui.pyside.qt import QtCore, QtGui, QtQml, QtQuick, Property, Signal, Slot

PROVIDER = 'wwbplot'
MAX_TICKS = 200
# far outside every plot: a gap of a scan is drawn as a line that leaves the plot (graph.GAP_Y)
FAR_PX = 20000.
# new scans take these in turn: (dark window, light window)
SERIES_COLOURS = (('#3fae75', '#2b8fc4'), ('#4a8fb8', '#5f9a2f'), ('#e08a2c', '#c97a12'),
                  ('#8b8fa0', '#6a60c8'), ('#c4644a', '#b5553c'))

_ids = itertools.count(1)
_images = {}            # number of a series -> its image


class PlotImages(QtQuick.QQuickImageProvider):
    """image://wwbplot/<number of the series>/<number of the image>"""

    def __init__(self):
        super().__init__(QtQml.QQmlImageProviderBase.ImageType.Image)

    def requestImage(self, name, size, requested):
        try:
            image = _images.get(int(name.split('/')[0]))
        except ValueError:
            image = None
        if image is None:               # removed a moment ago
            image = QtGui.QImage(1, 1, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(QtCore.Qt.GlobalColor.transparent)
        return image


def ticks(lo, hi, interval, minor=0):
    """``[(value, is_minor)]``: the multiples of ``interval`` in lo ... hi and ``minor`` lines between them."""
    if not (interval > 0 and hi > lo) or not all(map(math.isfinite, (lo, hi, interval))):
        return []
    parts = max(int(minor), 0) + 1
    step = interval / parts
    if (hi - lo) / step > MAX_TICKS:        # the range has changed, the interval not yet
        return []
    first, last = math.ceil(lo / step - 1e-6), math.floor(hi / step + 1e-6)
    return [(i * step, i % parts != 0) for i in range(first, last + 1)]


class PlotAxis(QtCore.QObject):
    """``min`` and ``max`` as QML assigns them; ``setRange`` moves both ends in one change."""
    minChanged = Signal()
    maxChanged = Signal()
    rangeChanged = Signal()
    ticksChanged = Signal()
    formatChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._min, self._max = 0., 1.
        self._interval, self._minor, self._format = 0., 0, '%.0f'

    @Slot(float, float)
    def setRange(self, lo, hi):
        lo, hi = float(lo), float(hi)
        if not (math.isfinite(lo) and math.isfinite(hi)) or hi < lo:
            return
        new_min, new_max = lo != self._min, hi != self._max
        self._min, self._max = lo, hi
        if new_min:
            self.minChanged.emit()
        if new_max:
            self.maxChanged.emit()
        if new_min or new_max:
            self.rangeChanged.emit()
            self.ticksChanged.emit()

    # an end moved past the other one takes it along
    def _g_min(self): return self._min
    def _s_min(self, value): self.setRange(value, value if value > self._max else self._max)
    min = Property(float, _g_min, _s_min, notify=minChanged)

    def _g_max(self): return self._max
    def _s_max(self, value): self.setRange(value if value < self._min else self._min, value)
    max = Property(float, _g_max, _s_max, notify=maxChanged)

    def _g_interval(self): return self._interval
    def _s_interval(self, value):
        if value != self._interval:
            self._interval = float(value)
            self.formatChanged.emit()
            self.ticksChanged.emit()
    tickInterval = Property(float, _g_interval, _s_interval, notify=formatChanged)

    def _g_minor(self): return self._minor
    def _s_minor(self, value):
        if value != self._minor:
            self._minor = int(value)
            self.formatChanged.emit()
            self.ticksChanged.emit()
    minorTickCount = Property(int, _g_minor, _s_minor, notify=formatChanged)

    def _g_format(self): return self._format
    def _s_format(self, value):
        if value != self._format:
            self._format = value
            self.formatChanged.emit()
            self.ticksChanged.emit()
    labelFormat = Property(str, _g_format, _s_format, notify=formatChanged)

    def _text(self, value):
        text = self._format % value
        return text[1:] if text.startswith('-') and not text.strip('-0.') else text      # no "-0"

    def _g_ticks(self):
        return [{'value': v, 'minor': m, 'text': '' if m else self._text(v)}
                for v, m in ticks(self._min, self._max, self._interval, self._minor)]
    ticks = Property('QVariantList', _g_ticks, notify=ticksChanged)


def curve_pixels(x, y, x_range, y_range, width, height):
    """The points in pixels of a plot ``width`` x ``height``: ``(px, py)`` with one point beyond each side of
    the plot. A point without a level stays NaN: no line leads to it."""
    x, y = np.asarray(x, dtype=np.float64), np.asarray(y, dtype=np.float64)
    (x0, x1), (y0, y1) = x_range, y_range
    if x.size < 1 or not (x1 > x0 and y1 > y0 and width > 0 and height > 0):
        return np.zeros(0), np.zeros(0)
    i0 = max(int(np.searchsorted(x, x0)) - 1, 0)
    i1 = min(int(np.searchsorted(x, x1, side='right')) + 1, x.size)
    px = (x[i0:i1] - x0) / (x1 - x0) * width
    py = (y1 - y[i0:i1]) / (y1 - y0) * height
    py = np.where(np.isfinite(py), np.clip(py, -FAR_PX, FAR_PX), np.nan)
    return np.clip(px, -FAR_PX, FAR_PX), py


def paint_curve(px, py, width, height, pen_width, colour):
    """``(image, left, top)``: the curve on a transparent image that is only as large as the part of the
    plot (``width`` x ``height`` pixels) it covers; ``(None, 0, 0)`` when nothing of it is on the plot."""
    ok = np.isfinite(py)
    pieces = np.flatnonzero(ok[:-1] & ok[1:])
    if pieces.size:
        a, b = pieces, pieces + 1
    else:
        a = b = np.flatnonzero(ok)          # a single point is a dot
    if not a.size:
        return None, 0, 0
    edge = int(math.ceil(pen_width)) + 1
    xs, ys = np.concatenate([px[a], px[b]]), np.concatenate([py[a], py[b]])
    left, right = max(int(xs.min()) - edge, 0), min(int(math.ceil(xs.max())) + edge, int(width))
    top, bottom = max(int(ys.min()) - edge, 0), min(int(math.ceil(ys.max())) + edge, int(height))
    if right <= left or bottom <= top:
        return None, 0, 0
    image = QtGui.QImage(right - left, bottom - top, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QtCore.Qt.GlobalColor.transparent)
    line = QtCore.QLineF
    lines = [line(*p) for p in zip((px[a] - left).tolist(), (py[a] - top).tolist(),
                                   (px[b] - left).tolist(), (py[b] - top).tolist())]
    p = QtGui.QPainter(image)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
    p.setPen(QtGui.QPen(colour, pen_width, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.SquareCap))
    if pieces.size:
        p.drawLines(lines)
    else:
        p.drawPoints([ln.p1() for ln in lines])
    p.end()
    return image, left, top


class PlotSeries(QtCore.QObject):
    """One curve. The view (PlotView.qml) tells it the axes and the size of the plot."""
    nameChanged = Signal()
    colorChanged = Signal()
    widthChanged = Signal()
    visibleChanged = Signal()
    countChanged = Signal()
    viewChanged = Signal()
    imageChanged = Signal()
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._id, self._number = next(_ids), 0
        self._name, self._color, self._width, self._visible = '', QtGui.QColor('#808080'), 2., True
        self._x = self._y = np.zeros(0)
        self._axis_x = self._axis_y = None
        self._plot_w = self._plot_h = 0.
        self._ratio = 1.
        self._source, self._rect = '', QtCore.QRectF()
        # several changes in a row (both axes, new points) are painted once
        self._later = QtCore.QTimer(self)
        self._later.setSingleShot(True)
        self._later.setInterval(0)
        self._later.timeout.connect(self.paint_now)
        number = self._id
        self.destroyed.connect(lambda *_: _images.pop(number, None))

    # ------------------------------------------------------------ points

    def replace(self, points):
        """All points at once: a structured array with ``x`` (rising) and ``y``."""
        n = self._x.size
        self._x = np.array(points['x'], dtype=np.float64)
        self._y = np.array(points['y'], dtype=np.float64)
        if self._x.size != n:
            self.countChanged.emit()
        self._later.start()

    def points(self):
        return self._x, self._y

    count = Property(int, lambda self: int(self._x.size), notify=countChanged)

    # -------------------------------------------------------------- look

    def _g_name(self): return self._name
    def _s_name(self, value):
        if value != self._name:
            self._name = value
            self.nameChanged.emit()
    name = Property(str, _g_name, _s_name, notify=nameChanged)

    def _g_color(self): return self._color
    def _s_color(self, value):
        value = QtGui.QColor(value)
        if value != self._color:
            again = value.rgb() != self._color.rgb()        # the opacity is not painted, see ``strength``
            self._color = value
            self.colorChanged.emit()
            if again:
                self._later.start()
    color = Property(QtGui.QColor, _g_color, _s_color, notify=colorChanged)

    # A weak line is painted at full strength and the whole image is made weaker: the pieces of the line
    # overlap at the corners, and there a half transparent colour would be darker.
    strength = Property(float, lambda self: self._color.alphaF(), notify=colorChanged)

    def _g_width(self): return self._width
    def _s_width(self, value):
        if value != self._width:
            self._width = float(value)
            self.widthChanged.emit()
            self._later.start()
    width = Property(float, _g_width, _s_width, notify=widthChanged)

    def _g_visible(self): return self._visible
    def _s_visible(self, value):
        if value != self._visible:
            self._visible = bool(value)
            self.visibleChanged.emit()
            self._later.start()
    visible = Property(bool, _g_visible, _s_visible, notify=visibleChanged)

    # -------------------------------------------------------------- view

    def _set_axis(self, which, axis):
        old = getattr(self, which)
        if axis is old:
            return
        if old is not None:
            old.rangeChanged.disconnect(self._later.start)
        setattr(self, which, axis)
        if axis is not None:
            axis.rangeChanged.connect(self._later.start)
        self.viewChanged.emit()
        self._later.start()

    axisX = Property(QtCore.QObject, lambda self: self._axis_x,
                     lambda self, v: self._set_axis('_axis_x', v), notify=viewChanged)
    axisY = Property(QtCore.QObject, lambda self: self._axis_y,
                     lambda self, v: self._set_axis('_axis_y', v), notify=viewChanged)

    def _set_view(self, which, value):
        if value != getattr(self, which):
            setattr(self, which, float(value))
            self.viewChanged.emit()
            self._later.start()

    plotWidth = Property(float, lambda self: self._plot_w,
                         lambda self, v: self._set_view('_plot_w', v), notify=viewChanged)
    plotHeight = Property(float, lambda self: self._plot_h,
                          lambda self, v: self._set_view('_plot_h', v), notify=viewChanged)
    # pixels of the screen per pixel of the window
    pixelRatio = Property(float, lambda self: self._ratio,
                          lambda self, v: self._set_view('_ratio', v), notify=viewChanged)

    # ------------------------------------------------------------- image

    source = Property(str, lambda self: self._source, notify=imageChanged)
    imageRect = Property(QtCore.QRectF, lambda self: self._rect, notify=imageChanged)

    def _pixels(self, ratio):
        ax, ay = self._axis_x, self._axis_y
        if ax is None or ay is None:
            return np.zeros(0), np.zeros(0)
        return curve_pixels(self._x, self._y, (ax.min, ax.max), (ay.min, ay.max),
                            self._plot_w * ratio, self._plot_h * ratio)

    @Slot()
    def paint_now(self):
        self._later.stop()
        r = self._ratio
        image = None
        if self._visible and self._x.size:
            px, py = self._pixels(r)
            if px.size:
                opaque = QtGui.QColor(self._color.rgb())
                image, left, top = paint_curve(px, py, round(self._plot_w * r), round(self._plot_h * r),
                                               self._width * r, opaque)
        if image is None:
            _images.pop(self._id, None)
            if self._source:
                self._source, self._rect = '', QtCore.QRectF()
                self.imageChanged.emit()
            return
        self._offer_images()
        _images[self._id] = image
        self._number += 1
        self._source = 'image://%s/%d/%d' % (PROVIDER, self._id, self._number)
        self._rect = QtCore.QRectF(left / r, top / r, image.width() / r, image.height() / r)
        self.imageChanged.emit()

    def _offer_images(self):
        engine = QtQml.qmlEngine(self)
        if engine is not None and engine.imageProvider(PROVIDER) is None:
            engine.addImageProvider(PROVIDER, PlotImages())

    @Slot(float, float, result=float)
    def distanceTo(self, x, y):
        """Pixels of the window between a point of the plot and the curve; -1 when it has no curve near."""
        if not self._visible:
            return -1.
        px, py = self._pixels(1.)
        near = 12.
        i0 = max(int(np.searchsorted(px, x - near)) - 1, 0)
        i1 = int(np.searchsorted(px, x + near, side='right')) + 1
        px, py = px[i0:i1], py[i0:i1]
        if px.size < 2:
            return -1.
        ax, ay = px[:-1], py[:-1]
        dx, dy = np.diff(px), np.diff(py)
        length = dx * dx + dy * dy
        with np.errstate(divide='ignore', invalid='ignore'):
            t = np.clip(((x - ax) * dx + (y - ay) * dy) / length, 0., 1.)
        t = np.where(length > 0, t, 0.)
        d = np.hypot(ax + t * dx - x, ay + t * dy - y)
        d = d[np.isfinite(d)]
        return float(d.min()) if d.size else -1.


class PlotColours(QtCore.QObject):
    """The colour of the next new scan."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self._next = 0

    @Slot(bool, result=QtGui.QColor)
    def take(self, dark):
        pair = SERIES_COLOURS[self._next % len(SERIES_COLOURS)]
        self._next += 1
        return QtGui.QColor(pair[0 if dark else 1])


def register_qml_types():
    QtQml.qmlRegisterType(PlotAxis, 'GraphUtils', 1, 0, 'PlotAxis')
    QtQml.qmlRegisterType(PlotSeries, 'GraphUtils', 1, 0, 'PlotSeries')
    QtQml.qmlRegisterType(PlotColours, 'GraphUtils', 1, 0, 'PlotColours')
