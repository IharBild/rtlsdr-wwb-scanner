"""The run-time library of Microsoft Visual C++ and the portable Windows build (30.12.2026).

Python, Qt and NumPy need msvcp140.dll, vcruntime140.dll and their neighbours. GPL v2 (section 3) lets a program
use such a library of the system without its source code, unless "that component itself accompanies the
executable". So the build brings none of these files (contents.py leaves them out) and uses those of the
Microsoft Visual C++ Redistributable, which the user installs once per PC.

* ``with_system_names()``: the wheel of NumPy has its own msvcp140 under a name like msvcp140-<32 digits>.dll, and
  its modules ask for that name; in the build they ask for msvcp140.dll;
* ``needs()`` and ``write_needs()``: which of the files the finished program asks for and how new they have to be.
  launcher.py reads this list and tells the user what is missing before Qt or NumPy fail.
"""
import os
import re

# the name in the table of imports of a PE file ends with a zero byte
_RENAMED = re.compile(rb'(?P<name>(?:msvcp|vcruntime|concrt|vcomp)\d+(?:_\w+?)?)-[0-9a-f]{32}\.dll(?=\0)', re.I)
_ASKED = re.compile(rb'(?<![\w-])(?:msvcp|vcruntime|concrt|vcomp|vcamp|vccorlib)140(?:_\w+)?\.dll(?=\0)', re.I)

NEEDS = 'visual_cpp.txt'            # in _internal, read by launcher.py
SHORTCUT = 'Install Microsoft Visual C++.url'
# "latest v14, x64", learn.microsoft.com/cpp/windows/latest-supported-vc-redist (30.12.2026)
VERSION_MARK = '@VISUAL_CPP@'       # in README_PORTABLE.txt: the version comes from the files of the build
DOWNLOAD = 'https://aka.ms/vc14/vc_redist.x64.exe'


def with_system_names(data):
    """The bytes of a DLL or .pyd with msvcp140-<32 digits>.dll turned into msvcp140.dll (as long as before)."""
    return _RENAMED.sub(lambda m: (m.group('name') + b'.dll').ljust(len(m.group(0)), b'\0'), data)


def use_system_names(binaries, folder):
    """The list ``binaries`` of PyInstaller with copies (in ``folder``) in place of the files that ask for a
    renamed library."""
    out = []
    for n, (dest, src, kind) in enumerate(binaries):
        if dest.lower().endswith(('.pyd', '.dll')):
            with open(src, 'rb') as fh:
                data = fh.read()
            changed = with_system_names(data)
            if changed != data:
                os.makedirs(folder, exist_ok=True)
                src = os.path.join(folder, '%d-%s' % (n, os.path.basename(src)))
                with open(src, 'wb') as fh:
                    fh.write(changed)
                print('asks for the Visual C++ library of the system now: %s' % dest)
        out.append((dest, src, kind))
    return out


def asks_for_renamed(data):
    return _RENAMED.search(data) is not None


def linker_version(data):
    """(14, 44) of a PE file, the version of the tools that made it; None for another file."""
    if data[:2] != b'MZ' or len(data) < 64:
        return None
    pe = int.from_bytes(data[60:64], 'little')
    if data[pe:pe + 4] != b'PE\0\0':
        return None
    return data[pe + 26], data[pe + 27]


def needs(folder):
    """((14, 44), ['msvcp140.dll', ...]): the installed library must not be older than the tools the files of the
    program were made with (Microsoft: "the same or later")."""
    newest, asked = (14, 0), set()
    for where, _, names in os.walk(folder):
        for name in names:
            if name.lower().endswith(('.dll', '.pyd', '.exe')):
                with open(os.path.join(where, name), 'rb') as fh:
                    data = fh.read()
                found = {f.decode('ascii').lower() for f in _ASKED.findall(data)}
                if found:
                    asked |= found
                    version = linker_version(data)
                    if version is not None and version[0] == 14:
                        newest = max(newest, version)
    return newest, sorted(asked)


def readme(text, version):
    """README_PORTABLE.txt with the version this build needs."""
    if VERSION_MARK not in text:
        raise ValueError('README_PORTABLE.txt does not say %s' % VERSION_MARK)
    return text.replace(VERSION_MARK, '%d.%d' % version)


def write_needs(app):
    """_internal/visual_cpp.txt and the shortcut to the download of Microsoft next to the exe."""
    version, names = needs(app)
    with open(os.path.join(app, '_internal', NEEDS), 'w', encoding='ascii', newline='\n') as fh:
        fh.write('\n'.join(['%d.%d' % version] + names) + '\n')
    with open(os.path.join(app, SHORTCUT), 'w', encoding='ascii', newline='\r\n') as fh:
        fh.write('[InternetShortcut]\nURL=%s\n' % DOWNLOAD)
    return version, names
