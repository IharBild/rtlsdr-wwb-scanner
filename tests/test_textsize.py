"""V23.6 (expert review UX-7): View > Text size. The factor is saved in the settings; the window uses it after the
next start (every size in the QML goes through TextSize.pt)."""
import pytest

pytest.importorskip('wwb_scanner.ui.pyside.qt')
from wwb_scanner.ui.pyside import textsize
from wwb_scanner.ui.pyside.qt import QtCore


@pytest.fixture
def settings(tmpdir):
    QtCore.QSettings.setPath(QtCore.QSettings.IniFormat, QtCore.QSettings.UserScope, str(tmpdir))
    QtCore.QSettings.setDefaultFormat(QtCore.QSettings.IniFormat)
    QtCore.QCoreApplication.setOrganizationName('wwb-test-textsize')
    QtCore.QCoreApplication.setApplicationName('wwb_scanner')
    QtCore.QSettings().clear()
    textsize._reset()
    yield
    QtCore.QSettings().clear()


def test_factors_and_unknown_names():
    assert textsize.factor_of('normal') == 1.0
    assert textsize.factor_of('large') == pytest.approx(1.15)
    assert textsize.factor_of('larger') == pytest.approx(1.3)
    assert textsize.factor_of('huge') == 1.0 and textsize.factor_of(None) == 1.0


def test_default_is_normal_and_pt_is_unchanged(settings):
    t = textsize.TextSize()
    assert t.key == 'normal' and t.pt(9) == 9


def test_choice_is_saved_and_the_next_start_uses_it(settings):
    t = textsize.TextSize()
    t.select('large')
    assert QtCore.QSettings().value(textsize.SETTING) == 'large'
    assert t.pt(9) == 9, 'the running window keeps its size until the restart'
    assert t.pending == 'large'
    textsize._reset()                 # the next start of the program
    later = textsize.TextSize()
    assert later.key == 'large' and later.pt(10) == pytest.approx(11.5) and later.pending == 'large'
    t.select('nonsense')
    assert QtCore.QSettings().value(textsize.SETTING) == 'large', 'an unknown name changes nothing'
