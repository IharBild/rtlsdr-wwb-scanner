"""V22.14, block 3: files of other programs and hostile files (SEC-01, SEC-02,
SEC-03, SEC-NPZ-NAMES, AUD23-05, AUD23-10, FMT-01/02/05/06, fmt-02, fmt-06,
sto-01). The cases of the auditors are in test_audit_2026112*.py."""
import io
import json
import struct
import time
import tracemalloc
import zipfile

import numpy as np
import pytest

from wwb_scanner.file_handlers import importers
from wwb_scanner.scan_objects import Spectrum
from wwb_scanner.utils import numpyjson

LOAD = importers.BaseImporter.import_file


def sdb3(sweeps=1, points=3, scale='1', nodata='-1400', values=None, tail=b'', date=True):
    head = {'BitWidth': 16, 'FreqUnits': 'KHz',
            'BinarySchema': [{'DataValue': 'start-of-sweep', 'Bytes': 4},
                             {'Curve': {'FreqRanges': [{'StartFreq': 470000, 'StepFreq': 25,
                                                        'EndFreq': 470000 + 25 * (points - 1)}]}},
                             {'DataValue': 'crc16', 'Bytes': 2}]}
    text = json.dumps(head)[:-1]
    if scale is not None:
        text += ',"Scale Factor":%s' % scale
    if nodata is not None:
        text += ',"NoDataValue":%s' % nodata
    if date:
        text += ',"StartDate":"11/04/2026","StartTime":"14:21:22"'
    values = values if values is not None else [-100] * points
    one = b'@Swp' + struct.pack('>%dh' % points, *values) + b'\0\0'
    return b'//@ShureScan\n' + (text + '}').encode() + b'\n@Binary:' + one * sweeps + tail


def write(tmp_path, name, data):
    p = tmp_path / name
    p.write_bytes(data.encode('utf-8') if isinstance(data, str) else data)
    return str(p)


def refused(path, text=None):
    t0 = time.time()
    tracemalloc.start()
    try:
        with pytest.raises(ValueError) as exc:
            LOAD(path)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    name = path.replace('\\', '/').rsplit('/', 1)[1]
    assert str(exc.value).startswith(name), exc.value
    if text:
        assert text in str(exc.value)
    return time.time() - t0, peak


def test_sdb3_bomb_of_sweeps_is_refused_quickly(tmp_path):
    p = write(tmp_path, 'bomb.sdb3', sdb3(sweeps=600000, points=1))
    seconds, peak = refused(p, 'too many sweeps')
    assert seconds < 5 and peak < 60e6


def test_sdb3_sweeps_times_points_is_limited(tmp_path):
    p = write(tmp_path, 'big.sdb3', sdb3(sweeps=3000, points=1500))
    seconds, peak = refused(p, 'too many points')
    assert seconds < 5 and peak < 60e6


def test_sdb3_peak_hold_over_the_sweeps(tmp_path):
    a = sdb3(values=[-100, -60, -1400])
    b = sdb3(values=[-90, -70, -1400])
    data = a + b[b.find(b'@Binary:') + 8:]
    sp = LOAD(write(tmp_path, 'two.sdb3', data))
    assert list(sp.sample_data['dbFS']) == [-90., -60.]


@pytest.mark.parametrize('scale', ['NaN', '-1', 'Infinity', '"x"'])
def test_sdb3_bad_scale(tmp_path, scale):
    refused(write(tmp_path, 's.sdb3', sdb3(scale=scale)))


@pytest.mark.parametrize('nodata', [None, '-1400', '-1400.4'])
def test_sdb3_no_data_is_a_gap(tmp_path, nodata):
    sp = LOAD(write(tmp_path, 'n.sdb3', sdb3(nodata=nodata, values=[-100, -1400, -90])))
    assert list(sp.sample_data['dbFS']) == [-100., -90.]


def test_sdb3_damaged_extended_part_is_not_a_sweep(tmp_path):
    tail = b'@Extendxd:' + b'x' * 200
    sp = LOAD(write(tmp_path, 't.sdb3', sdb3(values=[-100, -95, -90], tail=tail)))
    assert list(sp.sample_data['dbFS']) == [-100., -95., -90.]


def test_csv_of_junk_is_refused_with_little_memory(tmp_path):
    p = write(tmp_path, 'junk.csv', 'x\n' * 3000000)
    seconds, peak = refused(p, 'no scan data')
    assert seconds < 5 and peak < 20e6
    p = write(tmp_path, 'oneline.csv', 'x' * 6000000)
    seconds, peak = refused(p)
    assert peak < 20e6


@pytest.mark.parametrize('text', [
    '470000;-95,5\n470025;-90,0\n',
    '470,000;-95,5;\n470,025;-90,0;\n',
    '470000000,-95.5\n470025000,-90.0\n',
    '470000,-95.5\n470025,-90.0\n',
    '470.000,-95.5\n470.025,-90.0\n',
])
def test_csv_variants(tmp_path, text):
    sp = LOAD(write(tmp_path, 'v.csv', text))
    assert np.allclose(sp.sample_data['frequency'], [470., 470.025])
    assert np.allclose(sp.sample_data['dbFS'], [-95.5, -90.])


@pytest.mark.parametrize('encoding', ['utf-16', 'utf-8-sig', 'cp1250'])
def test_csv_encodings(tmp_path, encoding):
    data = '470000,-95.5\r\n470025,-90.0\r\n'.encode(encoding)
    sp = LOAD(write(tmp_path, 'e.csv', data))
    assert sp.sample_data.size == 2


def test_csv_negative_frequency_and_absurd_level_are_skipped(tmp_path):
    sp = LOAD(write(tmp_path, 'n.csv', '-470025,-90\n470000,-95\n470025,-90\n470050,1e308\n'))
    assert np.allclose(sp.sample_data['frequency'], [470., 470.025])


def sdb2(extra='', ds='date_time="1700000000000"', f=('572000', '573000'), v=('-95', '-94')):
    return ('<?xml version="1.0"?><scan_data_source %s><data_sets no_data_value="-140"><freq_set>%s'
            '</freq_set><data_set %s>%s</data_set></data_sets></scan_data_source>' %
            (extra, ''.join('<f>%s</f>' % x for x in f), ds, ''.join('<v>%s</v>' % x for x in v)))


@pytest.mark.parametrize('ds', ['date_time="1e30"', 'date_time="abc"', 'date_time="-5"', ''])
def test_sdb2_unusable_date_is_not_an_error(tmp_path, ds):
    sp = LOAD(write(tmp_path, 'd.sdb2', sdb2(ds=ds)))
    assert sp.sample_data.size == 2


@pytest.mark.parametrize('text', [sdb2(v=('x', '-9')), sdb2(ds='freq_units="furlong"'),
                                  '<?xml version="1.0"?><scan_data_source/>'])
def test_sdb2_errors_name_the_file(tmp_path, text):
    refused(write(tmp_path, 'bad.sdb2', text))


def points(f, y):
    d = np.zeros(len(f), dtype=[('frequency', '<f8'), ('dbFS', '<f8')])
    d['frequency'], d['dbFS'] = f, y
    return d


def test_npz_inf_and_wild_time(tmp_path):
    p = str(tmp_path / 'i.npz')
    np.savez(p, sample_data=points([470., np.inf, 470.05, 470.075], [-90., -80., np.inf, -70.]),
             raw_dbFS=np.arange(4.), timestamp_utc=np.array([1e30]))
    sp = LOAD(p)
    assert np.allclose(sp.sample_data['frequency'], [470., 470.075])
    assert np.allclose(sp.raw_dbFS, [0., 3.])


def test_npz_total_size_is_limited(tmp_path, monkeypatch):
    monkeypatch.setattr(numpyjson, 'MAX_NPZ_TOTAL_BYTES', 10000)
    p = str(tmp_path / 't.npz')
    np.savez_compressed(p, sample_data=points([470.], [-90.]), pass_levels=np.zeros(1000),
                        pass_freqs=np.zeros(1000))
    refused(p, 'too large')


@pytest.mark.parametrize('zip64', [False, True])
def test_npz_with_very_many_members_is_refused_before_it_is_listed(tmp_path, zip64):
    p = str(tmp_path / 'many.npz')
    n = 70000 if zip64 else 20000
    with zipfile.ZipFile(p, 'w', allowZip64=True) as z:
        for i in range(n):
            z.writestr('m%d' % i, b'')
    seconds, peak = refused(p, 'too many files')
    assert peak < 3e6


def test_history_with_a_byte_order_mark_is_read(tmp_path, monkeypatch):
    from wwb_scanner.utils import dbstore
    monkeypatch.setattr(dbstore.DBStore, 'DB_PATH', str(tmp_path / 'db.json'))
    monkeypatch.setattr(dbstore.DBStore, 'SCAN_DB_PATH', str(tmp_path / 'scan_db.json'))
    sp = Spectrum()
    sp.add_sample_set(frequency=np.arange(470., 470.2, 0.025), dbFS=np.full(8, -90.))
    store = dbstore.DBStore()
    eid = sp.save_to_dbstore(store)
    for name in tmp_path.iterdir():
        if name.suffix == '.json':
            name.write_bytes(b'\xef\xbb\xbf' + name.read_bytes())
    again = dbstore.DBStore()
    assert eid in again.get_all_scans()
    assert not list(tmp_path.glob('*.broken-*'))
