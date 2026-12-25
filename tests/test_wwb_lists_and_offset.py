"""25.12.2026: inclusion (.ils) and exclusion (.fxl) lists for WWB, level correction of the exports."""
import xml.etree.ElementTree as ET

import numpy as np

from wwb_scanner import coordination, wwb_lists
from wwb_scanner.file_handlers import exporters
from wwb_scanner.scan_objects import Spectrum

RANGES = dict(free=[dict(lo=500.0, hi=510.0, status=''), dict(lo=520.0, hi=520.15, status='')])


def scan():
    sp = Spectrum()
    f = np.array([500.000, 500.025, 500.050, 502.000, 502.025])
    sp.add_sample_set(frequency=f, dbFS=np.array([-130., -90., -130., -130., -130.]))
    return sp


def test_allowed_spans_keep_the_margin_of_a_channel():
    assert wwb_lists.allowed_khz(RANGES) == [(500100, 509900)]


def test_exclusions_are_the_rest_of_the_scanned_range_only():
    note = 'Occupied or not measured'
    assert wwb_lists.excluded_khz([(500100, 509900)], 490000, 520000) == [
        (490000, 500100, note), (509900, 520000, note)]


def test_the_inclusion_list_has_the_layout_of_wwb():
    root = ET.fromstring(wwb_lists.ils_text([(500100, 509900)], 'A & B'))
    assert root.tag == 'band_plan_list' and root.get('name') == 'A & B' and root.get('version') == '1.0'
    group = root.find('inclusion_group')
    assert group.find('freqs').attrib == {'count': '0', 'units': 'KHz'}
    ranges = group.find('freq_ranges')
    assert ranges.get('count') == '1' and ranges.get('units') == 'KHz'
    assert [e.text for e in ranges.find('fr')] == ['500100', '509900']
    assert root.get('uuid') != group.get('uuid')


def test_the_exclusion_file_has_the_layout_of_wwb():
    root = ET.fromstring(wwb_lists.fxl_text([(490000, 500100, 'Occupied')]))
    assert root.tag == 'global_exclusions' and root.get('version') == '1.1'
    r = root.find('freq_range_exclusions/range')
    assert r.find('frequency').get('units') == 'kHz'
    assert (r.findtext('frequency/start'), r.findtext('frequency/end')) == ('490000', '500100')
    assert r.findtext('notes') == 'Occupied' and r.findtext('exclude') == '1'


def test_the_correction_moves_levels_and_leaves_gaps():
    grid, plain = exporters.wwb_grid(scan())
    _g, moved = exporters.wwb_grid(scan(), offset=30.)
    gap = plain == -140.
    assert gap.any() and (moved[gap] == -140.).all()
    assert np.allclose(moved[~gap], plain[~gap] + 30.)
    _f, sdb2, _s = exporters.wwb_points(scan(), offset=30.)
    assert sdb2[sdb2 > -140.].min() == -100.


def test_a_negative_correction_never_makes_a_gap():
    grid, moved = exporters.wwb_grid(scan(), offset=-60.)
    _g, plain = exporters.wwb_grid(scan())
    assert (moved[plain > -140.] > -140.).all()


def test_the_csv_export_takes_the_correction_and_wsm_does_not(tmpdir):
    a, b = str(tmpdir.join('a.csv')), str(tmpdir.join('b.csv'))
    scan().export_to_file(filename=a, frequency_format='khz', level_offset=10.)
    assert open(a).read().split('\n')[0] == '500000,-120.0'
    scan().export_to_file(filename=a, frequency_format='wsm')
    scan().export_to_file(filename=b, frequency_format='wsm', level_offset=30.)
    rows = lambda p: [x for x in open(p).read().split('\n') if x[:1] == '5']
    assert rows(a) == rows(b) and rows(a)


def test_save_for_wwb_writes_the_format_of_the_name(tmpdir):
    from PySide6 import QtCore
    from wwb_scanner.ui.pyside.aids import ScanAids
    sp = Spectrum()
    f = np.arange(500.0, 502.0001, 0.025)
    sp.add_sample_set(frequency=f, dbFS=np.full(f.size, -130.))
    for name, tag in (('a.ils', 'band_plan_list'), ('a.fxl', 'global_exclusions')):
        url = QtCore.QUrl.fromLocalFile(str(tmpdir.join(name))).toString()
        note = ScanAids().saveFreeList(sp, -100., 300., '', url, '')
        assert '1 ranges' in note or '2 ranges' in note, note
        assert ET.parse(str(tmpdir.join(name))).getroot().tag == tag
    url = QtCore.QUrl.fromLocalFile(str(tmpdir.join('b'))).toString()
    ScanAids().saveFreeList(sp, -100., 300., '', url, 'WWB inclusion list (*.ils)')
    assert tmpdir.join('b.ils').check()
