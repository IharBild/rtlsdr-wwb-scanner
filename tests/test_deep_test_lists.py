"""Deep test of 27.12.2026: what was not measured or is occupied must not look free in the lists, reports and files
(findings W-2, M-1, F-1, F-4, F-7). Every test here failed on 777bb1f."""
import re

import numpy as np
import pytest

from wwb_scanner import coordination, show_import
from wwb_scanner.scan_objects import Spectrum
from wwb_scanner.scanner import compare

STEP = 0.025


# --- W-2: the exclusion list of a stopped scan ------------------------------------------------------------------
@pytest.mark.parametrize('measured, asked', [((470, 492.6), (470, 540)), ((500, 540), (470, 540))])
def test_the_exclusion_list_covers_the_part_a_stopped_scan_did_not_read(tmp_path, measured, asked):
    pytest.importorskip('wwb_scanner.ui.pyside.qt')
    from test_scan_summary_remarks import make, grid
    from wwb_scanner.ui.pyside.aids import ScanAids
    path = tmp_path / 'stopped.fxl'
    ScanAids().saveFreeList(make(grid(*measured), lo=asked[0], hi=asked[1]), -80.0, 200.0, '', str(path))
    numbers = [int(x) for x in re.findall(r'<(?:start|end)>(\d+)', path.read_text(encoding='utf-8'))]
    parts = list(zip(numbers[::2], numbers[1::2]))
    holes = [(a, b) for a, b in ((asked[0], measured[0]), (measured[1], asked[1])) if b > a]
    for lo, hi in holes:
        for khz in np.linspace(lo * 1000 + 100, hi * 1000 - 100, 9):
            assert any(a <= khz <= b for a, b in parts), '%.0f kHz was not measured and is not excluded: %s' % (khz, parts)


# --- M-1: the level correction in every format of WWB -----------------------------------------------------------
@pytest.mark.parametrize('ext', ['csv', 'sdb3', 'sdb2', 'sdb'])
def test_the_level_correction_reaches_every_format(tmp_path, ext):
    f = np.round(np.arange(500, 505.001, STEP), 4)
    sp = Spectrum()
    sp.add_sample_set(frequency=f, dbFS=np.where(np.abs(f - 502) < .03, -60., -100.))
    levels = []
    for offset in (0., 20.):
        path = str(tmp_path / ('o%d.%s' % (offset, ext)))
        sp.export_to_file(filename=path, frequency_format='khz', level_offset=offset)
        levels.append(np.asarray(Spectrum.import_from_file(path).sample_data['dbFS'], float))
    assert np.median(levels[1] - levels[0]) == pytest.approx(20., abs=.2)


# --- F-1: own frequencies in a coarse scan ----------------------------------------------------------------------
@pytest.mark.parametrize('step', [0.201, 0.25, 0.4775, 1.0])
@pytest.mark.parametrize('mhz', [450.0, 650.0, 823.1])
def test_an_own_frequency_outside_a_coarse_scan_is_unknown(step, mhz):
    f = np.arange(470, 608, step)
    got = coordination.check_frequencies(f, np.full(f.size, -100.), -85., [(mhz, 'Vocal')])[0]
    assert got['state'] == 'unknown'


# --- F-4: changes since a scan ----------------------------------------------------------------------------------
@pytest.mark.parametrize('hole_in', ['old', 'new'])
def test_a_hole_of_either_scan_is_counted_as_not_compared(hole_in):
    f = np.round(np.arange(470, 490.0001, STEP), 4)
    y = np.full(f.size, -100.)
    keep = (f < 478) | (f > 482)
    full, holed = (f, y), (f[keep], y[keep])
    got = compare.changes(holed, full) if hole_in == 'old' else compare.changes(full, holed)
    assert got['not_compared_mhz'] == pytest.approx(4., abs=.1)


# --- F-7: numbers with a space between the thousands ------------------------------------------------------------
@pytest.mark.parametrize('line, mhz', [('518 200 Vocal', 518.2), ('518\u00a0200', 518.2), ('1 518.200 Vocal', 518.2),
                                       ('2\t519,400\tGitara', 519.4)])
def test_a_line_with_a_split_number_is_read_right_or_refused(tmp_path, line, mhz):
    items, bad = coordination.parse_frequencies(line)
    assert bad or [m for m, _name in items] == [mhz], items
    path = tmp_path / 'l.txt'
    path.write_text(line + '\n', encoding='utf-8')
    try:
        got = [i[0] for g in show_import.read_show(str(path))['groups'] for i in g['items']]
    except show_import.ShowImportError:
        return
    assert got in ([], [mhz]), got
