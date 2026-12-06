"""Own frequencies, threshold and the ranges below it, for the window.
The rules are in wwb_scanner/coordination.py."""
import logging

from wwb_scanner import bands, coordination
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
            labels = {r['status']: i18n.translate_message(bands.STATUS[r['status']][0]) for r in rules}
            text = coordination.report(
                freqs, levels, threshold, min_width_khz / 1000., unreliable, rules,
                coordination.parse_frequencies(own_text)[0], labels, weak)
        except Exception as exc:
            logger.exception('free ranges')
            return 'Free ranges: %s' % exc
        return '\n'.join(i18n.translate_message(line) for line in text.split('\n'))

    @Slot(str)
    def copy(self, text):
        clipboard = QtGui.QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)


def register_qml_types():
    from wwb_scanner.ui.pyside.qt import QtQml
    QtQml.qmlRegisterType(ScanAids, 'GraphUtils', 1, 0, 'ScanAids')
