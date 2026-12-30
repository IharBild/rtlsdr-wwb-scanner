"""The portable Windows build brings no library of Microsoft (GPL v2, section 3) and asks for the Visual C++
Redistributable of the PC (tools/portable/msvc.py, launcher.py; 30.12.2026)."""
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORTABLE = os.path.join(ROOT, 'tools', 'portable')

if not os.path.isdir(PORTABLE):                     # qa-kit: no repository files
    pytest.skip('repository layout only', allow_module_level=True)


def _module(name):
    sys.path.insert(0, PORTABLE)
    try:
        return __import__(name)
    finally:
        sys.path.remove(PORTABLE)


contents, launcher, msvc = _module('contents'), _module('launcher'), _module('msvc')
RENAMED = b'msvcp140-a4c2229bdc2a2a630acdc095b4d86008.dll'          # numpy 2.6.0 for Windows


def _pe(linker=(14, 44), body=b''):
    head = bytearray(b'MZ' + bytes(62))
    head[60] = 64
    return bytes(head) + b'PE\0\0' + bytes(22) + bytes(linker) + body


@pytest.mark.parametrize('path', [
    '_internal/VCRUNTIME140.dll', '_internal/vcruntime140_1.dll', 'PySide6/MSVCP140.dll', 'PySide6/msvcp140_1.dll',
    'PySide6/msvcp140_codecvt_ids.dll', 'shiboken6/concrt140.dll', 'shiboken6/vcomp140.dll', 'PySide6/vcamp140.dll',
    'numpy.libs/' + RENAMED.decode(), 'ucrtbase.dll', 'api-ms-win-crt-runtime-l1-1-0.dll', 'msvcr100.dll',
    'mfc140u.dll', 'd3dcompiler_47.dll'])
def test_libraries_of_microsoft_stay_out(path):
    assert 'Microsoft' in contents.why_not(path)


def test_other_libraries_are_not_taken_for_those_of_microsoft():
    for path in ('numpy.libs/scipy_openblas_64-741ecb88fe06ba79bde4f626bc72b069.dll', 'python315.dll',
                 'rtlsdr.dll', 'libffi-8.dll', 'msvc.py', 'PySide6/Qt6Core.dll'):
        assert contents.why_not(path) == '', path


def test_a_module_that_asked_for_the_renamed_library_asks_for_the_one_of_the_system():
    data = _pe(body=b'KERNEL32.dll\0' + RENAMED + b'\0VCRUNTIME140.dll\0tail')
    changed = msvc.with_system_names(data)
    assert len(changed) == len(data)
    assert b'KERNEL32.dll\0msvcp140.dll\0' in changed and changed.endswith(b'\0VCRUNTIME140.dll\0tail')
    assert msvc.asks_for_renamed(data) and not msvc.asks_for_renamed(changed)
    assert msvc.with_system_names(changed) == changed


def test_only_modules_that_need_it_are_copied(tmp_path):
    (tmp_path / 'a.pyd').write_bytes(_pe(body=RENAMED + b'\0'))
    (tmp_path / 'b.pyd').write_bytes(_pe(body=b'python315.dll\0'))
    got = msvc.use_system_names([(n, str(tmp_path / n), 'EXTENSION') for n in ('a.pyd', 'b.pyd')],
                                str(tmp_path / 'work'))
    assert [g[0] for g in got] == ['a.pyd', 'b.pyd'] and got[1][1] == str(tmp_path / 'b.pyd')
    with open(got[0][1], 'rb') as f:
        assert f.read().startswith(b'MZ')
    assert (tmp_path / 'a.pyd').read_bytes() == _pe(body=RENAMED + b'\0')          # the installed file is as it was


def test_a_build_with_a_library_nobody_brings_is_stopped(tmp_path):
    (tmp_path / 'x.pyd').write_bytes(_pe(body=RENAMED + b'\0'))
    assert contents.problems(str(tmp_path)) == [
        'x.pyd: asks for a renamed Visual C++ library that is not in the build']


def test_the_build_says_what_the_pc_needs(tmp_path):
    internal = tmp_path / '_internal'
    internal.mkdir()
    (internal / 'Qt6Core.dll').write_bytes(_pe((14, 44), b'MSVCP140.dll\0MSVCP140_1.dll\0VCRUNTIME140.dll\0'))
    (internal / 'python315.dll').write_bytes(_pe((14, 42), b'VCRUNTIME140.dll\0'))
    (internal / 'rtlsdr.dll').write_bytes(_pe((2, 41), b'msvcrt.dll\0'))
    msvc.write_needs(str(tmp_path))
    assert (internal / msvc.NEEDS).read_text().split() == ['14.44', 'msvcp140.dll', 'msvcp140_1.dll',
                                                          'vcruntime140.dll']
    assert msvc.DOWNLOAD in (tmp_path / msvc.SHORTCUT).read_text()
    assert launcher.VISUAL_CPP == msvc.DOWNLOAD


@pytest.fixture
def base(tmp_path):
    (tmp_path / msvc.NEEDS).write_text('14.44\nmsvcp140.dll\nvcruntime140.dll\n')
    return str(tmp_path)


@pytest.mark.parametrize('version', [(14, 44), (14, 50), (15, 0), (0, 0)])       # (0, 0): the file does not say
def test_a_pc_with_the_library_starts_without_a_question(base, version):
    assert launcher.visual_cpp_problem(base, lambda name: version) is None


def test_a_missing_library_is_named_and_the_program_does_not_start(base):
    text, may_start = launcher.visual_cpp_problem(base, {'vcruntime140.dll': (14, 44)}.get)
    assert not may_start and 'Not found on this PC: msvcp140.dll.' in text
    assert '14.44' in text and msvc.DOWNLOAD in text


def test_an_old_library_is_a_warning(base):
    text, may_start = launcher.visual_cpp_problem(base, lambda name: (14, 29))
    assert may_start and 'msvcp140.dll 14.29' in text


def test_a_build_without_the_list_starts(tmp_path):
    assert launcher.visual_cpp_problem(str(tmp_path), lambda name: None) is None
    (tmp_path / msvc.NEEDS).write_text('')
    assert launcher.visual_cpp_problem(str(tmp_path), lambda name: None) is None


def test_selftest_does_not_open_a_window_that_nobody_closes(base, monkeypatch, capsys):
    monkeypatch.setattr(launcher, 'visual_cpp_problem', lambda b: ('text of the problem', False))
    assert launcher.check_visual_cpp(base, ['--selftest', 'out.txt']) is False
    assert 'text of the problem' in capsys.readouterr().err


@pytest.mark.skipif(sys.platform != 'win32', reason='reads a DLL of Windows')
def test_the_version_of_an_installed_library_is_read():
    version = launcher.installed_version('kernel32.dll')
    assert version and version[0] >= 6
    assert launcher.installed_version('no_such_library_140.dll') is None


def test_the_readme_tells_about_the_package_in_both_languages():
    with open(os.path.join(PORTABLE, 'README_PORTABLE.txt'), encoding='utf-8') as f:
        text = f.read()
    assert text.count(msvc.DOWNLOAD) == 2 and text.count(msvc.VERSION_MARK) == 2
    done = msvc.readme(text, (14, 52))
    assert done.count(' 14.52 ') == 2 and msvc.VERSION_MARK not in done
    assert text.count('"%s"' % msvc.SHORTCUT[:-len('.url')]) == 2
