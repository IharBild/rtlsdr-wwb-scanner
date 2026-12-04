"""V23.2: the WSM export asks before it writes a scan with gaps.

WSM has no "not scanned" mark (owner, 04.12.2026): a gap is written as OCCUPIED
and everything outside the file counts as free in WSM. A line in the status
line is seen for a few seconds only, so the export dialog shows the ranges and
asks for a confirmation."""
import os

import numpy as np
import pytest

from wwb_scanner.file_handlers import exporters as E
from wwb_scanner.scan_objects.spectrum import Spectrum


def _spectrum(f_khz, db=-100.):
    sp = Spectrum()
    sp.name = 'scan'
    f = np.asarray(f_khz, float) / 1000.
    sp.add_sample_set(frequency=f, dbFS=np.full(f.size, db))
    return sp


def _gap_scan():
    f = np.r_[np.arange(626000, 627001, 25), np.arange(627200, 628001, 25)]
    return _spectrum(f)


def test_a_scan_without_gaps_has_no_unmeasured_spans():
    assert E.wsm_unmeasured_spans(_spectrum(np.arange(626000, 628001, 25))) == []


def test_a_gap_is_reported_as_a_span_in_mhz():
    assert E.wsm_unmeasured_spans(_gap_scan()) == [(627.025, 627.175)]


def test_the_spans_do_not_change_the_scan():
    sp = _gap_scan()
    before = sp.sample_data['frequency'].copy(), sp.sample_data['dbFS'].copy()
    E.wsm_unmeasured_spans(sp)
    assert np.array_equal(sp.sample_data['frequency'], before[0])
    assert np.array_equal(sp.sample_data['dbFS'], before[1])


def test_an_empty_scan_has_no_spans_and_no_error():
    assert E.wsm_unmeasured_spans(Spectrum()) == []


@pytest.fixture
def graph():
    pytest.importorskip('PySide6')
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from wwb_scanner.ui.pyside import graph as g
    return g


def test_the_window_gives_the_ranges_for_the_dialog(graph):
    gd = graph.SpectrumGraphData()
    gd.spectrum = _gap_scan()
    assert gd.wsmGapSummary() == '627.025-627.175'


def test_the_window_gives_an_empty_text_when_nothing_is_missing(graph):
    gd = graph.SpectrumGraphData()
    gd.spectrum = _spectrum(np.arange(626000, 628001, 25))
    assert gd.wsmGapSummary() == ''


def test_the_window_gives_an_empty_text_without_a_scan(graph):
    assert graph.SpectrumGraphData().wsmGapSummary() == ''


def test_many_ranges_are_cut_after_four(graph):
    f = np.concatenate([np.arange(626000 + 1000 * k, 626000 + 1000 * k + 801, 25)
                        for k in range(7)])
    gd = graph.SpectrumGraphData()
    gd.spectrum = _spectrum(f)
    text = gd.wsmGapSummary()
    assert text.count('-') == 4 and text.endswith('...')
