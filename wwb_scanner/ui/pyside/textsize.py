"""V23.6 (expert review UX-7): the size of the text, View > Text size.

Every size in the QML goes through ``TextSize.pt(points)`` and so does the default font of the application
(``install_saved``). The factor is read when the program starts: a new choice is saved and used after the next start.
"""
from wwb_scanner.ui.pyside.qt import QtCore, QtGui, QtQml, QObject, Signal, Property, Slot

SETTING = 'ui/text_size'
SIZES = (('normal', 1.0), ('large', 1.15), ('larger', 1.3))


def factor_of(key):
    return dict(SIZES).get(key, 1.0)


def saved_key():
    key = QtCore.QSettings().value(SETTING, 'normal')
    return key if key in dict(SIZES) else 'normal'


def install_saved(app):
    """The default font of the application, once, at the start (a font that is not set in points follows it)."""
    factor = factor_of(saved_key())
    if factor != 1.0:
        font = QtGui.QGuiApplication.font()
        if font.pointSizeF() > 0:
            font.setPointSizeF(font.pointSizeF() * factor)
            QtGui.QGuiApplication.setFont(font)
    return factor


_RUN = []          # the size this run uses: read once, at the first element
_NEXT = []         # the size the next run will use (shared by all elements)


def _reset():
    """For tests: forget the state of the run."""
    del _RUN[:]
    del _NEXT[:]


class TextSize(QObject):
    """The QML type ``TextSize`` (GraphUtils): every QML file holds one (``TextSize { id: tsz }``), the state is shared.
    (A QML singleton from Python breaks the window on PySide6 6.10.)"""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        if not _RUN:
            _RUN.append(saved_key())
            _NEXT[:] = _RUN
        self._key = _RUN[0]               # what this run uses

    @Property(str, constant=True)
    def key(self):
        return self._key

    @Property(str, notify=changed)
    def pending(self):
        return _NEXT[0]

    @Property('QVariantList', constant=True)
    def sizes(self):
        return [name for name, _ in SIZES]

    @Slot(float, result=float)
    def pt(self, points):
        return points * factor_of(self._key)

    @Slot(str)
    def select(self, key):
        if key not in dict(SIZES) or key == _NEXT[0]:
            return
        QtCore.QSettings().setValue(SETTING, key)
        _NEXT[:] = [key]
        self.changed.emit()


def register_qml_types():
    QtQml.qmlRegisterType(TextSize, 'GraphUtils', 1, 0, 'TextSize')
