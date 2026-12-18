"""V23.1: a measurement session - several scans of the history, the name of the
venue and notes - in one file that another computer can open.

Owner's request (02.12.2026): not only one scan or one series can be opened;
scans made on one site are kept and opened together. Decisions: several scans +
venue + notes; a plain zip with ``session.json`` and the points files of the
history (.npz) as they are; opening adds the scans to the history as new ones
and never changes what is there."""
import json
import zipfile

import numpy as np
import pytest

from wwb_scanner import session
from wwb_scanner.scan_objects.samplearray import SampleArray
from wwb_scanner.scan_objects.spectrum import Spectrum
from wwb_scanner.utils import dbstore

WHEN = 1764691200.0            # 2026-12-02 16:00 UTC


def _scan(name, start, n=120, ts=WHEN, raw=False, rate=None):
    sp = Spectrum(name=name, step_size=0.025, timestamp_utc=ts)
    f = start + np.arange(n) * 0.025
    sp.sample_data = SampleArray.create(frequency=f, dbFS=-95. + np.cos(np.arange(n) / 7.))
    if raw:
        sp.raw_dbFS = np.asarray(sp.sample_data.data['dbFS']) - 1.5
    if rate:
        sp.receiver_info = dict(device_key='rtlsdr', sample_rate=rate, bits=8, gain=33.8)
    return sp


def _two(tmp_db_store):
    a = _scan('Stage left', 470., raw=True, rate=2.4e6)
    b = _scan('Stage right', 600., ts=WHEN + 600)
    return a.save_to_dbstore(), b.save_to_dbstore()


def _other_computer(tmpdir, monkeypatch, name='pc2'):
    root = tmpdir.mkdir(name)
    monkeypatch.setattr(dbstore.DBStore, 'DB_PATH', str(root.join('db.json')))
    monkeypatch.setattr(dbstore.DBStore, 'SCAN_DB_PATH', str(root.join('scan_index.json')))
    return dbstore.db_store


def test_what_was_saved_comes_back_on_another_computer(tmpdir, tmp_db_store, monkeypatch):
    eids = _two(tmp_db_store)
    fn = str(tmpdir.join('Hala Torwar.wwbsession'))
    session.save(fn, eids, venue='Hala Torwar', notes='soundcheck 15:00, GSM strong')
    store = _other_computer(tmpdir, monkeypatch)
    assert store.get_all_scans() == {}
    got = session.load(fn)
    assert got['venue'] == 'Hala Torwar'
    assert got['notes'] == 'soundcheck 15:00, GSM strong'
    assert len(got['eids']) == 2
    a, b = (Spectrum.from_dbstore(eid=e) for e in got['eids'])
    assert (a.name, b.name) == ('Stage left', 'Stage right')
    assert a.timestamp_utc == pytest.approx(WHEN) and b.timestamp_utc == pytest.approx(WHEN + 600)
    first = _scan('x', 470.)
    assert np.array_equal(a.sample_data.data['frequency'], first.sample_data.data['frequency'])
    assert np.allclose(a.sample_data.data['dbFS'], first.sample_data.data['dbFS'])
    assert a.receiver_info['sample_rate'] == 2.4e6 and a.receiver_info['gain'] == 33.8
    assert np.allclose(a.raw_dbFS, first.sample_data.data['dbFS'] - 1.5)
    assert not hasattr(b, 'raw_dbFS')              # a scan without raw values gets none


def test_opening_adds_new_scans_and_never_touches_the_old_ones(tmpdir, tmp_db_store):
    eids = _two(tmp_db_store)
    fn = str(tmpdir.join('s.wwbsession'))
    session.save(fn, eids, venue='V')
    before = dbstore.db_store.get_all_scans()
    got = session.load(fn)
    after = dbstore.db_store.get_all_scans()
    assert set(got['eids']).isdisjoint(before)             # new numbers
    assert {e: after[e] for e in before} == before         # the old records are as they were
    assert len(after) == len(before) + 2
    assert session.load(fn)['eids'] not in (got['eids'],)  # opened again: new copies, not an overwrite


def test_info_reads_the_card_without_importing(tmpdir, tmp_db_store):
    eids = _two(tmp_db_store)
    fn = str(tmpdir.join('s.wwbsession'))
    session.save(fn, eids, venue='Club', notes='n')
    n = len(dbstore.db_store.get_all_scans())
    card = session.info(fn)
    assert len(dbstore.db_store.get_all_scans()) == n
    assert card['venue'] == 'Club' and card['notes'] == 'n'
    assert [s['name'] for s in card['scans']] == ['Stage left', 'Stage right']
    s = card['scans'][0]
    assert s['start_mhz'] == pytest.approx(470.) and s['points'] == 120
    assert s['end_mhz'] == pytest.approx(470. + 119 * 0.025)


def test_unknown_or_no_scans_are_refused_and_no_file_is_left(tmpdir, tmp_db_store):
    eids = _two(tmp_db_store)
    fn = tmpdir.join('s.wwbsession')
    with pytest.raises(ValueError, match='no scans'):
        session.save(str(fn), [], venue='V')
    with pytest.raises(ValueError, match='999'):
        session.save(str(fn), [eids[0], 999], venue='V')
    assert not fn.exists() and not [p for p in tmpdir.listdir() if p.ext == '.tmp']


def test_saving_again_replaces_the_file_whole(tmpdir, tmp_db_store):
    eids = _two(tmp_db_store)
    fn = str(tmpdir.join('s.wwbsession'))
    session.save(fn, eids, venue='one')
    session.save(fn, eids[:1], venue='two')
    card = session.info(fn)
    assert card['venue'] == 'two' and len(card['scans']) == 1
    assert [p.basename for p in tmpdir.listdir() if p.basename.startswith('s.')] == ['s.wwbsession']


def test_a_session_of_a_scan_from_an_older_file_without_points_is_refused(tmpdir, tmp_db_store):
    eids = _two(tmp_db_store)
    rec = dbstore.db_store.get_all_scans()[eids[0]]
    import os
    os.remove(os.path.join(dbstore.db_store.scans_dir, rec['sample_data_file']))
    with pytest.raises(ValueError, match='can not be saved|points'):
        session.save(str(tmpdir.join('s.wwbsession')), eids, venue='V')


def _zip(path, members):
    with zipfile.ZipFile(path, 'w') as z:
        for k, v in members.items():
            z.writestr(k, v)


def test_what_is_not_a_session_is_refused_with_a_reason(tmpdir, tmp_db_store):
    n = len(dbstore.db_store.get_all_scans())
    bad = tmpdir.join('bad.wwbsession')
    bad.write('not a zip')
    with pytest.raises(ValueError, match='not a session'):
        session.load(str(bad))
    empty = str(tmpdir.join('empty.wwbsession'))
    _zip(empty, {'other.txt': 'x'})
    with pytest.raises(ValueError, match='session.json'):
        session.load(empty)
    newer = str(tmpdir.join('newer.wwbsession'))
    _zip(newer, {'session.json': json.dumps({'format': 99, 'scans': []})})
    with pytest.raises(ValueError, match='newer version'):
        session.load(newer)
    assert len(dbstore.db_store.get_all_scans()) == n


@pytest.mark.parametrize('points', ['../evil.npz', '/etc/x.npz', 'a/b.npz', 'c:evil.npz', '..'])
def test_a_points_name_must_be_a_plain_file_name(tmpdir, tmp_db_store, points):
    fn = str(tmpdir.join('s.wwbsession'))
    card = {'format': 1, 'venue': 'v', 'notes': '', 'scans': [{'name': 'x', 'file': points}]}
    _zip(fn, {'session.json': json.dumps(card), 'scans/x.npz': b'0'})
    n = len(dbstore.db_store.get_all_scans())
    with pytest.raises(ValueError, match='file name'):
        session.load(fn)
    assert len(dbstore.db_store.get_all_scans()) == n


def test_one_damaged_scan_stops_the_whole_opening(tmpdir, tmp_db_store, monkeypatch):
    eids = _two(tmp_db_store)
    fn = str(tmpdir.join('s.wwbsession'))
    session.save(fn, eids, venue='V')
    with zipfile.ZipFile(fn) as z:
        members = {n: z.read(n) for n in z.namelist()}
    victim = [n for n in members if n.startswith('scans/')][1]
    members[victim] = b'damaged'
    broken = str(tmpdir.join('broken.wwbsession'))
    _zip(broken, members)
    store = _other_computer(tmpdir, monkeypatch)
    with pytest.raises(ValueError, match='scan 2|Stage right'):
        session.load(broken)
    assert store.get_all_scans() == {}             # nothing of it was added


def test_a_huge_card_is_refused_before_it_is_read(tmpdir, tmp_db_store):
    fn = str(tmpdir.join('big.wwbsession'))
    _zip(fn, {'session.json': ' ' * (session.MAX_CARD_BYTES + 1)})
    with pytest.raises(ValueError, match='too big'):
        session.load(fn)


def test_notes_and_venue_are_text_and_are_kept_as_typed(tmpdir, tmp_db_store):
    eids = _two(tmp_db_store)
    fn = str(tmpdir.join('s.wwbsession'))
    text = 'Łódź, "Atlas Arena"\nline 2 – Привет'
    session.save(fn, eids, venue=text, notes=text)
    card = session.info(fn)
    assert card['venue'] == text and card['notes'] == text
    with pytest.raises(ValueError, match='venue'):
        session.save(fn, eids, venue=None, notes='x')


def test_the_settings_of_a_scan_travel_with_it(tmpdir, tmp_db_store, monkeypatch):
    from wwb_scanner.scanner.config import ScanConfig
    cfg = ScanConfig()
    cfg.device.gain = 41.7
    sp = _scan('with settings', 470.)
    sp.scan_config = cfg
    eid = sp.save_to_dbstore()
    assert Spectrum.from_dbstore(eid=eid).scan_config.device.gain == 41.7
    fn = str(tmpdir.join('s.wwbsession'))
    session.save(fn, [eid], venue='V')
    _other_computer(tmpdir, monkeypatch)
    back = Spectrum.from_dbstore(eid=session.load(fn)['eids'][0])
    assert back.scan_config is not None and back.scan_config.device.gain == 41.7
    assert back.scan_config_eid is not None


def test_a_failure_while_adding_leaves_nothing_of_the_session_in_the_history(tmpdir, tmp_db_store, monkeypatch):
    """17.12.2026 (expert review ARCH-10): the second of three scans could not be saved (the disk), the first stayed
    in the history, and opening again gave a copy of it."""
    eids = _two(tmp_db_store)
    fn = str(tmpdir.join('s.wwbsession'))
    session.save(fn, eids, venue='V')
    before = dbstore.db_store.get_all_scans()
    from wwb_scanner.scan_objects.spectrum import Spectrum
    real, calls = Spectrum.save_to_dbstore, []

    def failing(self, *a, **k):
        calls.append(1)
        if len(calls) == 2:
            raise OSError('disk full')
        return real(self, *a, **k)
    monkeypatch.setattr(Spectrum, 'save_to_dbstore', failing)
    with pytest.raises(OSError):
        session.load(fn)
    assert dbstore.db_store.get_all_scans() == before
