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
import struct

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


_UNITS = {'rus': {'MHz': '\u041c\u0413\u0446', 'dB': '\u0434\u0411', 'kHz': '\u043a\u0413\u0446'},
          'ukr': {'MHz': '\u041c\u0413\u0446', 'dB': '\u0434\u0411', 'kHz': '\u043a\u0413\u0446'},
          'bel': {'MHz': '\u041c\u0413\u0446', 'dB': '\u0434\u0411', 'kHz': '\u043a\u0413\u0446'}}     # Polish keeps MHz and dB


def _units(text, code):
    """The ranges and levels the code writes into a message say MHz and dB."""
    table = _UNITS.get(code)
    if not table or not isinstance(text, str):
        return text
    return re.sub(r'\b(MHz|kHz|dB)\b', lambda m: table[m.group(1)], text)


def window_text(text):
    """A text of the window (the catalog of qsTr) for code outside QML: the name of a rule."""
    return catalog(_STATE['code'] or DEFAULT).get(text, text)


def with_units(text):
    """A value with its unit ("33.8 dB") as the language of the window writes it."""
    return _units(text, _STATE['code'] or DEFAULT)


def _balanced(text):
    depth = 0
    for ch in text:
        depth += (ch == '(') - (ch == ')')
        if depth < 0:
            return False
    return depth == 0


def _outside(text, mark):
    """The parts of a text between the marks that stand outside parentheses."""
    out, depth, last, i = [], 0, 0, 0
    while i < len(text):
        depth += (text[i] == '(') - (text[i] == ')')
        if depth <= 0 and text.startswith(mark, i):
            out.append(text[last:i])
            i += len(mark)
            last = i
            continue
        i += 1
    return out + [text[last:]]


def _by_template(text, code):
    """The translation of a text that is one message of the code, or None."""
    whole = _balanced(text)
    for regex, translation, _ in _compile(code):
        m = regex.fullmatch(text)
        # 27.12.2026: " (clean: a); b (c)" is not one pair of parentheses
        if m and not (whole and not all(_balanced(v) for v in m.groups())):
            values = [_units(translate_message(v, code), code) for v in m.groups()]
            return re.sub(r'%(\d)', lambda n: values[int(n.group(1)) - 1] if int(n.group(1)) <= len(values) else n.group(0),
                          translation)
    return None


def _joined(parts, mark, code):
    """Each part translated; a message that has the mark inside takes up to three parts. [(text, found)]"""
    out, i = [], 0
    while i < len(parts):
        for n in range(1, min(3, len(parts) - i) + 1):
            piece = mark.join(parts[i:i + n])
            got = _by_template(piece, code)
            if got is None and mark == '; ':          # "; %d own lines ...": the note with its mark
                got = _by_template(mark + piece, code)
                got = got[len(mark):] if got is not None and got.startswith(mark) else None
            if got is None and mark == '; ' and piece.endswith('.') and i + n == len(parts):
                got = _by_template(mark + piece[:-1], code)      # the last note, with the full stop of the message
                got = got[len(mark):] + '.' if got is not None and got.startswith(mark) else None
            if got is not None:
                break
        else:
            n, piece = 1, parts[i]
            got = translate_message(piece, code)
            out.append((_units(got, code), got != piece or not re.search('[A-Za-z]{2}', piece)))
            i += 1
            continue
        out.append((got, True))
        i += n
    return out


def translate_message(text, code=None):
    """A message of the program code in the language of the window. An English
    message that has no translation is returned as it is. The values inside
    (names, numbers, parts of other messages) are translated the same way."""
    code = code or _STATE['code'] or DEFAULT
    if code == DEFAULT or not isinstance(text, str) or not text:
        return text
    got = _by_template(text, code)
    if got is not None:
        return got
    if ' \u00b7 ' in text:                 # the parts of a calibration line
        return ' \u00b7 '.join(_units(translate_message(part, code), code) for part in text.split(' \u00b7 '))
    if '; ' in text:                       # a message with a note after it (V23.2)
        parts = _outside(text, '; ')
        if len(parts) == 1:                # all of them inside parentheses
            parts = text.split('; ')
        return '; '.join(got for got, _ in _joined(parts, '; ', code))
    if ' | ' in text:                      # the warnings of a file in front of its message ("Opened a.csv")
        return ' | '.join(translate_message(part, code) for part in text.split(' | '))
    if ', ' in text:                       # 27.12.2026: a list of notes, only when every one is known
        parts = _outside(text, ', ')
        parts = _joined(parts, ', ', code) if len(parts) > 1 else []     # one part: the commas are in parentheses
        if parts and all(found for _, found in parts):
            return ', '.join(got for got, _ in parts)
    if '\n' in text:                       # several lines (the watchdog, the long hints)
        return '\n'.join(translate_message(line, code) for line in text.split('\n'))
    return text


def _elf_hash(data):
    """The hash of a text in a .qm file (elfHash of qtranslator.cpp)."""
    h = 0
    for byte in data:
        h = ((h << 4) + byte) & 0xffffffff
        g = h & 0xf0000000
        if g:
            h ^= g >> 24
        h &= ~g & 0xffffffff
    return h or 1


_QM_MAGIC = bytes.fromhex('3cb86418caef9c95cd211cbf60a1bddd')


def qm_data(texts):
    """{English text: translation} in the format of Qt's own .qm files (what lrelease writes):
    a table of hashes and the messages. No context is written, so a text has the same
    translation in every QML file, as in the catalog. An empty translation is left out."""
    messages, table = bytearray(), []
    for source, translation in texts.items():
        if not translation:
            continue
        key, value = source.encode('utf-8'), translation.encode('utf-16-be')
        table.append((_elf_hash(key), len(messages)))
        messages += b'\x03' + struct.pack('>I', len(value)) + value       # Tag_Translation
        messages += b'\x06' + struct.pack('>I', len(key)) + key           # Tag_SourceText
        messages += b'\x01'                                              # Tag_End
    hashes = b''.join(struct.pack('>II', *row) for row in sorted(table))
    return (_QM_MAGIC + b'\x42' + struct.pack('>I', len(hashes)) + hashes
            + b'\x69' + struct.pack('>I', len(messages)) + bytes(messages))


def catalog_translator(texts):
    """qsTr() asks this translator. A text it does not know shows in English.

    17.12.2026: it was a QTranslator written in Python. Qt asks for translations from its own
    QML loader thread too (the text of a system error, for example); such a question needed the
    lock of Python, and when the window thread held that lock while it waited for the loader,
    both waited for ever: the window froze. Seen in the tests in Belarusian, for which Qt has no
    translations of its own that would have answered first. Now Qt reads the catalog itself."""
    translator = QtCore.QTranslator()
    data = qm_data(texts)
    if not translator.load(data):
        logger.error('the translations were not accepted by Qt, the window stays English')
    translator._data = data             # Qt does not copy it
    return translator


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
        _STATE['translator'] = catalog_translator(texts)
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
    # the first question to a translator goes through PySide, which then remembers that Python has
    # nothing to add: ask it here, in the window thread
    QtCore.QCoreApplication.translate('', 'Cancel')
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
