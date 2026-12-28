"""Deep test of 27.12.2026, the remaining S3 findings of files and calibrations: F-2, F-6, S-3."""
import time

import numpy as np
import pytest

from wwb_scanner import coordination as c, show_import


@pytest.mark.parametrize('step', [0.025, 0.05, 0.1])
def test_a_frequency_on_a_hole_of_the_grid_is_not_below_the_threshold(step):
    f = np.round(np.arange(510., 530. + step / 2, step), 4)
    f = f[np.abs(f - 520.) > 1e-6]                  # the point on the carrier is not there
    got = c.check_frequencies(f, np.full(f.size, -100.), -90., [(520., 'Vocal'), (515., 'Guitar')])
    assert [r['state'] for r in got] == ['unknown', 'below']


def test_a_free_range_ends_half_way_to_a_near_occupied_point():
    f = np.r_[np.arange(470., 520., .1), np.arange(520., 524.001, .025)]
    y = np.where(f >= 521.025 - 1e-6, -40., -100.)
    (free,) = c.free_ranges(f, y, -90., .2)['free']
    assert free['hi'] == pytest.approx(521.0125) and free['lo'] == pytest.approx(469.95)


def test_a_very_long_line_of_own_frequencies_is_not_understood_at_once():
    line = '518.2 a' + ' ' * 200000 + 'b'
    t = time.process_time()
    items, bad = c.parse_frequencies(line + '\n519.0 Vocal')
    assert time.process_time() - t < 1. and items == [(519.0, 'Vocal')] and len(bad) == 1 and len(bad[0]) < 100


def test_deeply_nested_profile_settings_are_read_in_linear_time(tmpdir):
    k, n = 'compatibility_profile_settings', 3000
    path = str(tmpdir.join('a.shw'))
    with open(path, 'w') as f:
        f.write('<show>' + '<%s>' % k * n + '<spacing><ch_ch>300</ch_ch></spacing>' * n + '</%s>' % k * n
                + '<device><channel><frequency>500000</frequency></channel></device></show>')
    t = time.process_time()
    show_import.read_show(path)
    assert time.process_time() - t < 2.

