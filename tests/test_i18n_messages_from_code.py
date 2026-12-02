"""V23.1: the messages that the program code writes (status line, errors,
calibration texts) show in the language of the window. The log file keeps the
English text; only what the window shows is translated, by the format string
of the code. A message without a translation stays English."""
import ast
import re
from pathlib import Path

import pytest

from wwb_scanner.ui.pyside import i18n

CODE = Path(i18n.__file__).resolve().parents[2]       # .../wwb_scanner
LANGS = ['rus', 'pol', 'ukr', 'bel']
HOLDER = re.compile(r'%%|%[-+# 0]*\d*(?:\.\d+)?[sdfrgi]')


def source_strings():
    found = set()
    for path in CODE.rglob('*.py'):
        if 'translations' in path.parts:
            continue
        try:
            tree = ast.parse(path.read_text(encoding='utf-8'))
        except SyntaxError:
            continue
        found.update(n.value for n in ast.walk(tree)
                     if isinstance(n, ast.Constant) and isinstance(n.value, str))
    return found


def test_the_four_languages_translate_the_same_messages():
    keys = {code: set(i18n.messages(code)) for code in LANGS}
    assert len(keys['rus']) >= 100
    for code in LANGS:
        assert keys[code] == keys['rus'], code


def test_every_message_template_is_still_in_the_code():
    strings = source_strings()
    stale = sorted(t for t in i18n.messages('rus') if t not in strings)
    assert not stale, 'not in the code any more: %r' % stale


@pytest.mark.parametrize('code', LANGS)
def test_the_values_of_a_message_survive_the_translation(code):
    for template, translation in i18n.messages(code).items():
        values = [m for m in HOLDER.findall(template) if m != '%%']
        wanted = sorted(str(i + 1) for i in range(len(values)))
        assert sorted(set(re.findall(r'%(\d)', translation))) == sorted(set(wanted)), (code, template)
        assert translation.strip(), (code, template)
        # a space at the start or the end belongs to the piece that is glued to a message
        assert template[:1] == ' ' or template[:1] == ';' or translation[:1] == translation.lstrip()[:1], (code, template)
        assert (template[:1] == ' ') == (translation[:1] == ' '), (code, template)


def test_a_message_is_translated_with_its_values():
    got = i18n.translate_message('Scan 7 stopped before the first tile: nothing measured', 'rus')
    assert got == 'Скан 7 остановлен до первой плитки: ничего не измерено'
    got = i18n.translate_message('Scan 3 stopped after 12 s at 640.5 MHz (40 of 120 tiles), measured part kept', 'pol')
    assert got == 'Skan 3 zatrzymany po 12 s przy 640.5 MHz (kafli 40 z 120), zmierzona część zachowana'


def test_a_part_inside_a_message_is_translated_too():
    # 'Scan %s done in %.0f s%s%s%s' with the pieces the scanner glues to it
    text = ('Scan 4 done in 55 s, 2 tile(s) without data: the scan has a gap at 600.0 MHz'
            '; 3 own spurs hidden')
    got = i18n.translate_message(text, 'ukr')
    assert got.startswith('Скан 4 завершено за 55 с, плиток без даних: 2')
    got = i18n.translate_message('Overload (signal too strong for the dongle) at 600-610 MHz, '
                                 'up to 3.5 % of samples clipped: lower the gain or move the antenna away from transmitters', 'bel')
    assert got.startswith('Перагрузка (сігнал занадта моцны для донгла) на 600-610 МГц, да 3.5 %')


def test_a_calibration_line_is_translated_part_by_part():
    got = i18n.translate_message('02.12 · 33.8 dB · 89 spurs · 2 outside', 'rus')
    assert got == '02.12 · 33.8 дБ · спуров: 89 · посторонних: 2'


def test_a_message_without_a_translation_stays_english():
    text = 'gain plan failed: one gain for the whole scan'
    for code in LANGS:
        assert i18n.translate_message(text, code) == text
    assert i18n.translate_message('', 'rus') == ''
    assert i18n.translate_message(None, 'rus') is None


def test_english_is_never_changed():
    text = 'Scan 7 stopped before the first tile: nothing measured'
    assert i18n.translate_message(text, 'eng') == text
