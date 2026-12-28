"""Deep test of 27.12.2026, F-7 / W-7: "1 518.2" typed or pasted into a frequency field was taken as 1."""
import os

import pytest

from wwb_scanner.ui.pyside import __file__ as ui
from wwb_scanner.ui.pyside.qt import QtCore, QtGui, QtQml

QML = os.path.join(os.path.dirname(ui), 'qml')


@pytest.fixture
def field():
    app = QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])
    engine = QtQml.QQmlEngine()
    component = QtQml.QQmlComponent(engine, QtCore.QUrl.fromLocalFile(os.path.join(QML, 'NumberInput.qml')))
    item = component.create()
    assert item is not None, component.errorString()
    item.setProperty('value', 470.)
    yield item
    item.deleteLater()
    app.processEvents()


def type_and_commit(item, text):
    box = next(c for c in item.findChildren(QtCore.QObject) if c.property('cursorPosition') is not None)
    box.setProperty('text', text)
    QtCore.QMetaObject.invokeMethod(item, 'commit')
    return item.property('value')


@pytest.mark.parametrize('text, taken', [('1 518.2', 470.), ('518 200', 470.), (' 518,2 ', 518.2), ('606', 606.)])
def test_a_number_split_by_a_space_is_not_taken(field, text, taken):
    assert type_and_commit(field, text) == pytest.approx(taken)
