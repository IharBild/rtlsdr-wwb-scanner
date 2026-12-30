"""The manuals (quick start, "how and what we measure") travel with the
program in five languages and open from the Help menu (owner's request,
06.12.2026)."""
import os
import re

import pytest

import wwb_scanner
pytest.importorskip("wwb_scanner.ui.pyside.qt")
from wwb_scanner.ui.pyside import i18n
from tests.test_v2215_window import _WINDOW, _child

PKG = os.path.dirname(os.path.abspath(wwb_scanner.__file__))
ROOT = os.path.dirname(PKG)
FOLDERS = {'eng': 'en', 'rus': 'ru', 'pol': 'pl', 'ukr': 'uk', 'bel': 'be'}
NAMES = ('quick-start', 'measurement')


def test_every_language_has_both_manuals_in_the_package():
    assert set(FOLDERS) == {code for code, _ in i18n.LANGUAGES}
    for code, folder in FOLDERS.items():
        for name in NAMES:
            path = os.path.join(PKG, 'manual', folder, name + '.md')
            assert os.path.isfile(path), path
            assert i18n.manual_text(code, name) == open(path, encoding='utf-8').read()
            assert len(i18n.manual_text(code, name)) > 3000


def test_manual_text_falls_back_to_english_and_never_raises():
    english = i18n.manual_text('eng', 'quick-start')
    assert english.startswith('# Quick start')
    assert i18n.manual_text('xyz', 'quick-start') == english
    assert i18n.manual_text('rus', 'quick-start') != english
    assert i18n.manual_text('rus', 'no-such-manual') == ''
    assert i18n.manual_text('rus', '../README') == ''      # a name, never a path


def test_links_between_manual_pages_and_to_the_web_only():
    # in the window a link is either one of the two pages or a web address
    for folder in FOLDERS.values():
        for name in NAMES:
            text = open(os.path.join(PKG, 'manual', folder, name + '.md'), encoding='utf-8').read()
            for link in re.findall(r'\]\(([^)]+)\)', text):
                assert link.startswith('https://') or link in ('quick-start.md', 'measurement.md'), (folder, name, link)


def test_the_manuals_belong_to_this_version():
    """They said 23.1.1 in V23.2 and V23.2.1, and their install command took that old version."""
    version = re.search(r'^version = (\S+)', open(os.path.join(ROOT, 'setup.cfg'), encoding='utf-8').read(), re.M).group(1)
    tag = 'v' + (version[:-2] if version.endswith('.0') else version)
    for folder in FOLDERS.values():
        for name in NAMES:
            text = open(os.path.join(PKG, 'manual', folder, name + '.md'), encoding='utf-8').read()
            assert '**%s**' % version in text, (folder, name)
            assert set(re.findall(r'refs/tags/(\S+?)\.zip', text)) <= {tag}, (folder, name)
        assert 'max-hold' not in text.lower(), folder          # measurement: the program has Max hold


def test_the_manuals_are_in_the_package_data_and_the_sdist():
    cfg = open(os.path.join(ROOT, 'setup.cfg'), encoding='utf-8').read()
    assert 'manual/*/*.md' in cfg
    assert 'recursive-include wwb_scanner/manual *.md' in open(os.path.join(ROOT, 'MANIFEST.in'), encoding='utf-8').read()


def test_readme_links_point_at_existing_manuals():
    text = open(os.path.join(ROOT, 'README.md'), encoding='utf-8').read()
    links = re.findall(r'\]\((wwb_scanner/manual/[^)]+)\)', text)
    assert len(links) >= 10
    for link in links:
        assert os.path.isfile(os.path.join(ROOT, link)), link


_HELP = _WINDOW + r'''
lang = named('language')[0]

def titles():
    return [m.property('title') for m in win.findChildren(QtCore.QObject)
            if 'Menu' in m.metaObject().className() and m.property('title')]

assert '&Help' in titles()
dialog = named('manualDialog')[0]
assert not dialog.property('visible')

dialog.metaObject().invokeMethod(dialog, 'show', QtCore.Q_ARG('QVariant', 'quick-start'))
pump(0.5)
assert dialog.property('visible')
body = dialog.property('body')
assert body.startswith('# Quick start') and 'DC voltage' in body
label = [o for o in win.findChildren(QtCore.QObject, 'manualText')][0]
assert label.property('contentHeight') > 1000

# the second page, by a link inside the manual
dialog.metaObject().invokeMethod(dialog, 'openLink', QtCore.Q_ARG('QVariant', 'measurement.md'))
pump(0.3)
assert dialog.property('page') == 'measurement'
assert dialog.property('body').startswith('# How and what we measure')

# the language of the window is the language of the manual, at once
lang.select('rus')
pump(0.3)
assert dialog.property('body').startswith('# Как и что измеряем'), dialog.property('body')[:40]
dialog.metaObject().invokeMethod(dialog, 'show', QtCore.Q_ARG('QVariant', 'quick-start'))
pump(0.3)
assert dialog.property('body').startswith('# Быстрый старт')
lang.select('bel')
pump(0.3)
assert dialog.property('body').startswith('# Хуткі старт')
print('child ok', flush=True)
'''


def test_the_help_menu_opens_the_manual_in_the_language_of_the_window(tmpdir):
    _child(_HELP, tmpdir)


def test_html_of_a_manual_keeps_tables_and_links_readable():
    pytest.importorskip('PySide6.QtGui')
    from wwb_scanner.ui.pyside.qt import QtGui
    QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])
    dark = i18n.manual_html('rus', 'quick-start', True)
    light = i18n.manual_html('rus', 'quick-start', False)
    assert '<table' in dark and 'href="https://zadig.akeo.ie/"' in dark
    assert 'color:#0000ff' not in dark and 'color:#5db0ff' in dark
    assert 'color:#0b57d0' in light and 'color:#5db0ff' not in light


# ------------------------------------------------------------- Help > About (30.12.2026, GPL v2)

_ABOUT = _WINDOW + r'''
lang = named('language')[0]
about = named('aboutDialog')[0]
assert not about.property('visible')
ui_main.set_app_version(app, '9.8.7')
about.metaObject().invokeMethod(about, 'open')
pump(0.5)
assert about.property('visible')
text = lambda name: str(named(name)[0].property('text'))
assert '9.8' in text('aboutVersion'), text('aboutVersion')
assert 'Matthew Reid' in text('aboutAuthors') and 'IharBild' in text('aboutAuthors')
assert 'version 2' in text('aboutLicence') and 'no warranty' in text('aboutLicence')
assert 'github.com/IharBild/' in text('aboutSource') and 'github.com/nocarryr/' in text('aboutOriginal')
lang.select('rus')
pump(0.3)
assert 'Гарантий нет' in text('aboutLicence')
print('child ok', flush=True)
'''


def test_the_window_says_whose_program_it_is_and_under_which_licence(tmpdir):
    _child(_ABOUT, tmpdir)


def test_files_of_the_original_program_say_that_they_were_changed():
    """GPL v2, section 2 a: "prominent notices stating that you changed the files and the date of any change"."""
    for name in ('wwb_scanner/scanner/main.py', 'wwb_scanner/scan_objects/spectrum.py', 'wwb_scanner/ui/pyside/graph.py',
                 'wwb_scanner/ui/pyside/qml/main.qml', 'wwb_scanner/ui/pyside/qml/Graph.qml', 'setup.py'):
        path = os.path.join(ROOT, *name.split('/'))
        if not os.path.exists(path):        # qa-kit
            continue
        with open(path, encoding='utf-8') as f:
            first, second = f.readline(), f.readline()
        assert re.search(r'Matthew Reid\. Changed since 2026-\d\d-\d\d by IharBild', first), name
        assert second.strip().endswith('SPDX-License-Identifier: GPL-2.0-only'), name
