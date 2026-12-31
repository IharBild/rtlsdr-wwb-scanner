"""V23, stage 10: the version number and what the documents say about it."""
import configparser
import os
import pytest
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(ROOT, 'tools'))
import qa_common   # noqa: E402


def read(*parts):
    with open(os.path.join(ROOT, *parts), encoding='utf-8') as fh:
        return fh.read()


def test_version():
    cfg = configparser.ConfigParser()
    cfg.read(os.path.join(ROOT, 'setup.cfg'), encoding='utf-8')
    assert cfg['metadata']['version'] == '23.7.0'


def test_marker_of_the_version():
    release, path, text = qa_common.MARKERS[-1]
    assert release == 'V23.7'
    assert text in read('wwb_scanner', *path.split('/'))


def test_a_manifest_of_the_release():
    latest = qa_common.latest_manifest(os.path.join(ROOT, 'tools'))
    assert os.path.basename(latest) == 'manifest_V23.7.json' and os.path.isfile(latest)


def test_readme_says_what_is_checked():
    text = read('README.md')
    assert 'Current version: **V23.7** (31.12.2026) in the branch `v4-fixes`' in text
    # released: still says what was not checked (Airspy on a device, Mac)
    assert 'Airspy Mini: first tests on one receiver' in text
    assert '**Not checked:** an Airspy on a device' in text
    assert '## Receivers (V23)' in text


def test_changelog_and_drivers():
    assert '## V23.7 ' in read('CHANGELOG.md') and '## V23.6 ' in read('CHANGELOG.md') and '## V23.3 ' in read('CHANGELOG.md')
    assert '## V23.2 ' in read('CHANGELOG.md') and '## V23.1.1' in read('CHANGELOG.md') and '## V23.1 ' in read('CHANGELOG.md') and '## V23.0' in read('CHANGELOG.md')
    drivers = read('drivers', 'README.md')
    assert '## librtlsdr by platform' in drivers
    assert 'cmake -S drivers/rtlsdr-scanner-v8' in drivers


@pytest.mark.skipif(os.name == 'nt', reason='git checks the files out with CRLF on Windows, so their hashes differ')
def test_the_manifest_is_the_tree():
    """17.12.2026 (expert review QA-11): the manifest was kept by hand and did not match the tree in two commits.
    Regenerate it: python tools/make_manifest.py V23.7 (after deleting the __pycache__ folders)."""
    import json
    latest = qa_common.latest_manifest(os.path.join(ROOT, 'tools'))
    files = json.load(open(latest, encoding='utf-8'))['files']
    missing, changed, extra = qa_common.compare_manifest(os.path.join(ROOT, 'wwb_scanner'), files)
    keep = lambda names: [n for n in names if '__pycache__' not in n and not n.endswith('.pyc')]
    assert (keep(missing), keep(changed), keep(extra)) == ([], [], [])
