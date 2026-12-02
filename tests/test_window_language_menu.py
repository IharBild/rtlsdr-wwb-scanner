"""V23.1: View > Language changes the texts of the window at once and the
choice is kept in the settings file (owner's request, 02.12.2026)."""
from tests.test_v2215_window import _WINDOW, _child

_LANG = _WINDOW + r'''
from wwb_scanner.ui.pyside import i18n

def titles():
    return [m.property('title') for m in win.findChildren(QtCore.QObject)
            if 'Menu' in m.metaObject().className() and m.property('title')]

lang = named('language')[0]
assert lang.property('code') == 'eng'
assert '&File' in titles() and '&Language' in titles()

# the submenu: five languages, English names, BEL for Belarusian
menu = named('languageMenu')[0]
expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(menu), menu,
                            '[0, 1, 2, 3, 4].map(function(i) { return itemAt(i).text; })')
items = qt.js_value(expr.evaluate())
items = items.toVariant() if hasattr(items, 'toVariant') else items
assert items == ['English (ENG)', 'Russian (RUS)', 'Polish (POL)',
                 'Ukrainian (UKR)', 'Belarusian (BEL)'], items

lang.select('rus')
pump(0.3)
assert lang.property('code') == 'rus'
assert '&Файл' in titles() and '&Язык' in titles() and '&File' not in titles(), titles()
assert QtCore.QSettings().value('User Interface/language') == 'rus'

lang.select('bel')
pump(0.3)
assert '&Мова' in titles() and '&Файл' in titles()
lang.select('pol')
pump(0.3)
assert '&Plik' in titles()
lang.select('eng')
pump(0.3)
assert '&File' in titles() and '&Language' in titles()
# a code nobody knows changes nothing
lang.select('zz')
assert lang.property('code') == 'eng'
print('child ok', flush=True)
'''


def test_the_language_menu_switches_the_window_at_once(tmpdir):
    _child(_LANG, tmpdir)


_SAVED = r'''
import tempfile
from wwb_scanner.ui.pyside.qt import QtCore, QApplication
from wwb_scanner.ui.pyside import i18n, main as ui_main
app = QApplication(['ui'])
app.setOrganizationName('wwb-test-lang-saved')
app.setApplicationName('wwb_scanner')
ui_main.setup_settings('wwb-test-lang-saved', 'wwb_scanner')
QtCore.QSettings().setValue(i18n.SETTING, 'ukr')
assert i18n.install_saved(app) == 'ukr'
assert QtCore.QCoreApplication.translate('main', '&File') == '&Файл'
assert QtCore.QCoreApplication.translate('main', '&Quit') == '&Вихід'
assert QtCore.QCoreApplication.translate('main', 'Not in the catalog') == 'Not in the catalog'
assert QtCore.QCoreApplication.translate('QPlatformTheme', 'Cancel') != 'Cancel'   # Qt's own button text
QtCore.QSettings().setValue(i18n.SETTING, 'be')      # BEL is the code, not BE: English
assert i18n.install_saved(app) == 'eng'
assert QtCore.QCoreApplication.translate('main', '&File') == '&File'
print('child ok', flush=True)
'''


def test_the_saved_language_is_installed_at_start(tmpdir):
    from tests.test_v2215_window import _child
    _child(_SAVED, tmpdir)
