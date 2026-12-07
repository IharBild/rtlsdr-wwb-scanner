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
    # inside, and at the very edge (its window changed points of the scan)
    inside = outside + [{'f': 475.0, 'hidden': True}, {'f': 480.1, 'hidden': True}]
    s = scan_summary.summarize(make(f, **{name: inside}))
    assert kinds(s) == [kind] and s['remarks'][0]['freqs'] == [475.0, 480.1]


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
