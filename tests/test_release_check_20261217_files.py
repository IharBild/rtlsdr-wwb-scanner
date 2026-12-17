"""Checks of 17.12.2026 before the release: damaged files of every kind give one clear ValueError
(found by changing bytes and numbers at random)."""
import os
import zipfile

import numpy as np
import pytest

from wwb_scanner import session
from wwb_scanner.file_handlers.importers import BaseImporter
from wwb_scanner.scan_objects.spectrum import Spectrum
from wwb_scanner.utils import dbstore


def _scan():
    sp = Spectrum()
    sp.name = 'scan'
    f = np.arange(470000, 472000, 25) / 1000.
    sp.add_sample_set(frequency=f, dbFS=np.full(f.size, -95.))
    return sp


@pytest.mark.parametrize('ext,old', [('csv', '470.500,'), ('sdb2', '470500')])
def test_an_impossible_frequency_is_a_damaged_file(tmpdir, ext, old):
    path = str(tmpdir.join('a.' + ext))
    _scan().export_to_file(filename=path)
    text = open(path, encoding='utf-8', newline='').read()
    if old not in text:
        old = [l for l in text.split('\n') if '470500' in l or '470.5' in l][0].split(',')[0].strip()
    with open(path, 'w', encoding='utf-8', newline='') as fh:
        fh.write(text.replace(old, '99999999999999999999' + (',' if old.endswith(',') else ''), 1))
    with pytest.raises(ValueError, match='damaged'):
        BaseImporter.import_file(path)


def test_impossible_frequencies_of_an_npz_are_left_out(tmpdir):
    path = str(tmpdir.join('a.npz'))
    _scan().export_to_file(filename=path)
    with np.load(path) as z:
        arrays = {k: z[k] for k in z.files}
    arrays['sample_data']['frequency'][-1] = 1e20
    np.savez(path, **arrays)
    assert BaseImporter.import_file(path).sample_data['frequency'].max() < 472.


def test_an_unknown_encoding_in_an_xml_file(tmpdir):
    path = str(tmpdir.join('a.sdb'))
    _scan().export_to_file(filename=path)
    data = open(path, 'rb').read()
    head = data.index(b'?>')
    with open(path, 'wb') as fh:
        fh.write(b'<?xml version="1.0" encoding="no-such-code"' + data[head:])
    with pytest.raises(ValueError):
        BaseImporter.import_file(path)


def _damaged_zips(data):
    """The archive with a wrong byte in the packed data, an unknown packing method, an encrypted flag,
    a needed version of the future."""
    first = data.index(b'PK\x03\x04')
    central = data.index(b'PK\x01\x02')
    name = int.from_bytes(data[first + 26:first + 28], 'little') + int.from_bytes(data[first + 28:first + 30], 'little')
    def put(*changes):
        out = bytearray(data)
        for at, value in changes:
            out[at] = value
        return bytes(out)
    body = first + 30 + name
    yield 'data', put((body + 5, data[body + 5] ^ 0xff), (body + 9, data[body + 9] ^ 0xff))
    yield 'method', put((first + 8, 77), (central + 10, 77))
    yield 'encrypted', put((first + 6, 1), (central + 8, 1))
    yield 'version', put((central + 6, 250))


def test_a_damaged_session_is_one_clear_error_and_adds_nothing(tmpdir, monkeypatch):
    monkeypatch.setattr(dbstore.DBStore, 'DB_PATH', str(tmpdir.join('db.json')))
    monkeypatch.setattr(dbstore.DBStore, 'SCAN_DB_PATH', str(tmpdir.join('scan_db.json')))
    store = dbstore.DBStore()
    path = str(tmpdir.join('a.wwbsession'))
    session.save(path, [_scan().save_to_dbstore(store)], 'club', '', store)
    before = len(store.get_all_scans())
    good = open(path, 'rb').read()
    for what, data in _damaged_zips(good):
        bad = str(tmpdir.join('bad.wwbsession'))
        with open(bad, 'wb') as fh:
            fh.write(data)
        with pytest.raises(ValueError):
            session.load(bad, store)
            pytest.fail('%s: opened' % what)
        try:
            session.info(bad)                   # the damaged part may be another one than it reads
        except ValueError:
            pass
    assert len(store.get_all_scans()) == before
    assert session.info(path)['venue'] == 'club'


def test_a_damaged_npz_is_one_clear_error(tmpdir):
    path = str(tmpdir.join('a.npz'))
    _scan().export_to_file(filename=path)
    assert zipfile.is_zipfile(path)
    for what, data in _damaged_zips(open(path, 'rb').read()):
        bad = os.path.join(str(tmpdir), 'bad.npz')
        with open(bad, 'wb') as fh:
            fh.write(data)
        with pytest.raises(ValueError):
            BaseImporter.import_file(bad)
            pytest.fail('%s: opened' % what)
