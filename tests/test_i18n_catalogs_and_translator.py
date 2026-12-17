"""V23.1: the language of the window (owner's request, 02.12.2026).

English is the language of the program; Russian, Polish, Ukrainian and
Belarusian are translations. Names of the languages are written in English;
Belarusian is shown with the code BEL (not BE). A text without a translation
shows in English: a missing line must never leave an empty button."""
import re
from pathlib import Path

import pytest

from wwb_scanner.ui.pyside import i18n

QML = Path(i18n.__file__).resolve().parent / 'qml'
TRANSLATED = ['rus', 'pol', 'ukr', 'bel']
QSTR = re.compile(r'qsTr\(\s*"((?:[^"\\]|\\.)*)"\s*\)')


def unescape(text):
    """The text of a QML string literal as the program sees it."""
    def one(m):
        code = m.group(1)
        if code[0] == 'u' and len(code) == 5:
            return chr(int(code[1:], 16))
        return {'n': '\n', 't': '\t'}.get(code, code)
    return re.sub(r'\\(u[0-9a-fA-F]{4}|.)', one, text)


def qml_texts():
    found = {}
    for path in sorted(QML.glob('*.qml')):
        for text in QSTR.findall(path.read_text(encoding='utf-8')):
            found.setdefault(unescape(text), path.name)
    return found


def test_the_languages_and_their_names():
    assert [code for code, _ in i18n.LANGUAGES] == ['eng', 'rus', 'pol', 'ukr', 'bel']
    assert i18n.label('eng') == 'English (ENG)'
    assert i18n.label('bel') == 'Belarusian (BEL)'
    assert i18n.label('ukr') == 'Ukrainian (UKR)'
    assert i18n.DEFAULT == 'eng'


def test_every_text_of_the_window_is_translated_into_every_language():
    texts = qml_texts()
    assert len(texts) >= 130
    for code in TRANSLATED:
        catalog = i18n.catalog(code)
        missing = sorted(t for t in texts if not catalog.get(t))
        assert not missing, '%s: no translation of %r' % (code, missing)


def test_a_catalog_has_no_old_texts():
    texts = qml_texts()
    for code in TRANSLATED:
        stale = sorted(t for t in i18n.catalog(code) if t not in texts)
        assert not stale, '%s: not in any window any more: %r' % (code, stale)


@pytest.mark.parametrize('code', TRANSLATED)
def test_the_shortcut_letter_survives_the_translation(code):
    # "&File" -> one "&" in the translation too (Alt+letter of the menu)
    catalog = i18n.catalog(code)
    for text in qml_texts():
        assert text.count('&') == catalog[text].count('&'), (code, text, catalog[text])
        assert text.count('...') == catalog[text].count('...'), (code, text, catalog[text])
        # %1 %2: the numbers and names the program puts in; none may get lost
        assert sorted(re.findall(r'%\d', text)) == sorted(re.findall(r'%\d', catalog[text])), (code, text)
        assert text.count('\n') == catalog[text].count('\n'), (code, text)


def test_translator_gives_the_translation_or_nothing(qapp_noui=None):
    tr = i18n.catalog_translator({'&File': '&Файл', 'empty': ''})
    assert tr.translate('main', '&File', None, -1) == '&Файл'
    assert tr.translate('other', '&File') == '&Файл'               # the catalog knows no contexts
    assert not tr.translate('main', 'No such text', None, -1)       # Qt shows the English text
    assert not tr.translate('main', 'empty')


@pytest.mark.parametrize('code', TRANSLATED)
def test_qt_reads_every_text_of_the_catalog(code):
    catalog = i18n.catalog(code)
    tr = i18n.catalog_translator(catalog)
    assert [k for k, v in catalog.items() if tr.translate('x', k) != v] == []


def test_the_translator_is_not_python_code():
    """17.12.2026: Qt asks translators from its QML loader thread. One written in Python needs the
    lock of Python there; the window thread can hold it while it waits for the loader: a freeze
    for ever (Belarusian, at the start of a scan)."""
    from wwb_scanner.ui.pyside.qt import QtCore
    assert type(i18n.catalog_translator({'a': 'b'})) is QtCore.QTranslator


def test_unknown_language_is_english():
    assert i18n.catalog('xyz') == {}
    assert i18n.catalog('eng') == {}
    assert i18n.normalize('RUS') == 'rus'
    assert i18n.normalize('bel') == 'bel'
    assert i18n.normalize('be') == 'eng'          # BEL is the code; "be" is not accepted
    assert i18n.normalize(None) == 'eng'
    assert i18n.normalize('') == 'eng'


def test_every_qstr_in_the_window_is_one_plain_string():
    # qsTr(<expression>) can not be checked here and can not be translated by
    # a catalog: every call is one string literal ("...%1..." with .arg())
    bad = []
    for path in sorted(QML.glob('*.qml')):
        for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
            for call in re.finditer(r'qsTr\(', line):
                if not QSTR.match(line, call.start()):
                    bad.append('%s:%d' % (path.name, number))
    assert not bad, bad


def test_no_new_visible_text_without_qstr():
    # a text a person reads must go through qsTr(); symbols, numbers and
    # names of file formats are not texts
    literal = re.compile(r"""(?<![\w.])(?:text|title|placeholderText|ToolTip\.text)\s*:\s*(['"])(.*)\1""")
    bad = []
    for path in sorted(QML.glob('*.qml')):
        for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
            if 'ListElement' in line:           # theme names: shown through ThemeSelectPopup.shownNames
                continue
            for m in literal.finditer(line):
                if re.search(r'[A-Za-z]{2}', re.sub(r'\\u[0-9a-fA-F]{4}', '', m.group(2))):
                    bad.append('%s:%d %s' % (path.name, number, m.group(0)[:60]))
    assert not bad, bad
