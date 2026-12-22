"""Python 3.15 starts in UTF-8 mode (PEP 686): ``locale.getpreferredencoding`` then says utf-8 on every
Windows, and a file written in the code page of Windows (cp1251, cp1250...) was read as Latin-1."""
import locale

import pytest

from wwb_scanner.file_handlers import importers

pytestmark = pytest.mark.skipif(not hasattr(locale, 'getencoding'), reason='locale.getencoding is Python 3.11+')


@pytest.fixture
def utf8_mode_on_a_russian_windows(monkeypatch):
    monkeypatch.setattr(locale, 'getpreferredencoding', lambda do_setlocale=True: 'utf-8')
    monkeypatch.setattr(locale, 'getencoding', lambda: 'cp1251')


def test_text_in_the_code_page_is_still_read(utf8_mode_on_a_russian_windows):
    text = u'Receiver;Сцена\n'
    assert importers.decode_text(text.encode('cp1251')) == text
    assert importers.text_encoding(text.encode('cp1251')) == 'cp1251'


def test_utf8_text_is_read_as_utf8(utf8_mode_on_a_russian_windows):
    text = u'Receiver;Сцена\n'
    assert importers.decode_text(text.encode('utf-8')) == text
    assert importers.text_encoding(text.encode('utf-8')) == 'utf-8-sig'
