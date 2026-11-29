"""AGENTS.md and docs/ARCHITECTURE.md must not go stale (V23, stage 0)."""
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AGENTS = os.path.join(ROOT, 'AGENTS.md')
ARCHITECTURE = os.path.join(ROOT, 'docs', 'ARCHITECTURE.md')
LIMITS = {AGENTS: 120, ARCHITECTURE: 150}
TOP = ('wwb_scanner/', 'tests/', 'tools/', 'drivers/', 'docs/')

pytestmark = pytest.mark.skipif(not os.path.exists(os.path.join(ROOT, 'setup.cfg')),
                                reason='repository layout only')


def _read(path):
    with open(path, encoding='utf-8') as fh:
        return fh.read()


def _paths(text):
    """The paths in `back quotes` that start with a folder of the repository."""
    found = set()
    for code in re.findall(r'`([^`\n]+)`', text):
        for word in code.split():
            if word.startswith(TOP):
                found.add(word)
    return found


@pytest.mark.parametrize('doc', list(LIMITS), ids=os.path.basename)
def test_docs_paths_exist(doc):
    import glob
    paths = _paths(_read(doc))
    assert paths, 'no path found in %s' % doc
    # reports appear stage by stage
    paths = {p for p in paths if p != 'docs/reports/'}
    missing = sorted(p for p in paths if not glob.glob(os.path.join(ROOT, p)))
    assert not missing, missing


@pytest.mark.parametrize('doc', list(LIMITS), ids=os.path.basename)
def test_docs_paths_length_of_the_document(doc):
    assert len(_read(doc).splitlines()) <= LIMITS[doc]


def test_docs_paths_every_module_is_in_the_map():
    text = _read(ARCHITECTURE)
    modules = []
    for folder, _, files in os.walk(os.path.join(ROOT, 'wwb_scanner')):
        modules += [os.path.relpath(os.path.join(folder, f), ROOT).replace(os.sep, '/')
                    for f in files if f.endswith('.py')]
    assert modules
    missing = sorted(m for m in modules if '`%s`' % m not in text)
    assert not missing, missing


def test_docs_paths_claude_md_imports_agents_md():
    assert _read(os.path.join(ROOT, 'CLAUDE.md')).split() == ['@AGENTS.md']
