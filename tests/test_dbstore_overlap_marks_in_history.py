"""V23.2, plan 4.3: the marks "seen by one tile only" come back with a scan from the history,
like the other marks of a scan (image, product, loss, unmeasurable)."""
import sys

import numpy as np

import test_v228 as t228
from wwb_scanner.scan_objects import Spectrum


def test_overlap_marks_come_back_from_the_history(tmpdir):
    st = t228._store(tmpdir)
    s = t228._spectrum()
    s.overlap_marks = [{'f': 470.3, 'delta': 14.2, 'tile': 470.0}]
    eid = st.add_scan(s)
    back = Spectrum.from_json(st.get_scan(eid), eid=eid)
    assert back.overlap_marks == s.overlap_marks


def test_a_scan_without_overlap_marks_has_none_after_the_history(tmpdir):
    st = t228._store(tmpdir)
    eid = st.add_scan(t228._spectrum())
    back = Spectrum.from_json(st.get_scan(eid), eid=eid)
    assert not getattr(back, 'overlap_marks', [])
