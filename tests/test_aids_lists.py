"""The window's helpers for files of frequencies, intermodulation and the list
for WWB (25.12.2026)."""
import pytest

pytest.importorskip('wwb_scanner.ui.pyside.qt')

from wwb_scanner.ui.pyside.qt import QtCore  # noqa: E402
from wwb_scanner.ui.pyside.aids import ScanAids  # noqa: E402


def url(path):
    return QtCore.QUrl.fromLocalFile(str(path)).toString()


def test_a_file_is_read_from_the_address_qml_gives(tmp_path):
    p = tmp_path / 'моё шоу.txt'
    p.write_text('518.2 Vocal\n', encoding='utf-8')
    got = ScanAids().readShow(url(p))
    assert got['error'] == ''
    assert [(g['kind'], g['count'], g['checked']) for g in got['groups']] == [('list', 1, True)]
    assert got['spacing'] == {}


def test_a_bad_file_gives_an_error_text_and_no_groups(tmp_path):
    p = tmp_path / 'x.shw'
    p.write_text('<html/>', encoding='utf-8')
    got = ScanAids().readShow(url(p))
    assert got['error'] and got['groups'] == []


def test_the_chosen_groups_are_added_to_the_text():
    groups = [dict(items=[[518.2, 'Vocal'], [600.0, '']]), dict(items=[[700.0, 'Bass']])]
    got = ScanAids().addFrequencies('518.200 Old\n', groups)
    assert got['text'] == '518.200 Old\n600.000\n700.000 Bass\n'
    assert got['message'] == 'Added: 2, already in the list: 1'


def test_the_full_list_is_said():
    got = ScanAids().addFrequencies('', [dict(items=[[470.0 + i * 0.1, ''] for i in range(201)])])
    assert got['message'] == 'Added: 200, already in the list: 0, over the limit of 200: 1'


def test_intermodulation_text_uses_the_given_spacings():
    text = ScanAids().intermod('500.000 Vox\n501.000 Gtr\n499.000 Bass\n',
                               dict(ch_ch=0, imd_2t3o=100, imd_2t5o=0, imd_2t7o=0, imd_2t9o=0, imd_3t3o=0))
    assert '499.000 Bass: 2T3O of 500.000 Vox and 501.000 Gtr, 0 kHz' in text


class _Scan(object):
    def __init__(self):
        import threading
        import numpy as np
        f = np.arange(500.0, 501.0001, 0.025)
        data = np.zeros(f.size, dtype=[('frequency', 'f8'), ('dbFS', 'f8')])
        data['frequency'], data['dbFS'] = f, -100.0
        self.sample_data = type('S', (), {'data': data})()
        self.data_update_lock = threading.RLock()


def test_the_list_for_wwb_is_saved_as_txt(tmp_path):
    p = tmp_path / 'free'
    got = ScanAids().saveFreeList(_Scan(), -80.0, 200.0, '', url(p))
    lines = (tmp_path / 'free.txt').read_bytes().decode('ascii').split('\n')
    assert lines[0] == '500.100' and lines[-1] == '' and lines[-2] == '500.900'
    assert got.startswith('33 frequencies written to ')
    assert not list(tmp_path.glob('*.tmp'))


def test_nothing_free_writes_no_file(tmp_path):
    got = ScanAids().saveFreeList(_Scan(), -120.0, 200.0, '', url(tmp_path / 'free.txt'))
    assert got == 'No free frequencies: nothing is written'
    assert not (tmp_path / 'free.txt').exists()


def test_a_folder_that_does_not_exist_is_said(tmp_path):
    got = ScanAids().saveFreeList(_Scan(), -80.0, 200.0, '', url(tmp_path / 'no' / 'free.txt'))
    assert got.startswith('The list is not written: ')
