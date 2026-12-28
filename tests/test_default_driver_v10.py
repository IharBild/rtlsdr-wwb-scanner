"""Owner 28.12.2026, after the run on the V4: scanner-v10 is the default driver on Windows.
Linux and macOS keep the CMake build of scanner-v8."""
import io
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NEW = r'drivers\rtlsdr-scanner-v10\install_dll.py'
OLD = r'drivers\rtlsdr-scanner-v8\install_dll.py'
PAGES = ['README.md', 'docs/INSTALL.md', 'drivers/README.md'] + [
    'wwb_scanner/manual/%s/quick-start.md' % c for c in ('en', 'ru', 'pl', 'uk', 'be')]


def read(path):
    p = os.path.join(ROOT, *path.split('/'))
    if not os.path.exists(p):
        pytest.skip('no %s in this copy' % path)
    with io.open(p, encoding='utf-8') as f:
        return f.read()


@pytest.mark.parametrize('page', PAGES)
def test_the_instructions_install_v10(page):
    text = read(page)
    assert NEW in text and OLD not in text and 'OK - scanner-v8 installed' not in text


def test_the_warning_about_the_stock_library_names_v10():
    from wwb_scanner import scan_dll
    assert NEW in scan_dll.STOCK_WARNING


@pytest.mark.parametrize('lang', ['rus', 'pol', 'ukr', 'bel'])
def test_the_warning_is_still_translated(lang):
    import importlib
    from wwb_scanner import scan_dll
    text = read('wwb_scanner/ui/pyside/translations/%s.py' % lang)
    assert repr(scan_dll.STOCK_WARNING) in text and OLD.replace('\\', '\\\\') not in text


def test_the_portable_build_takes_v10():
    assert "'drivers', 'rtlsdr-scanner-v10', 'x64')" in read('tools/portable/build.py')
    assert 'drivers/rtlsdr-scanner-v10/x64/**' in read('.github/workflows/portable.yml')
