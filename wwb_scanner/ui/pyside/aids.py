"""Own frequencies, threshold and the ranges below it, for the window.
The rules are in wwb_scanner/coordination.py."""
import logging
import re

from wwb_scanner import bands, coordination, scan_summary
from wwb_scanner.ui.pyside.qt import QtCore, QtGui, Slot
from wwb_scanner.ui.pyside import i18n

logger = logging.getLogger(__name__)


def _scan(spectrum):
    """The scan QML passed on, or None."""
    spectrum = spectrum.toVariant() if hasattr(spectrum, 'toVariant') else spectrum
    return spectrum if getattr(spectrum, 'sample_data', None) is not None else None


def _points(spectrum):
    with spectrum.data_update_lock:
        data = spectrum.sample_data.data
        return data['frequency'].copy(), data['dbFS'].copy()


def _translated(text):
    """A reason in the language of the window; one band of several: '470-480: reason'."""
    m = re.fullmatch(r'([\d.]+-[\d.]+): (.*)', text)
    if m:
        return '%s: %s' % (m.group(1), i18n.translate_message(m.group(2)))
    return i18n.translate_message(text)


class ScanAids(QtCore.QObject):
    @Slot(str, result='QVariantList')
    def ownFrequencies(self, text):
        return [{'mhz': f, 'name': n} for f, n in coordination.parse_frequencies(text)[0]]

    @Slot(str, result=str)
    def badLines(self, text):
        return '; '.join(coordination.parse_frequencies(text)[1][:5])

    @Slot('QVariant', result='QVariant')
    def suggestThreshold(self, spectrum):
        """None without a scan or without measured points."""
        spectrum = _scan(spectrum)
        if spectrum is None:
            return None
        return coordination.suggest_threshold(*_points(spectrum))

    @Slot('QVariant', float, float, str, str, result=str)
    def report(self, spectrum, threshold, min_width_khz, country, own_text):
        spectrum = _scan(spectrum)
        if spectrum is None:
            return i18n.translate_message('Choose a scan on the graph first.')
        try:
            freqs, levels = _points(spectrum)
            unreliable, weak = coordination.sensitivity_marks(spectrum)
            rules = bands.regions(country) if country else []
            labels = {r['status']: i18n.window_text(bands.STATUS[r['status']][0]) for r in rules}
            text = coordination.report(
                freqs, levels, threshold, min_width_khz / 1000., unreliable, rules,
                coordination.parse_frequencies(own_text)[0], labels, weak)
        except Exception as exc:
            logger.exception('free ranges')
            return 'Free ranges: %s' % exc
        return '\n'.join(i18n.with_units(i18n.translate_message(line)) for line in text.split('\n'))

    @Slot('QVariant', float, float, str, result='QVariantList')
    def freeSpans(self, spectrum, threshold, min_width_khz, country):
        """UX research R5: [[lo, hi]] MHz of the free ranges the report lists, to
        paint them on the graph (the same call, so the picture and the list agree)."""
        spectrum = _scan(spectrum)
        if spectrum is None:
            return []
        try:
            freqs, levels = _points(spectrum)
            unreliable, _weak = coordination.sensitivity_marks(spectrum)
            rules = bands.regions(country) if country else []
            got = coordination.free_ranges(freqs, levels, threshold, min_width_khz / 1000.,
                                           unreliable, rules)
            return [[float(r['lo']), float(r['hi'])] for r in got['free']]
        except Exception:
            logger.exception('free spans')
            return []

    @Slot('QVariant', result='QVariant')
    def summary(self, spectrum):
        """What to check in this scan (scan_summary), None without a scan."""
        spectrum = _scan(spectrum)
        if spectrum is None:
            return None
        try:
            with spectrum.data_update_lock:
                out = scan_summary.summarize(spectrum)
        except Exception:
            logger.exception('scan summary')
            return None         # no verdict is better than a wrong one
        for r in out['remarks']:
            r['spans'] = [list(s) for s in r['spans']]
            r['text'] = '; '.join(_translated(part) for part in r['text'].split('; '))
        out['when'] = float(spectrum.timestamp_utc or 0) if out['ours'] else 0.
        return out

    @Slot('QVariant', result='QVariantList')
    def pending(self, spectrum):
        """Parts a running scan has not read yet, [[lo, hi]]."""
        spectrum = _scan(spectrum)
        if spectrum is None:
            return []
        try:
            with spectrum.data_update_lock:
                return [[float(a), float(b)] for a, b in scan_summary.pending(spectrum)]
        except Exception:
            logger.exception('unread parts of the scan')
            return []

    @Slot('QVariant', result='QVariantList')
    def asked(self, spectrum):
        """[lo, hi] MHz of the whole scan that was asked for; [] when not known."""
        spectrum = _scan(spectrum)
        ranges = scan_summary.requested_ranges(spectrum) if spectrum is not None else []
        return [float(min(r[0] for r in ranges)), float(max(r[1] for r in ranges))] if ranges else []

    @Slot('QVariant', result=float)
    def measuredAt(self, spectrum):
        """Time of a scan of this program; 0: not known (an imported file)."""
        spectrum = _scan(spectrum)
        if spectrum is None or not scan_summary.requested_ranges(spectrum):
            return 0.
        return float(spectrum.timestamp_utc or 0)

    @Slot(QtCore.QObject, float, float, result=bool)
    def setAxisRange(self, axis, lo, hi):
        """Both ends of a chart axis in one change (QValueAxis.setRange).

        QML can only assign min and max one by one, and every assignment makes QtCharts
        rebuild the outline of every curve: two rebuilds instead of one at the start and the
        end of a scan. False: not a value axis, the caller assigns the ends itself."""
        try:
            import shiboken6
            from wwb_scanner.ui.pyside.qt import load_charts
            QtCharts = load_charts()
            ptr = shiboken6.getCppPointer(axis)[0]
            wrapped = shiboken6.wrapInstance(ptr, QtCharts.QValueAxis)
            wrapped.setRange(lo, hi)
        except Exception:
            logger.debug('setAxisRange: falling back to min/max', exc_info=True)
            return False
        return True

    @Slot(str)
    def copy(self, text):
        clipboard = QtGui.QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)


def register_qml_types():
    from wwb_scanner.ui.pyside.qt import QtQml
    QtQml.qmlRegisterType(ScanAids, 'GraphUtils', 1, 0, 'ScanAids')
