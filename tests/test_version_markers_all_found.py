"""qa_pc PC2 / SA1: every version marker of tools/qa_common.py is found in the program (31.12.2026: V15 was not)."""
import os
import sys

import wwb_scanner

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import qa_common


def test_every_version_marker_is_found():
    pkg = os.path.dirname(os.path.abspath(wwb_scanner.__file__))
    assert [v for v, ok in qa_common.installed_versions(pkg) if not ok] == []
