"""Own frequencies, threshold and the ranges below it, for the window.
The rules are in wwb_scanner/coordination.py."""
import logging
import os
import re

from wwb_scanner import bands, coordination, intermod, scan_summary, show_import, wwb_lists
from wwb_scanner.utils import atomic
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


def _differences(a, b):
    """What differs between the settings of two scans and changes their levels or spurs."""
    out = []
    ia, ib = a.receiver_info, b.receiver_info
    if ia.get('device_key') != ib.get('device_key'):
        out.append('The scans are from different receivers.')
    elif None not in (ia.get('gain'), ib.get('gain')) and ia.get('gain') != ib.get('gain'):
        out.append('The scans have different gain.')
    if bool(getattr(a, 'cleanup_info', None)) != bool(getattr(b, 'cleanup_info', None)):
        out.append('Only one of the two scans is cleaned of own spurs.')
    return out


def _translated(text):
    """A reason in the language of the window; one band of several: '470-480: reason'."""
    m = re.fullmatch(r'([\d.]+-[\d.]+): (.*)', text)
    if m:
        return '%s: %s' % (m.group(1), i18n.translate_message(m.group(2)))
    return i18n.translate_message(text)


def _plain(value):
    """A QML object or array as Python data."""
    return value.toVariant() if hasattr(value, 'toVariant') else value


def _local(address):
    url = QtCore.QUrl(address)
    return url.toLocalFile() if url.isLocalFile() else str(address)

MAX_SHOWN_RANGES = 500      # free ranges listed and painted in the window (audit P-2)


class ScanAids(QtCore.QObject):
    @Slot(str, result='QVariantList')
    def ownFrequencies(self, text):
        return [{'mhz': f, 'name': n} for f, n in coordination.parse_frequencies(text)[0]]

    @Slot(str, 'QVariantList', 'QVariant', result='QVariantList')
    def watchList(self, own_text, markers, spectrum):
        """V23.6: what View > Watch frequencies listens to: My frequencies and the markers."""
        from wwb_scanner.scanner.recheck import watch_list
        own = coordination.parse_frequencies(own_text)[0]
        marks = [float(m['f']) for m in markers or []]
        spectrum = _scan(spectrum) if spectrum is not None else None
        if spectrum is None:
            return watch_list(own, marks)
        with spectrum.data_update_lock:
            return watch_list(own, marks, spectrum)

    @Slot('QVariant', 'QVariant', float, result='QVariantMap')
    def changes(self, reference, now, threshold_db):
        """V23.6: View > Changes since a scan: what appeared in ``now`` and what is gone (scanner/compare.py).
        ``warnings``: translated lines about settings that make the two scans less comparable."""
        from wwb_scanner.scanner import compare
        reference, now = _scan(reference), _scan(now)
        if reference is None or now is None:
            return {}
        try:
            out = compare.changes(_points(reference), _points(now), threshold_db)
        except Exception:
            logger.exception('changes since a scan')
            return {}
        out['warnings'] = [i18n.translate_message(w) for w in _differences(reference, now)]
        return out

    @Slot(str, result=str)
    def badLines(self, text):
        return '; '.join(coordination.parse_frequencies(text)[1][:5])

    # ----- 25.12.2026: files of WWB and WSM, intermodulation, the list for WWB
    @Slot(str, result='QVariantMap')
    def readShow(self, address):
        """The groups of a file (show_import.read_show) for the import window."""
        none = dict(error='', groups=[], spacing={}, devicesNotSet=False)
        try:
            got = show_import.read_show(_local(address))
        except show_import.ShowImportError as exc:
            return dict(none, error=i18n.translate_message(str(exc)))
        except Exception as exc:
            logger.exception('import of %s', address)
            return dict(none, error=str(exc))
        groups = [dict(kind=g['kind'], zone=g['zone'], checked=g['checked'], count=len(g['items']),
                       items=[[f, n] for f, n in g['items']]) for g in got['groups']]
        return dict(none, groups=groups, spacing=got['spacing'] or {}, devicesNotSet=got['devices_not_set'])

    @Slot(str, 'QVariant', result='QVariantMap')
    def addFrequencies(self, text, groups):
        """My frequencies with the items of the chosen groups added."""
        items = [(float(f), str(n)) for g in _plain(groups) for f, n in g['items']]
        out, added, known, no_room = show_import.merge_into(text, items)
        message = 'Added: %d, already in the list: %d' % (added, known)
        if no_room:
            message = 'Added: %d, already in the list: %d, over the limit of %d: %d' % (
                added, known, coordination.MAX_OWN, no_room)
        return dict(text=out, message=i18n.translate_message(message))

    @Slot(str, 'QVariant', result=str)
    def intermod(self, own_text, spacing):
        spacing = dict((k, int(v)) for k, v in _plain(spacing).items())
        own = coordination.parse_frequencies(own_text)[0]
        try:
            text = intermod.report(own, spacing)
        except Exception as exc:
            logger.exception('intermodulation')
            return 'Intermodulation: %s' % exc
        return '\n'.join(i18n.with_units(i18n.translate_message(line)) for line in text.split('\n'))

    @Slot(result='QVariantMap')
    def defaultSpacing(self):
        return dict(intermod.DEFAULT_SPACING)

    @Slot('QVariant', float, float, str, str, str, result=str)
    def saveFreeList(self, spectrum, threshold, min_width_khz, country, address, name_filter=''):
        """PRO-13: the free ranges for WWB: .ils (inclusion ranges), .fxl (everything
        else as exclusions) or .txt (single frequencies)."""
        spectrum = _scan(spectrum)
        if spectrum is None:
            return i18n.translate_message('Choose a scan on the graph first.')
        path = _local(address)
        if not path.lower().endswith(('.txt', '.csv', '.ils', '.fxl')):
            # the dialog asked about the name without our extension: a file that has it is not replaced (W-8)
            path = atomic.unused_path(path + next((e for e in ('.ils', '.fxl') if '*' + e in name_filter), '.txt'))
        kind = os.path.splitext(path)[1].lower()
        try:
            freqs, levels = _points(spectrum)
            unreliable, _weak = coordination.sensitivity_marks(spectrum)
            rules = bands.regions(country) if country else []
            ranges = coordination.free_ranges(freqs, levels, threshold, min_width_khz / 1000.,
                                              unreliable, rules, coordination.calibrated_floor(spectrum))
            if kind in ('.ils', '.fxl'):
                found = wwb_lists.allowed_khz(ranges)
            else:
                found = coordination.free_list(ranges)
            if not found:
                return i18n.translate_message('No free frequencies: nothing is written')
            if kind == '.ils':
                name = os.path.splitext(os.path.basename(path))[0]
                text, count = wwb_lists.ils_text(found, name), len(found)
            elif kind == '.fxl':
                # all that was asked for, also what a stopped scan did not read: not measured is not free (W-2)
                asked = scan_summary.requested_ranges(spectrum)
                lo = min([min(freqs)] + [r[0] for r in asked])
                hi = max([max(freqs)] + [r[1] for r in asked])
                out = wwb_lists.excluded_khz(found, int(round(lo * 1000)), int(round(hi * 1000)))
                text, count = wwb_lists.fxl_text(out), len(out)
            else:
                text, count = coordination.free_list_text(found), len(found)
            tmp = path + '.tmp'
            with atomic.no_leftover(tmp), open(tmp, 'w', encoding='utf-8', newline='\n') as f:
                f.write(text)
            atomic.commit(tmp, path)
        except Exception as exc:
            logger.exception('list of free frequencies')
            return i18n.translate_message('The list is not written: %s' % exc)
        what = '%d ranges written to %s' if kind in ('.ils', '.fxl') else '%d frequencies written to %s'
        return i18n.translate_message(what % (count, os.path.basename(path)))

    @Slot('QVariant', result='QVariant')
    def suggestThreshold(self, spectrum):
        """None without a scan or without measured points."""
        spectrum = _scan(spectrum)
        if spectrum is None:
            return None
        return coordination.suggest_threshold(*_points(spectrum), cal_floor=coordination.calibrated_floor(spectrum))

    @Slot('QVariant', float, float, str, str, result=str)
    def report(self, spectrum, threshold, min_width_khz, country, own_text):
        return self._report(spectrum, threshold, min_width_khz, country, own_text, MAX_SHOWN_RANGES)

    @Slot('QVariant', float, float, str, str, result=str)
    def fullReport(self, spectrum, threshold, min_width_khz, country, own_text):
        """The report with every free range (Copy)."""
        return self._report(spectrum, threshold, min_width_khz, country, own_text, None)

    def _report(self, spectrum, threshold, min_width_khz, country, own_text, max_ranges):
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
                coordination.parse_frequencies(own_text)[0], labels, weak,
                coordination.calibrated_floor(spectrum), max_ranges)
        except Exception as exc:
            logger.exception('free ranges')
            return 'Free ranges: %s' % exc
        return '\n'.join(i18n.with_units(i18n.translate_message(line)) for line in text.split('\n'))

    @Slot('QVariant', float, float, str, result='QVariantList')
    def freeSpans(self, spectrum, threshold, min_width_khz, country):
        """UX research R5: [[lo, hi]] MHz of the free and allowed ranges the report lists,
        to paint them on the graph (the same call, so the picture and the list agree)."""
        return self._spans(spectrum, threshold, min_width_khz, country, False)

    @Slot('QVariant', float, float, str, result='QVariantList')
    def noRuleSpans(self, spectrum, threshold, min_width_khz, country):
        """The ranges below the threshold for which the country has no rule: painted apart, not
        in the sum."""
        return self._spans(spectrum, threshold, min_width_khz, country, True)

    def _spans(self, spectrum, threshold, min_width_khz, country, no_rule):
        spectrum = _scan(spectrum)
        if spectrum is None:
            return []
        try:
            freqs, levels = _points(spectrum)
            unreliable, _weak = coordination.sensitivity_marks(spectrum)
            rules = bands.regions(country) if country else []
            got = coordination.free_ranges(freqs, levels, threshold, min_width_khz / 1000.,
                                           unreliable, rules, coordination.calibrated_floor(spectrum))
            spans = [[float(r['lo']), float(r['hi'])] for r in got['free']
                     if (r['status'] == 'unknown') == no_rule]
            # P-2: the widest ones are painted. A free range left out looks occupied, never the other way
            widest = sorted(spans, key=lambda s: s[0] - s[1])[:MAX_SHOWN_RANGES]
            return sorted(widest)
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
