"""Versions the builds and installers use (move to the newest versions, 22.12.2026).

constraints.txt pins what was tested; setup.cfg keeps the oldest versions that still work, so that
macOS 12 and 13 (older Qt) and Python 3.11 stay usable.
"""
import configparser
import os
import re
import shutil
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOWS = os.path.join(ROOT, '.github', 'workflows')
pytestmark = pytest.mark.skipif(not os.path.isdir(WORKFLOWS), reason='repository layout only')
PYTHONS = ('3.11', '3.12', '3.13', '3.14', '3.15')


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as fh:
        return fh.read()


def setup_cfg():
    cfg = configparser.ConfigParser()
    cfg.read(os.path.join(ROOT, 'setup.cfg'), encoding='utf-8')
    return cfg


def requirements(text):
    from packaging.requirements import Requirement
    return [Requirement(l.strip()) for l in text.splitlines() if l.strip() and not l.lstrip().startswith('#')]


@pytest.mark.parametrize('python', PYTHONS)
def test_every_dependency_has_one_tested_version_for_each_python(python):
    from packaging.utils import canonicalize_name
    env = {'python_version': python, 'python_full_version': python + '.0', 'sys_platform': 'win32'}
    pins = {}
    for pin in requirements(read('constraints.txt')):
        if pin.marker is None or pin.marker.evaluate(env):
            name = canonicalize_name(pin.name)
            assert name not in pins, name
            version = str(pin.specifier)
            assert version.startswith('=='), str(pin)
            pins[name] = version[2:]
    for need in requirements(setup_cfg()['options']['install_requires']):
        if need.marker is None or need.marker.evaluate(env):
            name = canonicalize_name(need.name)
            assert need.specifier.contains(pins[name]), (name, pins[name], str(need))
    for tool in ('pytest', 'scipy', 'pyinstaller', 'cmake'):
        assert tool in pins, tool


def test_metadata_names_the_license_as_spdx_and_python_315():
    cfg = setup_cfg()
    assert cfg['metadata']['license'] == 'GPL-2.0-only'
    assert 'License ::' not in cfg['metadata']['classifiers']          # refused together with SPDX
    assert 'Programming Language :: Python :: 3.15' in cfg['metadata']['classifiers']
    assert re.search(r'"setuptools>=77[^"]*<\d+"', read('pyproject.toml'))


@pytest.mark.parametrize('workflow', ['v4-fixes.yml', 'portable.yml'])
def test_ci_installs_the_tested_versions_on_current_runners_and_python(workflow):
    text = read('.github', 'workflows', workflow)
    assert 'ubuntu-22.04' not in text and 'windows-2022' not in text
    # Windows (the workflows) and the Mac (install-macos.sh, macOS 14+) run one exact Python
    python = re.search(r'PYTHON_VERSION=(3\.15\.\d+);', read('install-macos.sh')).group(1)
    assert "'%s'" % python in text and "'3.15'" not in text
    installs = [l.strip() for l in text.replace('\\\n', ' ').splitlines()
                if re.search(r'pip install\b', l) and '--upgrade pip' not in l]
    assert installs
    for line in installs:
        assert '-c constraints.txt' in line, line


def test_mac_installer_pins_uv_python_and_the_packages():
    script = read('install-macos.sh')
    assert re.search(r'^UV_VERSION=\d+\.\d+\.\d+$', script, re.M)
    assert 'releases/latest' not in script
    for arch in ('ARM64', 'X86_64'):
        assert re.search(r'^UV_SHA256_%s=[0-9a-f]{64}$' % arch, script, re.M), arch
    assert re.search(r'pip install[^\n]*-c "\$PINS"[^\n]*"\$SRC"', script)
    assert re.search(r'pip install[^\n]*-c "\$PINS"[^\n]*cmake', script)
    assert '"$UV" --version' in script          # an older uv of an earlier install is replaced


@pytest.mark.skipif(sys.platform == 'win32' or not shutil.which('bash'), reason='no real bash')
@pytest.mark.parametrize('macos, python, qt', [(12, '3.13', '6.9.'), (13, '3.14', '6.11.'),
                                               (14, '3.15', '6.12.'), (26, '3.15', '6.12.')])
def test_mac_installer_takes_the_newest_python_and_qt_the_mac_can_run(macos, python, qt):
    function = re.search(r'^pick_versions\(\) \{\n.*?^\}\n', read('install-macos.sh'), re.M | re.S).group(0)
    out = subprocess.run(['bash', '-euc', function + 'pick_versions %d; echo "$PYTHON_VERSION $QT_VERSION"' % macos],
                         stdout=subprocess.PIPE, check=True, universal_newlines=True).stdout.split()
    assert out[0].startswith(python + '.') and out[1].startswith(qt), out
    if macos >= 14:      # the same Qt as the Windows build and CI
        assert 'PySide6-Essentials==%s' % out[1] in read('constraints.txt').replace('pyside6-essentials', 'PySide6-Essentials')
