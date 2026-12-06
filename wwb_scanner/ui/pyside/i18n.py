"""V23.1: the language of the window (owner's request, 02.12.2026).

English is the language of the program (the texts in the .qml files);
Russian, Polish, Ukrainian and Belarusian are translations kept in
``translations/<code>.py``. The language is chosen in View > Language and
applies at once (QQmlEngine.retranslate): no restart. A text without a
translation shows in English, never empty.

Names of the languages are written in English and carry the three-letter
code; Belarusian is BEL (not BE)."""
import importlib
import logging
import os
import re

from wwb_scanner.ui.pyside.qt import QtCore, QtGui, QtQml, QObject, Signal, Slot, Property

logger = logging.getLogger(__name__)

LANGUAGES = [('eng', 'English'), ('rus', 'Russian'), ('pol', 'Polish'),
             ('ukr', 'Ukrainian'), ('bel', 'Belarusian')]
DEFAULT = 'eng'
SETTING = 'User Interface/language'


# the manuals travel with the program: wwb_scanner/manual/<folder>/<name>.md
# (06.12.2026); the folder is the two-letter code of the language
MANUAL_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'manual')
MANUAL_FOLDERS = {'eng': 'en', 'rus': 'ru', 'pol': 'pl', 'ukr': 'uk', 'bel': 'be'}
MANUAL_NAMES = ('quick-start', 'measurement')


def manual_text(code, name):
    """The text (Markdown) of one manual in the language ``code``; English when
    that language has none; '' for a name that is not a manual (never a path)."""
    if name not in MANUAL_NAMES:
        return ''
    for folder in (MANUAL_FOLDERS.get(code, 'en'), 'en'):
        try:
            with open(os.path.join(MANUAL_DIR, folder, name + '.md'), encoding='utf-8') as f:
                return f.read()
        except OSError:
            logger.warning('manual %s/%s not found', folder, name)
    return ''


def manual_html(code, name, dark):
    """The same manual as HTML for the window. Qt draws the links of Markdown
    text dark blue whatever the window is (unreadable on the dark one), so the
    text is turned into HTML here and the colour of the links is set."""
    doc = QtGui.QTextDocument()
    doc.setMarkdown(manual_text(code, name))
    html = doc.toHtml()
    return html.replace('color:#0000ff', 'color:' + ('#5db0ff' if dark else '#0b57d0'))


def label(code):
    """'Belarusian (BEL)': the name in English and the code."""
    return '%s (%s)' % (dict(LANGUAGES)[code], code.upper())


def normalize(code):
    """A known language code in lower case, else English."""
    code = (code or '').strip().lower() if isinstance(code, str) else ''
    return code if code in dict(LANGUAGES) else DEFAULT


def catalog(code):
    """The translations of one language ({} for English or an unknown code)."""
    if code not in dict(LANGUAGES) or code == DEFAULT:
        return {}
    try:
        return dict(importlib.import_module(__package__ + '.translations.' + code).CATALOG)
    except Exception:
        logger.exception('translations of %s did not load, the window stays English', code)
        return {}


def messages(code):
    """The translations of the messages written by the program code (status
    line, errors, calibration texts): {English template: translation}. The
    template is the format string of the code (%s %d %.1f ...); the translation
    names the values as %1 %2 ... in the order of the template."""
    if code not in dict(LANGUAGES) or code == DEFAULT:
        return {}
    try:
        return dict(importlib.import_module(__package__ + '.translations.' + code).MESSAGES)
    except Exception:
        logger.exception('message translations of %s did not load', code)
        return {}


_PLACEHOLDER = re.compile(r'%%|%[-+# 0]*\d*(?:\.\d+)?[sdfrgi]')
_COMPILED = {}


def _compile(code):
    """[(regex, translation, number of literal letters)] for one language,
    the most specific template first."""
    if code in _COMPILED:
        return _COMPILED[code]
    rules = []
    for template, translation in messages(code).items():
        pattern, last = [], 0
        for m in _PLACEHOLDER.finditer(template):
            pattern.append(re.escape(template[last:m.start()]))
            pattern.append('%' if m.group() == '%%' else ('([-+]?[\\d.]+)' if m.group()[-1] in 'dfgi' else '(.*?)'))
            last = m.end()
        pattern.append(re.escape(template[last:]))
        rules.append((re.compile(''.join(pattern), re.S), translation,
                      len(_PLACEHOLDER.sub('', template))))
    rules.sort(key=lambda r: -r[2])
    _COMPILED[code] = rules
    return rules


_UNITS = {'rus': {'MHz': '\u041c\u0413\u0446', 'dB': '\u0434\u0411'},
          'ukr': {'MHz': '\u041c\u0413\u0446', 'dB': '\u0434\u0411'},
          'bel': {'MHz': '\u041c\u0413\u0446', 'dB': '\u0434\u0411'}}     # Polish keeps MHz and dB


def _units(text, code):
    """The ranges and levels the code writes into a message say MHz and dB."""
    table = _UNITS.get(code)
    if not table or not isinstance(text, str):
        return text
    return re.sub(r'\b(MHz|dB)\b', lambda m: table[m.group(1)], text)


def translate_message(text, code=None):
    """A message of the program code in the language of the window. An English
    message that has no translation is returned as it is. The values inside
    (names, numbers, parts of other messages) are translated the same way."""
    code = code or _STATE['code'] or DEFAULT
    if code == DEFAULT or not isinstance(text, str) or not text:
        return text
    for regex, translation, _ in _compile(code):
        m = regex.fullmatch(text)
        if m:
            values = [_units(translate_message(v, code), code) for v in m.groups()]
            return re.sub(r'%(\d)', lambda n: values[int(n.group(1)) - 1] if int(n.group(1)) <= len(values) else n.group(0),
                          translation)
    if ' \u00b7 ' in text:                 # the parts of a calibration line
        return ' \u00b7 '.join(_units(translate_message(part, code), code) for part in text.split(' \u00b7 '))
    if '; ' in text:                       # a message with a note after it (V23.2)
        return '; '.join(translate_message(part, code) for part in text.split('; '))
    if '\n' in text:                       # several lines (the watchdog, the long hints)
        return '\n'.join(translate_message(line, code) for line in text.split('\n'))
    return text


class CatalogTranslator(QtCore.QTranslator):
    """qsTr() asks here. Empty answer: Qt shows the English text."""

    def __init__(self, texts, parent=None):
        super().__init__(parent)
        self._texts = texts

    def translate(self, context, source_text, disambiguation=None, n=-1):
        return self._texts.get(source_text)     # None: no translation, Qt shows the English text (an empty string would show nothing)

    def isEmpty(self):
        return not self._texts


_STATE = {'translator': None, 'qt_translator': None, 'code': None}
# Qt's own texts (OK, Cancel, Yes of the standard buttons, file dialogs) come
# with Qt for these languages; Belarusian has none: its dialogs stay English
_QT_LOCALE = {'rus': 'ru', 'pol': 'pl', 'ukr': 'uk'}


def install(app, code):
    """Make ``code`` the language of the whole application (one translator
    at a time). Returns the code actually used."""
    code = normalize(code)
    if _STATE['translator'] is not None:
        app.removeTranslator(_STATE['translator'])
        _STATE['translator'] = None
    if _STATE['qt_translator'] is not None:
        app.removeTranslator(_STATE['qt_translator'])
        _STATE['qt_translator'] = None
    texts = catalog(code)
    if texts:
        _STATE['translator'] = CatalogTranslator(texts)
        app.installTranslator(_STATE['translator'])
    if code in _QT_LOCALE:
        qt_tr = QtCore.QTranslator()
        folder = QtCore.QLibraryInfo.path(QtCore.QLibraryInfo.LibraryPath.TranslationsPath)
        if qt_tr.load('qtbase_' + _QT_LOCALE[code], folder):
            _STATE['qt_translator'] = qt_tr
            app.installTranslator(qt_tr)
        else:
            logger.info('Qt translations of %s not found in %s: standard buttons stay English', code, folder)
    _STATE['code'] = code
    return code


def install_saved(app):
    """At the start of the program, before the window loads."""
    return install(app, QtCore.QSettings().value(SETTING, DEFAULT))


class Language(QObject):
    """The language of the running window (View > Language). A QML element:
    one per window; the choice is saved in the settings file."""
    changed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        if _STATE['code'] is None:      # started without install_saved (tests, tools)
            install_saved(QtCore.QCoreApplication.instance())

    @Property(str, notify=changed)
    def code(self):
        return _STATE['code']

    @Property('QVariantList', constant=True)
    def languages(self):
        return [dict(code=c, name=label(c)) for c, _ in LANGUAGES]

    @Slot(str, result=str)
    def manual(self, name):
        """For QML: a manual in the language of the window."""
        return manual_text(_STATE['code'], name)

    @Slot(str, bool, result=str)
    def manualHtml(self, name, dark):
        return manual_html(_STATE['code'], name, dark)

    @Slot(str, result=str)
    def message(self, text):
        """For QML: a message that came from the program code."""
        return translate_message(text)

    @Slot(str)
    def select(self, code):
        code = normalize(code)
        if code == _STATE['code']:
            return
        install(QtCore.QCoreApplication.instance(), code)
        QtCore.QSettings().setValue(SETTING, code)
        engine = QtQml.qmlEngine(self)
        if engine is not None:
            engine.retranslate()        # every qsTr() in the window asks again
        self.changed.emit()


def register_qml_types():
    QtQml.qmlRegisterType(Language, 'GraphUtils', 1, 0, 'Language')
