import time
import logging
logger = logging.getLogger(__name__)
from wwb_scanner.utils import atomic
from wwb_scanner import events
import os
import sys
import threading

import numpy as np

from wwb_scanner.ui.pyside.qt import QtCore, QtQml, QtQuick, QtGui, Signal, Property, Slot, load_charts
QtCharts = load_charts()     # chart types loaded before QML uses them


from wwb_scanner.file_handlers import BaseImporter
from wwb_scanner.ui.pyside.utils import IntervalTimer, is_pathlike

# V22.15: a file larger than this is read in a thread of its own, the window
# stays usable meanwhile (a full 0.5-1766 MHz scan is ~2 MB as CSV)
BACKGROUND_IMPORT_BYTES = 4 * 1024 * 1024


class _Warnings(logging.Handler):
    """V22.15: the warnings of this thread while a file is written or read, so
    that the confirmation which follows does not replace them in the status
    line of the window."""
    def __init__(self):
        super().__init__(logging.WARNING)
        self.texts = []
        self._thread = threading.get_ident()

    def emit(self, record):
        if record.thread == self._thread and record.levelno < logging.ERROR:
            self.texts.append(record.getMessage())

    def __enter__(self):
        logging.getLogger('wwb_scanner').addHandler(self)
        return self

    def __exit__(self, *exc):
        logging.getLogger('wwb_scanner').removeHandler(self)
        return False


def _report_done(text, warnings):
    """One line for the window: warnings first (then in their colour)."""
    log = logging.getLogger('wwb_scanner.status')
    if warnings:
        log.warning('%s | %s', ' | '.join(warnings), text)
    else:
        log.info('%s', text)


def _log_import_error(filename, exc):
    name = os.path.basename(filename)
    reason = str(exc)
    if reason.startswith(name + ':'):       # V22.15: the importers name the file too
        reason = reason[len(name) + 1:].strip()
    logger.error('Could not open %s: %s', name, reason,
                 exc_info=exc if not isinstance(exc, (ValueError, OSError)) else None)


class ScanFileLoader(QtCore.QObject):
    """V22.15: reads large scan files in the background. The graph of the scan
    is made only when the file has been read (QML: ``finished``), so a file
    that fails leaves nothing in the list of scans."""
    _done = Signal(int)
    finished = Signal(int, bool)        # token, the file was read
    _n_busy = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._results = {}
        self._pending = {}
        self._last = 0
        self._done.connect(self._on_done, QtCore.Qt.QueuedConnection)

    def _g_busy(self): return bool(self._pending)
    busy = Property(bool, _g_busy, notify=_n_busy)

    @Slot(QtCore.QUrl, result=int)
    def start(self, uri):
        """A token (> 0) when the file is read in the background, 0 when it
        is small (or can not be examined) and is to be read at once."""
        filename = uri.toLocalFile()
        try:
            size = os.path.getsize(filename)
        except OSError:
            return 0
        if size <= BACKGROUND_IMPORT_BYTES:
            return 0
        self._last += 1
        token = self._last
        self._pending[token] = filename
        self._n_busy.emit()
        logging.getLogger('wwb_scanner.status').info(
            'Opening %s (%.0f MB)...', os.path.basename(filename), size / float(1 << 20))
        # daemon: closing the window does not wait for a file being read
        threading.Thread(target=self._read, args=(token, filename), daemon=True,
                         name='wwb-import').start()
        return token

    def _read(self, token, filename):
        with _Warnings() as warnings:
            try:
                result = (BaseImporter.import_file(filename), None)
            except Exception as exc:
                result = (None, exc)
        self._results[token] = result + (warnings.texts,)
        try:
            self._done.emit(token)
        except RuntimeError:        # the window is gone
            pass

    def _on_done(self, token):
        filename = self._pending.pop(token)
        self._n_busy.emit()
        spectrum, exc, warnings = self._results[token]
        if exc is not None:
            del self._results[token]
            _log_import_error(filename, exc)
            self.finished.emit(token, False)
            return
        self.finished.emit(token, True)
        self._results.pop(token, None)
        _report_done('Opened %s' % os.path.basename(filename), warnings)

    def take(self, token):
        """The scan of ``token``, once; None when there is none."""
        result = self._results.pop(token, None)
        return result[0] if result else None


GRAPH_DTYPE = np.dtype([
    ('x', np.float64),
    ('y', np.float64),
])

class GraphTableModel(QtCore.QAbstractTableModel):
    def __init__(self, *args):
        self._data = np.zeros((2,0), dtype=np.float64)
        super().__init__(*args)
    def columnCount(self, parent):
        return self._data.shape[1]
    def rowCount(self, parent):
        return self._data.shape[0]
    def flags(self, index):
        return QtCore.Qt.ItemFlags.ItemIsEnabled
    def data(self, index, role):
        if role == QtCore.Qt.DisplayRole or role == QtCore.Qt.EditRole:
            return float(self._data[index.row(), index.column()])
        return None     # V22.9 (audit AUD-27): QtCore.QVariant is gone in PySide6 6.12
    def _reshape_data(self, d_arr):
        """Grow the table at its end (a live scan adds points at the top)."""
        new_shape = (2, d_arr.size)
        cur_shape = self._data.shape
        start_col = cur_shape[-1]
        end_col = new_shape[-1] - 1
        if end_col < start_col:
            return
        self.beginInsertColumns(QtCore.QModelIndex(), start_col, end_col)
        data = np.zeros(new_shape, dtype=np.float64)
        data[:,:start_col] = self._data[:,:]
        data[0,start_col:] = d_arr['x'][start_col:]
        data[1,start_col:] = d_arr['y'][start_col:]
        self._data = data
        self.endInsertColumns()

    bulk_series = None   # chart series fed by this model (set by SpectrumGraphData)

    def _rebuild(self, d_arr):
        series = self.bulk_series
        if series is None:
            return self._rebuild_columns(d_arr)
        # The chart redraws after every point it is told about: 14 000 points
        # took 18 s. Keep the series quiet while the mapper refills it, then
        # tell the chart once that all points changed.
        try:
            series.blockSignals(True)
        except RuntimeError:          # series already deleted by QML
            self.bulk_series = None
            return self._rebuild_columns(d_arr)
        try:
            self._rebuild_columns(d_arr)
        finally:
            try:
                series.blockSignals(False)
                QtCore.QMetaObject.invokeMethod(series, 'pointsReplaced')
            except RuntimeError:
                self.bulk_series = None

    def _rebuild_columns(self, d_arr):
        """Replace the whole table: remove every column, then insert the
        new ones. Telling the chart "points 0..N changed" one by one makes
        it redraw after each point, which freezes the program for a very
        long time on a full-range scan (70 000 points)."""
        n_cur = self._data.shape[-1]
        if n_cur:
            self.beginRemoveColumns(QtCore.QModelIndex(), 0, n_cur - 1)
            self._data = np.zeros((2, 0), dtype=np.float64)
            self.endRemoveColumns()
        n_new = d_arr.size
        if n_new:
            data = np.zeros((2, n_new), dtype=np.float64)
            data[0] = d_arr['x']
            data[1] = d_arr['y']
            self.beginInsertColumns(QtCore.QModelIndex(), 0, n_new - 1)
            self._data = data
            self.endInsertColumns()

    def set_from_graph_dtype(self, d_arr):
        if d_arr.size < self._data.shape[-1]:
            self._rebuild(d_arr)
            return
        if d_arr.size > self._data.shape[-1]:
            self._reshape_data(d_arr)
        data = self._data
        changed = np.flatnonzero((data[0] != d_arr['x']) | (data[1] != d_arr['y']))
        if not changed.size:
            return
        if changed[-1] - changed[0] > REBUILD_THRESHOLD:
            self._rebuild(d_arr)
            return
        data[0] = d_arr['x']
        data[1] = d_arr['y']
        tl = self.index(0, int(changed[0]))
        br = self.index(data.shape[0]-1, int(changed[-1]))
        self.dataChanged.emit(tl, br)

# If more columns than this changed in one go, rebuild the model instead
REBUILD_THRESHOLD = 2000

# The chart redraws once per point it is given, so its cost grows with the
# square of the number of points. A full-range scan has 70 000 points and
# froze the window. Above this many points the chart gets one point per
# small group (the strongest one, so narrow peaks stay visible); the scan
# data and the saved CSV always keep every point.
MAX_GRAPH_POINTS = 15000
VIEW_MIN_POINTS = 800      # fewest points per line, however narrow the plot
VIEW_MARGIN = .25          # drawn beyond the shown range on each side (a small pan needs no redraw)

def group_size_for(num_points):
    """Points per chart point for a scan of ``num_points`` points. It is
    worked out once from the planned scan size, so it does not change
    while the scan is running (a change would rebuild the whole chart).
    V22.13 (external audit AUD-26): a fraction, not a whole number - 15 001
    points gave 2 and only 7 501 chart points; now 15 000."""
    n = float(num_points)
    return 1 if n <= MAX_GRAPH_POINTS else n / MAX_GRAPH_POINTS

def tile_peak_gain(sample_data, value, reach=0.02):
    """V23.6 (expert review DSP-2): (highest single-tile reading in dBFS/Hz, dB it stands above the
    averaged point) for the point nearest to ``value`` MHz, or None when there is no point within
    ``reach`` MHz or no data. The scan itself is not touched."""
    if sample_data is None:
        return None
    try:
        f = np.asarray(sample_data.data['frequency'], dtype=np.float64)
        if not f.size:
            return None
        ix = int(np.argmin(np.abs(f - value)))
        if abs(f[ix] - value) > reach:
            return None
        peak = float(sample_data.peak_dbFS()[ix])
        mean = float(sample_data.data['dbFS'][ix])
    except Exception:
        return None
    if not (np.isfinite(peak) and np.isfinite(mean)):
        return None
    return peak, max(0., peak - mean)


def peak_near(xy_data, value, reach):
    """Index of the highest point within ``reach`` of ``value``; the nearest
    point when there is none (or ``reach`` is 0); None for an empty scan.

    A screen pixel holds several points of a wide scan: the nearest one under
    the mouse was often the noise beside the carrier that is drawn there.
    """
    x = xy_data['x']
    if not x.size:
        return None
    lo, hi = np.searchsorted(x, value - reach), np.searchsorted(x, value + reach, side='right')
    if reach > 0 and hi > lo and np.isfinite(xy_data['y'][lo:hi]).any():
        return int(lo + np.nanargmax(xy_data['y'][lo:hi]))
    ix = min(int(np.searchsorted(x, value)), x.size - 1)
    if ix > 0 and value - x[ix - 1] < x[ix] - value:
        ix -= 1
    return ix


PEAK_OVER_FLOOR_DB = 3.0       # a peak must stand this far above the floor of the scan
PEAK_MIN_SEP_MHZ = 0.2


def floor_of(y):
    """The floor of a scan as the table of peaks reads it: the median level; None without a finite point."""
    y = np.asarray(y, dtype=float)
    y = y[np.isfinite(y)]
    return float(np.median(y)) if y.size else None


def find_peaks(x, y, count=10, min_sep=PEAK_MIN_SEP_MHZ, over_floor=PEAK_OVER_FLOOR_DB):
    """The strongest points of a scan, strongest first: ``[(f_mhz, level)]``. A point counts when it is
    ``over_floor`` dB above the median and the strongest within ``min_sep`` MHz; the shoulder of a carrier is not
    a second peak. The scan is not changed."""
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    floor = floor_of(y)
    if floor is None or not x.size:
        return []
    ok = np.isfinite(y) & (y >= floor + over_floor)
    cand = np.flatnonzero(ok)
    cand = cand[np.argsort(-y[cand], kind='stable')]
    alive = ok.copy()
    out = []
    for i in cand:
        if len(out) >= count:
            break
        if not alive[i]:
            continue
        out.append((float(x[i]), float(y[i])))
        lo = np.searchsorted(x, x[i] - min_sep)
        hi = np.searchsorted(x, x[i] + min_sep, side='right')
        alive[lo:hi] = False
    return out


def next_peak(x, y, f, direction, min_sep=PEAK_MIN_SEP_MHZ, over_floor=PEAK_OVER_FLOOR_DB):
    """The nearest peak (see ``find_peaks``) above (+1) or below (-1) ``f``; None when there is none."""
    peaks = find_peaks(x, y, count=len(x), min_sep=min_sep, over_floor=over_floor)
    if direction > 0:
        ahead = [p for p in peaks if p[0] > f + min_sep / 2]
        return min(ahead, key=lambda p: p[0]) if ahead else None
    behind = [p for p in peaks if p[0] < f - min_sep / 2]
    return max(behind, key=lambda p: p[0]) if behind else None


def peaks_csv(peaks, floor):
    """The table of peaks as text for the clipboard: ';' between the columns, '.' in the numbers."""
    lines = ['f_MHz;level_dBFS_Hz;over_floor_dB']
    for f, level in peaks:
        lines.append('%.3f;%.1f;%.1f' % (f, level, level - floor))
    return '\n'.join(lines) + '\n'


def step_point(x, f, direction, min_step):
    """Index of the point the keyboard cursor moves to from ``f``: ``direction`` (+1/-1) by ``min_step`` MHz (one
    pixel of the graph) but never by less than one point; None for an empty scan."""
    x = np.asarray(x, dtype=float)
    if not x.size:
        return None
    here = min(int(np.searchsorted(x, f)), x.size - 1)
    if here > 0 and f - x[here - 1] < x[here] - f:
        here -= 1
    there = min(int(np.searchsorted(x, f + direction * min_step)), x.size - 1)
    there = max(there, here + 1) if direction > 0 else min(there, here - 1)
    return int(min(max(there, 0), x.size - 1))


def marker_delta(a, b):
    """``(df_mhz, dlevel_db)`` from marker ``a`` to marker ``b``, each ``(f_mhz, level)``."""
    return (b[0] - a[0], b[1] - a[1])


def decimate_max(d_arr, k=None):
    """One chart point per group of ``k`` points (the strongest one); point
    i is in group floor(i / k), so the groups of the first points do not
    change while the scan grows."""
    n = d_arr.size
    if k is None:
        k = group_size_for(n)
    if k <= 1 or n < 2:
        return d_arr
    g = np.floor(np.arange(n, dtype=np.float64) / float(k)).astype(np.int64)
    starts = np.flatnonzero(np.r_[True, g[1:] != g[:-1]])
    if starts.size == n:
        return d_arr
    # 17.12.2026 (expert review GFX-6): one pass of maximum instead of a sort of every point
    # (12-13 ms against 0.5 ms for a full scan, on every update). The same points as the sort:
    # the strongest of a group, the first of equal ones; an empty (NaN) point never wins over a
    # measured one, a group of only NaN gives its first point.
    y = np.asarray(d_arr['y'], dtype=np.float64)
    y = np.where(np.isnan(y), -np.inf, y)
    best = np.maximum.reduceat(y, starts)
    at = np.arange(n, dtype=np.int64)
    first = np.minimum.reduceat(np.where(y == np.repeat(best, np.diff(np.r_[starts, n])), at, n), starts)
    return d_arr[first]

GAP_Y = -300.     # below any axis: the line drops out of the plot in a gap

def gap_limit(step_mhz, k):
    """V22.13 (external audit AUD-25): the spacing of chart points that is a
    hole: more than a group of ``k`` points can leave between two strongest
    points (2k steps) - one missing tile (0.775 MHz) now counts."""
    if not step_mhz or step_mhz <= 0:
        return None
    return (2. * max(float(k or 1), 1.) + 2.) * float(step_mhz)

def with_gaps(pts, min_gap=None):
    """V18: a scan of several ranges has holes between them. A line chart
    would join the ends with a straight line (a "measurement" where there
    was none); two points far below the plot make the hole visible.
    ``min_gap`` (MHz, V22.13): a smaller hole that also counts."""
    x = pts['x']
    if x.size < 3:
        return pts
    d = np.diff(x)
    med = float(np.median(d))
    limit = max(1.0, 20 * med)
    if min_gap is not None and 0 < min_gap < limit:
        limit = min_gap
    big = np.flatnonzero(d > limit)
    if not big.size:
        return pts
    ins = np.zeros(2 * big.size, dtype=pts.dtype)
    ins['x'][0::2] = x[big] + med
    ins['x'][1::2] = x[big + 1] - med
    ins['y'] = GAP_Y
    return np.insert(pts, np.repeat(big + 1, 2), ins)

# "khz" = Shure WWB style CSV, None = old MHz CSV
CSV_FREQUENCY_FORMAT = 'khz'

class SpectrumGraphData(QtQuick.QQuickItem):
    _n_model = Signal()
    _n_name = Signal()
    _n_min_value = Signal()
    _n_max_value = Signal()
    _n_spectrum = Signal()
    _n_color = Signal()
    _n_graphVisible = Signal()
    _n_marks = Signal()
    def __init__(self, *args):
        self.xy_data = np.zeros(0, dtype=GRAPH_DTYPE)
        self._loss_bands = []
        self._image_marks = []
        self._product_marks = []      # V21.2: products of the dongle (second-gain check)
        self._unmeasurable = []
        self._spur_marks = []
        self._intermittent = []       # V23.6 item 3: [{'f': MHz, 'db': peak over the average}]
        self._spurs_cleaned = False
        self._marks_failed = False    # an error of _update_marks is logged once
        self._min_value = QtCore.QPointF(0., 0.)
        self._max_value = QtCore.QPointF(0., 0.)
        self._model = None
        self._spectrum = None
        self._name = None
        self._color = None
        self._graphVisible = True
        self._decim_k = None
        self._decim_span = None        # V22.13: MHz of the planned scan
        self._decim_checked = False
        self._view_px = 0              # width of the plot in logical pixels, 0 = not known yet
        self._view_lo = 0.             # shown range (MHz); lo >= hi = the whole scan
        self._view_hi = 0.
        self._series = None
        self._mapper = None
        self._mapper_detached = False
        super().__init__(*args)

    def _g_model(self): return self._model
    def _s_model(self, value):
        self._model = value
        if value is not None:
            value.bulk_series = self._series
        self._n_model.emit()
        self._on_model_changed()
    model = Property(QtCore.QObject, _g_model, _s_model, notify=_n_model)

    def _replace_series(self, pts):
        """All points to the chart in one call. The model mapper is
        disconnected the first time (it would add the points again, one by
        one through Python)."""
        series = self._series
        if series is None or not hasattr(series, 'replace'):
            return False
        try:
            if not self._mapper_detached:
                mapper = self._mapper
                if mapper is not None:
                    mapper.setProperty('model', None)
                self._mapper_detached = True
            P = QtCore.QPointF
            series.replace([P(x, y) for x, y in zip(pts['x'].tolist(), pts['y'].tolist())])
            return True
        except (RuntimeError, TypeError) as exc:
            logger.warning('direct chart update failed (%s), using the model', exc)
            self._series = None
            return False

    _n_mapper = Signal()
    def _g_mapper(self): return self._mapper
    def _s_mapper(self, value):
        self._mapper = value
        self._n_mapper.emit()
    mapper = Property(QtCore.QObject, _g_mapper, _s_mapper, notify=_n_mapper)

    _n_series = Signal()
    def _g_series(self): return self._series
    def _s_series(self, value):
        self._series = value
        if self._model is not None:
            self._model.bulk_series = value
        self._n_series.emit()
    series = Property(QtCore.QObject, _g_series, _s_series, notify=_n_series)

    def _g_name(self):
        name = self._name
        if name is not None:
            is_p, p = is_pathlike(name)
            if is_p:
                return p.name
        return name
    def _s_name(self, value):
        if value == self._name:
            return
        self._name = value
        self._n_name.emit()
        self._rename_spectrum(value)
    name = Property(str, _g_name, _s_name, notify=_n_name)

    def _rename_spectrum(self, value):
        """V21.1 (audit C3): Rename changed the name in the list only. The
        scan itself, its entry in the history (scan_index.json) and so the
        "Receiver;" line of a WSM export kept the old name."""
        sp = getattr(self, '_spectrum', None)
        if sp is None or not value or getattr(sp, 'name', None) == value:
            return
        try:
            sp.name = value
            eid = getattr(sp, 'eid', None)
            if eid is not None:
                from wwb_scanner.utils.dbstore import db_store
                db_store.update_scan(eid, name=value)
        except Exception:
            logger.exception('rename of the scan')

    def _g_color(self): return self._color
    def _s_color(self, value):
        if value == self._color:
            return
        self._color = value
        self._n_color.emit()
        if self.spectrum is not None:
            rgba = value.getRgbF()
            if rgba != self.spectrum.color:
                self.spectrum.color.from_list(rgba)
                # like a new name: a session is saved from the history, so the colour has to be there
                eid = getattr(self.spectrum, 'eid', None)
                if eid is not None:
                    try:
                        from wwb_scanner.utils.dbstore import db_store
                        db_store.update_scan(eid, color=self.spectrum.color)
                    except Exception:
                        logger.exception('colour of the scan')
    color = Property(QtGui.QColor, _g_color, _s_color, notify=_n_color)

    def _g_graphVisible(self): return self._graphVisible
    def _s_graphVisible(self, value):
        if value == self._graphVisible:
            return
        self._graphVisible = value
        self._n_graphVisible.emit()
    graphVisible = Property(bool, _g_graphVisible, _s_graphVisible, notify=_n_graphVisible)

    def _g_min_value(self): return self._min_value
    def _s_min_value(self, value):
        self._min_value = value
        self._n_min_value.emit()
    minValue = Property(QtCore.QPointF, _g_min_value, _s_min_value, notify=_n_min_value)

    def _g_max_value(self): return self._max_value
    def _s_max_value(self, value):
        self._max_value = value
        self._n_max_value.emit()
    maxValue = Property(QtCore.QPointF, _g_max_value, _s_max_value, notify=_n_max_value)

    def _g_spectrum(self): return self._spectrum
    def _s_spectrum(self, value):
        if value == self._spectrum:
            return
        self._spectrum = value
        self._n_spectrum.emit()
        if value is not None:
            if self.name is None:
                self.name = value.name
            else:
                value.name = self.name
            if value.color != value.DEFAULT_COLOR:
                self.color = QtGui.QColor.fromRgbF(*value.color.to_list())
        self.update_spectrum_data()
    spectrum = Property(object, _g_spectrum, _s_spectrum, notify=_n_spectrum)

    # V20.2: bands where a strong signal took sensitivity away, and removed
    # images of strong signals (drawn on the graph, not in the data)
    def _g_loss_bands(self): return self._loss_bands
    lossBands = Property('QVariantList', _g_loss_bands, notify=_n_marks)
    def _g_image_marks(self): return self._image_marks
    imageMarks = Property('QVariantList', _g_image_marks, notify=_n_marks)
    def _g_product_marks(self): return self._product_marks
    productMarks = Property('QVariantList', _g_product_marks, notify=_n_marks)
    def _g_unmeasurable(self): return self._unmeasurable
    unmeasurableBands = Property('QVariantList', _g_unmeasurable, notify=_n_marks)
    # V23.6 item 3 (decision of 15.12.2026): where one tile read the signal louder than the average of the tiles
    def _g_intermittent(self): return self._intermittent
    intermittentMarks = Property('QVariantList', _g_intermittent, notify=_n_marks)
    @staticmethod
    def intermittent_marks_of(spectrum, min_db=3.0, merge_mhz=0.075, most=600):
        """[{'f': MHz, 'db': dB}] one mark for the points of a signal that lie within ``merge_mhz`` of each other
        (f of the point with the largest gap, db that gap); at most ``most`` of them, the strongest, in order of
        frequency. Drawn only: nothing in the data changes (scan_objects/peak.py)."""
        try:
            from wwb_scanner.scan_objects.peak import intermittent
            found = intermittent(spectrum, min_db)
        except (TypeError, ValueError, AttributeError, IndexError):
            return []
        groups = []
        for fr, gap in found:
            if groups and fr - groups[-1][-1][0] <= merge_mhz + 1e-9:
                groups[-1].append((fr, gap))
            else:
                groups.append([(fr, gap)])
        out = []
        for g in groups:
            fr, gap = max(g, key=lambda e: e[1])
            out.append({'f': fr, 'db': round(gap, 1)})
        if len(out) > most:
            out = sorted(out, key=lambda m: -m['db'])[:most]
        return sorted(out, key=lambda m: m['f'])
    # V20.9: own spurs hidden in this scan and strong narrow carriers on the
    # spur grid that were kept: [{'f': MHz, 'db': dB over the floor, 'kept': bool}]
    def _g_spur_marks(self): return self._spur_marks
    spurMarks = Property('QVariantList', _g_spur_marks, notify=_n_marks)
    # true when the spur cleaning ran on this scan (then spurMarks is the
    # whole truth; otherwise the graph draws the known spur frequencies)
    def _g_spurs_cleaned(self): return self._spurs_cleaned
    spursCleaned = Property(bool, _g_spurs_cleaned, notify=_n_marks)
    @staticmethod
    def spur_marks_of(spectrum):
        info = getattr(spectrum, 'cleanup_info', None) if spectrum is not None else None
        if not isinstance(info, dict) or not (info.get('spurs') or info.get('own_lines')
                                          or info.get('own_lines_hidden')):
            return []
        out = []
        try:
            for fr in info.get('own_lines_hidden') or []:
                out.append({'f': float(fr), 'db': 0., 'kept': False})
            # V23: lines on the receiver's own grid (Airspy), left in the data
            for item in info.get('own_lines') or []:
                mark = {'f': float(item[0]), 'db': float(item[1]), 'kept': True}
                if len(item) > 2:
                    mark['louder'] = float(item[2])     # dB over the calibration: pickup
                out.append(mark)
            for fr in info.get('spurs_removed') or []:
                out.append({'f': float(fr), 'db': 0., 'kept': False})
            for item in info.get('spurs_kept') or []:
                out.append({'f': float(item[0]), 'db': float(item[1]), 'kept': True})
            # V22.10: lines of the comb of the own kit, marked like the spurs;
            # V22.14: the own lines below 31 MHz too
            for key in ('comb', 'hf'):
                extra = info.get(key) or {}
                for fr in extra.get('hidden') or []:
                    out.append({'f': float(fr), 'db': 0., 'kept': False})
                for item in extra.get('kept') or []:
                    out.append({'f': float(item[0]), 'db': float(item[1]), 'kept': True})
        except (TypeError, ValueError, IndexError, AttributeError):
            return []
        return sorted(out, key=lambda m: m['f'])
    def _update_marks(self):
        sp = self.spectrum
        lb = list(getattr(sp, 'loss_bands', None) or []) if sp is not None else []
        um = list(getattr(sp, 'unmeasurable_bands', None) or []) if sp is not None else []
        im = list(getattr(sp, 'image_marks', None) or []) if sp is not None else []
        pm = list(getattr(sp, 'product_marks', None) or []) if sp is not None else []
        sm = self.spur_marks_of(sp)
        it = self.intermittent_marks_of(sp) if sp is not None else []
        info = getattr(sp, 'cleanup_info', None) if sp is not None else None
        cleaned = bool(isinstance(info, dict) and info.get('spurs'))
        # V23: the known frequencies of the graph are those of the RTL-SDR
        other = getattr(sp, 'receiver_info', {}).get('device_key', 'rtlsdr') != 'rtlsdr'
        cleaned = cleaned or other
        if lb != self._loss_bands or im != self._image_marks or um != self._unmeasurable \
                or sm != self._spur_marks or cleaned != self._spurs_cleaned or pm != self._product_marks \
                or it != self._intermittent:
            self._intermittent = it
            self._loss_bands, self._image_marks, self._unmeasurable = lb, im, um
            self._product_marks = pm
            self._spur_marks, self._spurs_cleaned = sm, cleaned
            self._n_marks.emit()

    def _on_model_changed(self):
        self._set_series_from_data()

    @Slot('QVariantList', result='QVariantList')
    def narrow_candidates(self, marks):
        """V23.6: the frequencies the narrow check reads again (scanner/recheck.py): the markers ``marks``
        ([{f, y}]), then spurs the clean scan hid or kept, then weak narrow peaks."""
        spectrum = self.spectrum
        if spectrum is None:
            return []
        from wwb_scanner.scanner.recheck import candidates
        with spectrum.data_update_lock:
            return candidates(spectrum, marks=[float(m['f']) for m in marks or []])

    @Slot(float, float, result=QtCore.QPointF)
    def get_peak_near(self, value, reach):
        """The point the cursor reads: the highest one within ``reach`` MHz."""
        xy_data = self.xy_data
        ix = peak_near(xy_data, value, reach)
        if ix is None:
            return QtCore.QPointF(-1, -1)
        return QtCore.QPointF(xy_data['x'][ix], xy_data['y'][ix])

    @Slot(float, result=bool)
    def measured_at(self, value):
        """True where the scan has a point at ``value`` MHz: within one and a half of its usual spacing."""
        x = self.xy_data['x']
        if not x.size:
            return False
        step = float(np.median(np.diff(x))) if x.size > 1 else 0.025
        return bool(np.abs(x - value).min() <= 1.5 * step)

    @Slot(float, result=QtCore.QPointF)
    def tile_peak_gain(self, value):
        """x: the highest single-tile reading (dBFS/Hz), y: dB above the point; y < 0 when there is nothing."""
        spectrum = self.spectrum
        if spectrum is None:
            return QtCore.QPointF(0, -1)
        with spectrum.data_update_lock:
            got = tile_peak_gain(spectrum.sample_data, value)
        return QtCore.QPointF(0, -1) if got is None else QtCore.QPointF(got[0], got[1])

    @Slot(float, result=QtCore.QPointF)
    def get_nearest_by_x(self, value):
        xy_data = self.xy_data
        if not xy_data.size:
            return QtCore.QPointF(-1, -1)
        ix = np.searchsorted(xy_data['x'], value)
        if ix >= xy_data.size:
            ix = xy_data.size - 1
        elif ix > 0 and value - xy_data['x'][ix - 1] < xy_data['x'][ix] - value:
            ix -= 1     # V21.1 (audit D5): the nearest point, not the next one to the right
        x = xy_data['x'][ix]
        y = xy_data['y'][ix]
        return QtCore.QPointF(x, y)

    @Slot(result=float)
    def floor_level(self):
        """The median level of the scan (the floor of the peak table); -1000 when there is no point."""
        xy_data = self.xy_data
        floor = floor_of(xy_data['y']) if xy_data.size else None
        return -1000.0 if floor is None else floor

    @Slot(float, int, float, result=QtCore.QPointF)
    def step_from(self, f, direction, min_step):
        """The point one step (a pixel, at least one point) from ``f`` for the cursor keys."""
        xy_data = self.xy_data
        ix = step_point(xy_data['x'], f, direction, min_step) if xy_data.size else None
        return QtCore.QPointF(-1, -1) if ix is None else QtCore.QPointF(xy_data['x'][ix], xy_data['y'][ix])

    @Slot(float, int, result=QtCore.QPointF)
    def next_peak_from(self, f, direction):
        """The next peak above (+1) or below (-1) ``f`` MHz; (-1, -1) when there is none."""
        xy_data = self.xy_data
        p = next_peak(xy_data['x'], xy_data['y'], f, direction) if xy_data.size else None
        return QtCore.QPointF(-1, -1) if p is None else QtCore.QPointF(p[0], p[1])

    @Slot(int, result='QVariantList')
    def peak_table(self, count):
        """The ``count`` strongest peaks: ``[{f, y, over}]`` (over = dB above the floor)."""
        xy_data = self.xy_data
        if not xy_data.size:
            return []
        floor = floor_of(xy_data['y'])
        return [{'f': f, 'y': y, 'over': y - floor}
                for f, y in find_peaks(xy_data['x'], xy_data['y'], count=max(1, int(count)))]

    @Slot(int, result=str)
    def copy_peaks_csv(self, count):
        """Puts the table of peaks on the clipboard as text (see ``peaks_csv``) and returns it."""
        xy_data = self.xy_data
        if not xy_data.size:
            return ''
        floor = floor_of(xy_data['y'])
        text = peaks_csv(find_peaks(xy_data['x'], xy_data['y'], count=max(1, int(count))), floor)
        QtGui.QGuiApplication.clipboard().setText(text)
        return text

    @Slot()
    def update_spectrum_data(self):
        if self.spectrum is None:
            return
        if not self.spectrum.data_updated.is_set():
            return
        self._update_data_from_spectrum()
        self._set_series_from_data()

    def _update_data_from_spectrum(self):
        spectrum = self.spectrum
        with spectrum.data_update_lock:
            xy_data = np.zeros(spectrum.sample_data.size, dtype=GRAPH_DTYPE)
            data = spectrum.sample_data.data
            xy_data['x'] = data['frequency']
            xy_data['y'] = spectrum.sample_data.data['dbFS']
            nan_ix = np.flatnonzero(np.isnan(xy_data['y']))
            xy_data['y'][nan_ix] = -110
            self.xy_data = xy_data
            spectrum.data_updated.clear()
        self._update_extents()
        try:
            self._update_marks()
        except Exception:
            # once per graph: the live update runs several times a second
            if not self._marks_failed:
                self._marks_failed = True
                logger.exception('the marks of the graph were not updated')

    def _update_extents(self):
        if not self.xy_data.size:
            # V20.8: a scan without points (it did not start, dongle busy) used
            # to raise 'zero-size array to reduction operation minimum' here
            return
        self.minValue = QtCore.QPointF(self.xy_data['x'].min(), self.xy_data['y'].min())
        self.maxValue = QtCore.QPointF(self.xy_data['x'].max(), self.xy_data['y'].max())

    def _point_step(self):
        """Median spacing of the scan points (MHz), None while too few."""
        x = self.xy_data['x']
        if x.size < 32:
            return None
        d = np.diff(x[:4096])
        d = d[d > 0]
        return float(np.median(d)) if d.size else None

    def _check_decimation(self):
        """V22.13 (external audit AUD-11): the group size from the real
        spacing of the points (Window size other than 25 kHz), once, with the
        first points of the scan. Returns that spacing (MHz) or None."""
        step = self._point_step()
        if step and not self._decim_checked and self._decim_span:
            self._decim_checked = True
            k = group_size_for(self._decim_span / step)
            if self._decim_k is None or abs(k - self._decim_k) > 0.05 * max(self._decim_k, 1):
                self._decim_k = k
        return step

    def _chart_points(self, step):
        """The points the chart draws: about one per pixel of its width (the
        strongest of each group, so a peak stays), all of them of the shown
        part when it is zoomed in. QtCharts strokes every line on the CPU with
        antialiasing; 15 000 points per line made a frame take over a second on
        a 4K screen. The scan data keeps every point."""
        data = self.xy_data
        # V22.15: a scan from a file has no planned size; its gap limit must use
        # the group size that is really applied, else (more than ~30 000 points)
        # most pairs of chart points looked like a hole and the line was torn up
        k = self._decim_k or group_size_for(data.size)
        if self._view_px > 0 and data.size:
            budget = float(max(self._view_px, VIEW_MIN_POINTS))
            lo, hi = self._view_lo, self._view_hi
            if hi > lo:
                span = hi - lo
                x = data['x']
                i0 = int(np.searchsorted(x, lo - VIEW_MARGIN * span))
                i1 = int(np.searchsorted(x, hi + VIEW_MARGIN * span, side='right'))
                data = data[i0:i1]
                k = max(1., data.size / (budget * (1 + 2 * VIEW_MARGIN)), data.size / float(MAX_GRAPH_POINTS))
            else:
                # the planned size, not the points so far: the groups must not
                # move while the scan grows
                planned = self._decim_span / step if step and self._decim_span else data.size
                k = max(k, planned / budget)
        return with_gaps(decimate_max(data, k), gap_limit(step, k))

    @Slot(int, float, float)
    def set_view(self, width_px, lo, hi):
        """The chart tells how wide its plot is (logical pixels) and which range
        it shows (``lo`` >= ``hi``: the whole scan). The line is drawn again
        only when that changed enough to matter."""
        width_px = max(int(width_px), 0)
        old_px, old_lo, old_hi = self._view_px, self._view_lo, self._view_hi
        zoomed, was_zoomed = hi > lo, old_hi > old_lo
        same_px = abs(width_px - old_px) <= 0.05 * max(old_px, 1)
        if zoomed != was_zoomed:
            same_view = False
        elif zoomed:
            tol = 0.02 * (hi - lo)
            same_view = abs(lo - old_lo) <= tol and abs(hi - old_hi) <= tol
        else:
            same_view = True
        if same_px and same_view:
            return
        self._view_px, self._view_lo, self._view_hi = width_px, float(lo), float(hi)
        if self._model is not None and self.xy_data.size:
            self._set_series_from_data()

    def _set_series_from_data(self):
        self._check_decimation()
        if self.model is None:
            return
        t0 = time.monotonic()
        step = self._check_decimation()
        pts = self._chart_points(step)
        if not self._replace_series(pts):
            self.model.set_from_graph_dtype(pts)
        dt = time.monotonic() - t0
        if dt > 0.5:
            events.console('chart update took %.1f s (%d points)' % (dt, self.xy_data.size))
        follow = getattr(self, '_follow_cost', None)
        if follow is not None:
            follow(dt)

    @Slot(QtCore.QUrl, result=bool)
    def load_from_file(self, uri):
        filename = uri.toLocalFile()
        try:
            with _Warnings() as warnings:
                spectrum = BaseImporter.import_file(filename)
        except Exception as exc:
            # V18.1: shown in the window (status line + dialog), not only the console
            _log_import_error(filename, exc)
            return False
        self._show_imported(spectrum)
        # V22.15: also replaces the red line of a file that could not be opened
        _report_done('Opened %s' % os.path.basename(filename), warnings.texts)
        return True

    @Slot(QtCore.QObject, int, result=bool)
    def load_from_loader(self, loader, token):
        """V22.15: the scan a ScanFileLoader has read."""
        spectrum = loader.take(token)
        if spectrum is None:
            return False
        self._show_imported(spectrum)
        return True

    @Slot(int, result=bool)
    def load_from_history(self, eid):
        """V23.1: a scan of the history (a scan of a session that was opened)."""
        from wwb_scanner.scan_objects.spectrum import Spectrum
        try:
            spectrum = Spectrum.from_dbstore(eid=eid)
        except Exception as exc:
            logger.error('Could not open scan %s of the history: %s', eid, exc,
                         exc_info=not isinstance(exc, (ValueError, OSError)))
            return False
        self._show_imported(spectrum)
        return True

    def _show_imported(self, spectrum):
        spectrum.set_data_updated()
        self.spectrum = spectrum
        self.update_spectrum_data()

    @Slot(str)
    def set_export_format(self, fmt):
        """V19: layout of the next .csv export: 'wsm' (Sennheiser WSM) or
        'khz' (Shure WWB)."""
        self._csv_format = str(fmt or '') or None

    @Slot(result=str)
    def wsmGapSummary(self):
        """V23.2: the ranges (MHz) that a WSM export writes as OCCUPIED because
        the scan has no data there, '' when there are none. The export dialog
        asks before the file is written; the first four ranges are shown."""
        from wwb_scanner.file_handlers.exporters import wsm_unmeasured_spans
        spans = wsm_unmeasured_spans(self.spectrum)
        return ', '.join('%.3f-%.3f' % s for s in spans[:4]) + (' ...' if len(spans) > 4 else '')

    @Slot(result='QVariantMap')
    def exportSummary(self):
        """What the scan is, for the export window: {points, lo, hi (MHz), stepKhz}; {} without a scan.
        The facts of the scan, not of the file: a format may write another grid (the file size is
        not known here and is not shown)."""
        sp = self.spectrum
        if sp is None:
            return {}
        f = sp.sample_data['frequency']
        if f.size == 0:
            return {}
        step = float(np.median(np.diff(f))) * 1000. if f.size > 1 else 0.
        return {'points': int(f.size), 'lo': float(f.min()), 'hi': float(f.max()),
                'stepKhz': round(step, 3)}

    @Slot(str, result=str)
    def freeExportName(self, uri):
        """``uri``, or with "-2", "-3"... before the extension when the file
        is already there."""
        url = QtCore.QUrl(uri)
        stem, ext = os.path.splitext(url.toLocalFile())
        path, n = stem + ext, 1
        while os.path.exists(path):
            n += 1
            path = '%s-%d%s' % (stem, n, ext)
        return uri if n == 1 else QtCore.QUrl.fromLocalFile(path).toString()

    @Slot(float)
    def set_level_offset(self, value):
        """The level correction of the next files for WWB, dB."""
        self._level_offset = float(value)

    @Slot(QtCore.QUrl)
    def save_to_file(self, uri):
        filename = uri.toLocalFile()
        # CSV is written in the Shure WWB layout (kHz, 25 kHz step, "\\n"),
        # or in the Sennheiser WSM layout when the address ends in "#wsm"
        # (V19.1, from the export dialog) or after set_export_format('wsm').
        fmt = getattr(self, '_csv_format', None) or CSV_FREQUENCY_FORMAT
        if uri.fragment().lower() == 'wsm':
            fmt = 'wsm'
        self._csv_format = None
        events.console('export to %s (%s)' % (filename, fmt))
        try:
            with _Warnings() as warnings:
                offset = 0. if fmt == 'wsm' or filename.lower().endswith('.npz') else \
                    getattr(self, '_level_offset', 0.)
                self.spectrum.export_to_file(filename=filename, frequency_format=fmt, level_offset=offset)
        except Exception as exc:
            logger.error('Could not save %s: %s', os.path.basename(filename), exc,
                         exc_info=not isinstance(exc, (ValueError, OSError)))
            return
        self.spectrum.unsaved_to_file = False
        events.console('export done: %s' % filename)
        # V21.0 (audit A5, step 1): the export is confirmed in the window,
        # with what the numbers in the file are
        note = EXPORT_LEVEL_NOTE_WSM if fmt == 'wsm' else EXPORT_LEVEL_NOTE
        if offset:
            note = '%s. Level correction: %+d dB' % (note, round(offset))
        _report_done('Exported %s. %s' % (os.path.basename(filename), note), warnings.texts)

    @Slot(QtCore.QUrl, str)
    def save_to_file_as(self, uri, name_filter):
        """Export from the dialog: add the extension of the chosen filter
        when the typed name has none of ours (.csv, .sdb2, .npz)."""
        try:
            path = uri.toLocalFile() if hasattr(uri, 'toLocalFile') else str(uri)
            if not path and hasattr(uri, 'toString'):
                path = uri.toString()
            filename = add_export_extension(path, name_filter)
            events.console('export to %s (format %r)' % (filename, name_filter))
            if self.spectrum is None:
                events.console('export FAILED: no scan in the graph')
                return
            fmt = 'wsm' if 'wsm' in (name_filter or '').lower() else CSV_FREQUENCY_FORMAT
            self.spectrum.export_to_file(filename=filename, frequency_format=fmt,
                                         level_offset=0. if fmt == 'wsm' else getattr(self, '_level_offset', 0.))
            self.spectrum.unsaved_to_file = False
            events.console('export done: %s, %d bytes' % (filename, os.path.getsize(filename)))
        except Exception:
            import traceback
            events.console('export FAILED:')
            traceback.print_exc()
            sys.stdout.flush()

EXPORT_EXTENSIONS = ('.csv', '.sdb', '.sdb2', '.sdb3', '.npz')
LEVEL_UNIT = 'dBFS/Hz'
EXPORT_LEVEL_NOTE = ('Levels in the file are %s at the gain of the scan (relative, not dBm; '
                     'WWB shows them as dBm)' % LEVEL_UNIT)
EXPORT_LEVEL_NOTE_WSM = 'Levels in the file are WSM units above the floor of the scan (0-48)'


def add_export_extension(filename, name_filter):
    """'scan' + 'Shure WWB native (*.sdb2)' -> 'scan.sdb2'. A name that
    already ends with one of our extensions is kept as typed."""
    if os.path.splitext(filename)[1].lower() in EXPORT_EXTENSIONS:
        return filename
    nf = (name_filter or '').lower()
    for ext in ('.sdb2', '.sdb3', '.sdb', '.npz', '.csv'):   # .sdb after .sdb2/.sdb3: '*.sdb' is inside '*.sdb2'
        if '*' + ext in nf:
            return filename + ext
    return filename + '.csv'


def adaptive_interval(base, cost):
    """17.12.2026 (expert review GFX-5): the pause between the updates of a live curve. An update costs ``cost``
    seconds of the window thread; the window gets at least three times that between two of them (never less than
    ``base``, never more than 1 s), so a slow plot does not eat all the time of the window."""
    return min(max(float(base), 4.0 * float(cost)), 1.0)


class LiveSpectrumGraphData(SpectrumGraphData):
    _n_update_interval = Signal()
    _n_update_timer = Signal()
    _n_scanner = Signal()
    updateSpectrumData = Signal()
    scanEmpty = Signal()        # V22.9: the scan ended without a point (Stop at once, an error)
    def __init__(self, *args):
        self._update_interval = None
        self._update_timer = None
        self._scanner = None
        super().__init__(*args)
        self.updateSpectrumData.connect(self.update_spectrum_data)

    def _g_scanner(self): return self._scanner
    def _s_scanner(self, value):
        if value == self._scanner:
            return
        if self._scanner is not None:
            self._scanner.disconnect(self)
        self._scanner = value
        self._n_scanner.emit()
        if self._scanner is not None:
            self.spectrum = self._scanner.spectrum
            total = (self._scanner.endFreq - self._scanner.startFreq) / 0.025
            self._decim_k = group_size_for(total)
            self._decim_span = float(self._scanner.endFreq - self._scanner.startFreq)
            self._decim_checked = False
            self._scanner.scannerRunState.connect(self.on_scanner_run_state)
            self._base_interval = .5 if total > 20000 else .1
            self.update_interval = self._base_interval
        else:
            self.update_interval = -1
    scanner = Property(QtCore.QObject, _g_scanner, _s_scanner, notify=_n_scanner)

    def _follow_cost(self, cost):
        """Slows the updates down when one costs much; a change of less than 25 % does not restart the timer."""
        base = getattr(self, '_base_interval', None)
        if not base or not self._update_interval or self._update_interval <= 0:
            return
        want = adaptive_interval(base, cost)
        if abs(want - self._update_interval) > 0.25 * self._update_interval:
            self.update_interval = want

    def on_scanner_run_state(self, state):
        if self.scanner is None:
            return
        if not self.scanner.running:
            # V20.8: whatever the last update does, this graph lets the scanner
            # go; a graph left connected repeated its error after every later scan
            try:
                self.update_interval = -1
                if self.spectrum is not None:
                    with self.spectrum.data_update_lock:
                        self.spectrum.set_data_updated()
                        self.update_spectrum_data()
            finally:
                self.scanner = None
            # V22.9: no empty line in the list of scans after an early Stop
            sd = getattr(self.spectrum, 'sample_data', None)
            if sd is None or not getattr(sd, 'size', 0):
                self.scanEmpty.emit()
            else:
                self.spectrum.unsaved_to_file = True     # asked about when the window closes (W-11)

    def _g_update_interval(self): return self._update_interval
    def _s_update_interval(self, value):
        if value == self._update_interval:
            return
        self._update_interval = value
        if self.update_timer is not None:
            self.update_timer.stop.emit()
        if value is not None and value > 0:
            ms = int(round(value * 1000))
            if self.update_timer is None:
                self.update_timer = IntervalTimer(interval_ms=ms)
                self.update_timer.trigger.connect(self.on_update_timer_trigger)
            else:
                self.update_timer.interval_ms = ms
            self.update_timer.start.emit()
        self._n_update_interval.emit()
    update_interval = Property(float, _g_update_interval, _s_update_interval, notify=_n_update_interval)

    def _g_update_timer(self): return self._update_timer
    def _s_update_timer(self, value):
        self._update_timer = value
        self._n_update_timer.emit()
    update_timer = Property(QtCore.QObject, _g_update_timer, _s_update_timer, notify=_n_update_timer)

    def on_update_timer_trigger(self, *args):
        self.updateSpectrumData.emit()

    def _update_extents(self):
        if not self.xy_data.size:
            return      # V20.8: nothing measured (yet): keep the axes as they are
        if self.scanner is not None:
            min_x = self.scanner.startFreq
            if self.xy_data['x'].min() < min_x:
                min_x = self.xy_data['x'].min()
            max_x = self.scanner.endFreq
            if self.xy_data['x'].max() > max_x:
                max_x = self.xy_data['x'].max()
        else:
            min_x = self.xy_data['x'].min()
            max_x = self.xy_data['x'].max()     # V20.8: was the level axis ('y')
        self.minValue = QtCore.QPointF(min_x, self.xy_data['y'].min())
        self.maxValue = QtCore.QPointF(max_x, self.xy_data['y'].max())

class SessionFiles(QtCore.QObject):
    """V23.1: File > Save session / Open session (core: wwb_scanner/session.py).
    A session holds the scans that are on the graph; a scan that is not in the
    history yet (a file that was imported) is put there first."""

    @staticmethod
    def _path(uri):
        return uri.toLocalFile() if hasattr(uri, 'toLocalFile') else str(uri)

    @Slot('QVariantList', result=int)
    def unsavedCount(self, spectra):
        """Scans made in this run that are in no session and no exported file (W-11)."""
        return sum(1 for sp in spectra if getattr(js_to_python(sp), 'unsaved_to_file', False))

    @Slot(QtCore.QUrl, result=QtCore.QUrl)
    def unusedName(self, uri):
        """For a name the window added the extension to: the dialog did not ask about that file."""
        return QtCore.QUrl.fromLocalFile(atomic.unused_path(uri.toLocalFile()))

    # P-1: the window's dialogs write and read in a thread of their own (each scan is flushed to the disk:
    # seconds on a slow stick); ``save`` and ``open`` do the same at once
    saved = Signal('QVariantMap')
    opened = Signal('QVariantMap')
    _done = Signal()
    _n_busy = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._job = None            # (finish on the window's thread, result of the thread)
        self._busy = False
        self._done.connect(self._on_done, QtCore.Qt.QueuedConnection)

    def _g_busy(self): return self._busy
    busy = Property(bool, _g_busy, notify=_n_busy)

    def _start(self, work, finish):
        if self._busy:
            return False
        self._busy = True
        self._n_busy.emit()

        def run():
            try:
                result = work()
            except Exception as exc:
                logger.exception('session')
                result = exc
            self._job = (finish, result)
            try:
                self._done.emit()
            except RuntimeError:            # the window is gone
                pass
        # not a daemon: a program that ends waits for the file and the history to be whole
        threading.Thread(target=run, name='wwb-session').start()
        return True

    def _on_done(self):
        finish, result = self._job
        self._job = None
        self._busy = False
        self._n_busy.emit()
        finish(result)

    @Slot('QVariantList', str, str, QtCore.QUrl, result='QVariantMap')
    def save(self, spectra, venue, notes, uri):
        spectra = self._objects(spectra)
        path = self._path(uri)
        return self._saved(spectra, path, self._write(spectra, str(venue or ''), str(notes or ''), path))

    @Slot('QVariantList', str, str, QtCore.QUrl, result=bool)
    def saveInBackground(self, spectra, venue, notes, uri):
        spectra = self._objects(spectra)
        path = self._path(uri)
        venue, notes = str(venue or ''), str(notes or '')
        return self._start(lambda: self._write(spectra, venue, notes, path),
                           lambda got: self.saved.emit(self._saved(spectra, path, got)))

    @staticmethod
    def _objects(spectra):
        return [sp for sp in (js_to_python(sp) for sp in spectra) if sp is not None]

    @staticmethod
    def _write(spectra, venue, notes, path):
        """The number of scans written, or the reason why none were."""
        from wwb_scanner import session
        try:
            eids = []
            for sp in spectra:
                if sp.eid is None:
                    sp.save_to_dbstore()
                eids.append(sp.eid)
            session.save(path, eids, venue=venue, notes=notes)
        except (ValueError, OSError) as exc:
            return exc
        return len(eids)

    def _saved(self, spectra, path, got):
        name = os.path.basename(path)
        if isinstance(got, Exception):
            logger.error('Could not save session %s: %s', name, got)
            return {'ok': False, 'text': str(got)}
        for sp in spectra:
            sp.unsaved_to_file = False
        _report_done('Saved session %s: %d scan(s)' % (name, got), [])
        return {'ok': True, 'text': '', 'count': got}

    @Slot(QtCore.QUrl, result='QVariantMap')
    def open(self, uri):
        """Adds the scans of the file to the history; QML shows them
        (SpectrumGraph.load_from_history)."""
        path = self._path(uri)
        return self._opened(path, self._read(path))

    @Slot(QtCore.QUrl, result=bool)
    def openInBackground(self, uri):
        path = self._path(uri)
        return self._start(lambda: self._read(path),
                           lambda got: self.opened.emit(self._opened(path, got)))

    @staticmethod
    def _read(path):
        from wwb_scanner import session
        try:
            return session.load(path)
        except (ValueError, OSError) as exc:
            return exc

    def _opened(self, path, got):
        if isinstance(got, Exception):
            logger.error('Could not open session %s: %s', os.path.basename(path), got)
            return {'ok': False, 'text': str(got)}
        _report_done('Opened session %s%s: %d scan(s)' % (
            '"%s" ' % got['venue'] if got['venue'] else '', os.path.basename(path), len(got['eids'])), [])
        return {'ok': True, 'text': '', 'venue': got['venue'], 'notes': got['notes'],
                'eids': got['eids']}


def js_to_python(value):
    """An object that QML passed on (a property of type ``object``) as it is."""
    return value.toVariant() if hasattr(value, 'toVariant') else value


def register_qml_types():
    QtQml.qmlRegisterType(GraphTableModel, 'GraphUtils', 1, 0, 'GraphTableModel')
    QtQml.qmlRegisterType(SpectrumGraphData, 'GraphUtils', 1, 0, 'SpectrumGraphData')
    QtQml.qmlRegisterType(ScanFileLoader, 'GraphUtils', 1, 0, 'ScanFileLoader')
    QtQml.qmlRegisterType(SessionFiles, 'GraphUtils', 1, 0, 'SessionFiles')
    QtQml.qmlRegisterType(LiveSpectrumGraphData, 'GraphUtils', 1, 0, 'LiveSpectrumGraphData')
