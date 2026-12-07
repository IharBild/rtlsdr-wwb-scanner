"""A mark outside what the scan holds is not a thing to check. Seen on the PC
07.12: "Images replaced ... at 0.000 MHz" in a 0.5-1766 MHz scan - the copy of
a 28.8 MHz line, 28.8 MHz below it, in the part of the first tile that is cut
off the scan."""
import numpy as np
import pytest

from wwb_scanner import scan_summary
from wwb_scanner.scanner.sample_processing import SampleCollection
from test_scan_summary_remarks import make, grid, kinds
from test_v2214_export import _spectrum


class Coll(SampleCollection):
    def _reference_floor_db(self):
        return -100.

    def _sample_rate(self):
        return 2.4e6


@pytest.mark.parametrize('name,kind', [('image_marks', 'images_hidden'), ('product_marks', 'products'),
                                       ('overlap_marks', 'one_tile')])
def test_mark_outside_the_scan_is_not_listed(name, kind):
    f = grid(470, 480)
    outside = [{'f': 0.0, 'hidden': True}, {'f': 481.0, 'hidden': True}]
    s = scan_summary.summarize(make(f, **{name: outside}))
    assert s['remarks'] == [] and s['state'] == 'clean'
    # inside, and just past the end: an image there changed points of the scan
    # (its window), a product or a one-tile mark is not in the scan
    inside = outside + [{'f': 475.0, 'hidden': True}, {'f': 480.1, 'hidden': True}]
    s = scan_summary.summarize(make(f, **{name: inside}))
    want = [475.0, 480.1] if name == 'image_marks' else [475.0]
    assert kinds(s) == [kind] and s['remarks'][0]['freqs'] == want


def test_one_tile_mark_below_the_start_of_the_scan():
    # the PC, 07.12: "0.400, 0.625, 0.800 MHz" in a scan from 0.5 MHz
    marks = [{'f': f} for f in (0.4, 0.5, 0.625, 0.8)]
    s = scan_summary.summarize(make(grid(0.5, 10), lo=0.5, hi=10., overlap_marks=marks))
    assert s['remarks'][0]['freqs'] == [0.5, 0.625, 0.8]


def test_no_image_below_the_range_of_the_dongle():
    # the first tile of a scan from 0.5 MHz reaches below 0
    f = np.arange(-1.2, 31.0, 0.025)
    y = np.full(f.size, -100.)
    y[np.abs(f - 0.0) <= 0.05] = -60.       # the leak of the upconverter
    y[np.abs(f - 28.8) <= 0.05] = -30.
    coll = Coll.__new__(Coll)
    coll.scanner = type('S', (), {})()
    coll.scanner.spectrum = _spectrum(f, y)
    coll.images = []
    coll._replace_images([{'carrier': 28.8e6, 'level_db': None}])
    assert [p for p, _, _ in coll.images if p < 0.35] == []
