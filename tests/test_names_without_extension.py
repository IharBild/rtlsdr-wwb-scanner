"""W-8 (deep test of 27.12.2026): a name typed without the extension must not replace a file that is there -
the file dialog asked about the name as typed."""
from tests.test_aids_lists import ScanAids, _Scan, url
from tests.test_window_session_menu import _child, _SESSION


def test_a_list_for_wwb_does_not_replace_a_file_when_the_extension_is_added(tmp_path):
    (tmp_path / 'gig.ils').write_text('OLD LIST')
    got = ScanAids().saveFreeList(_Scan(), -80.0, 200.0, '', url(tmp_path / 'gig'), 'WWB inclusion list (*.ils)')
    assert (tmp_path / 'gig.ils').read_text() == 'OLD LIST'
    assert (tmp_path / 'gig-2.ils').exists() and 'gig-2.ils' in got


def test_a_list_saved_under_its_full_name_replaces_it(tmp_path):
    (tmp_path / 'gig.txt').write_text('OLD LIST')          # the dialog asked about this very name
    ScanAids().saveFreeList(_Scan(), -80.0, 200.0, '', url(tmp_path / 'gig.txt'))
    assert (tmp_path / 'gig.txt').read_text() != 'OLD LIST' and not (tmp_path / 'gig-2.txt').exists()


_NO_EXTENSION = _SESSION.split('# empty the graph')[0] + '''
old = open(target, 'rb').read()
bare = QtCore.QUrl.fromLocalFile(target[:-len('.wwbsession')]).toString()
res = win_js('saveSessionTo(%s, "Other", "")' % json.dumps(bare))
assert res['ok'], res
assert open(target, 'rb').read() == old
assert session.info(os.path.abspath('Hall-2.wwbsession'))['venue'] == 'Other'
print('child ok', flush=True)
'''


def test_a_session_does_not_replace_a_file_when_the_extension_is_added(tmpdir):
    _child(_NO_EXTENSION, tmpdir)
