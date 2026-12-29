"""29.12.2026 (audit S-2): the library built for Linux and macOS has the two patches of the Windows
scanner-v10 (no bias tee after a failed USB read; failed register writes are counted)."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_the_cmake_build_applies_the_v10_patches():
    with open(os.path.join(ROOT, 'drivers', 'rtlsdr-scanner-v8', 'CMakeLists.txt'), encoding='utf-8') as fh:
        cmake = fh.read()
    assert '../rtlsdr-scanner-v10/source/patches/001[12]-*.patch' in cmake
    assert 'patches of scanner-v8 + scanner-v10' in cmake
    assert 'rtlsdr_get_write_failures' in cmake         # a source folder without them is refused
    folder = os.path.join(ROOT, 'drivers', 'rtlsdr-scanner-v10', 'source', 'patches')
    names = sorted(n for n in os.listdir(folder) if n.startswith(('0011-', '0012-')))
    assert len(names) == 2
