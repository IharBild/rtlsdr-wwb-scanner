# -*- coding: utf-8 -*-
# V22.14: тесты внешнего аудитора, взяты в набор по плану исправлений V22.14.
# Изменено только: временная папка (была жёстко C:\\WWB-Scanner\\...) и пометки V22.14.
"""Падающие тесты ГЛОБАЛЬНОГО аудита rtlsdr-wwb-scanner V22.13 (b3d6e75).
Каждый тест кодирует желаемое поведение и ПАДАЕТ на текущем коде — это и есть
открытые находки. Запуск (изолированно, только чтение исходников):
  PYTHONPATH=C:/WWB-Scanner/rtlsdr-wwb-scanner-22.13 WWB_SCANNER_DATA=<tmp> \
  python -m pytest tests/test_audit_20261124.py -q
"""
import datetime
import os
import struct
import tempfile

import numpy as np
import pytest

from wwb_scanner.scan_objects import Spectrum
from wwb_scanner.file_handlers import importers
from wwb_scanner.file_handlers import exporters as E
from wwb_scanner.scanner.config import ScanConfig

_TMP = os.path.join(tempfile.gettempdir(), 'tmp_audit_tests')


def _tmpdir():
    os.makedirs(_TMP, exist_ok=True)
    return tempfile.mkdtemp(prefix='t_', dir=_TMP)


def _sdb3(nsweeps, points=1, nodata=-1400):
    start = 470000
    step = 25000
    end = start + (points - 1) * step
    header = ('//@ShureScan\n'
              '{"Title":"x","BitWidth":16,"Scale Factor":1,"NoDataValue":%s,'
              '"BinarySchema":[{"Curve":{"FreqRanges":[{"StartFreq":%d,"EndFreq":%d,"StepFreq":%d}]}},'
              '{"DataValue":"crc16","Bytes":2}],'
              '"FreqUnits":"KHz","StartDate":"11/04/2026","StartTime":"14:21:22"}\n'
              '@Binary:' % (nodata, start, end, step))
    body = b''.join(struct.pack('>h', -100) * points + b'\x00\x00' for _ in range(nsweeps))
    return header.encode('utf-8') + body


# ============================================================ S1

def test_aud23_01_narrow_carrier_not_lost_by_interp():
    """AUD23-01: wwb_grid (np.interp) теряет узкую несущую при шаге точек != 25 кГц."""
    from wwb_scanner.scanner.windows import get_window
    fs = 2.4e6
    fc = 470.010e6
    W = 512
    bin_hz = fs / W

    class _Sp(object):
        def __init__(self, f, y):
            self.sample_data = {'frequency': np.asarray(f, np.float64),
                                'dbFS': np.asarray(y, np.float64)}

    def _resp(win, f_hz):
        m = np.arange(win.size)
        rel = (f_hz - fc) / fs
        Wx = np.sum(win * np.exp(-2j * np.pi * rel * m))
        W0 = np.abs(np.sum(win))
        return (np.abs(Wx) / W0) ** 2

    offs = np.arange(-int(300e3 / bin_hz), int(300e3 / bin_hz) + 1) * bin_hz
    f = fc + offs
    win = get_window('hann', W)
    p = 1.0 + 10 ** (40.0 / 10.) * np.array([_resp(win, ff) for ff in f])
    y = 10 * np.log10(p)
    sp = _Sp(f / 1e6, y)
    grid, values = E.wwb_grid(sp, step=25, lo=30000, hi=2000000)
    # несущая +40 дБ должна сохраниться (допуск на scalloping Hann ~2 дБ)
    assert float(values.max()) > 30.0


def test_aud23_02_wsm_gap_not_written_as_free():
    """AUD23-02: WSM CSV пишет разрыв уровнем 0 (= «свободно»). Инвариант 5."""
    f1 = np.round(np.arange(470.000, 500.001, 0.025), 3)
    f2 = np.round(np.arange(600.000, 630.001, 0.025), 3)
    f = np.concatenate([f1, f2])
    y = np.full(f.shape, -95.0)
    sp = Spectrum()
    sp.add_sample_set(frequency=f, dbFS=y)
    wsm = E.wsm_csv(sp, dt=datetime.datetime(2026, 11, 4, 14, 21, 22))
    rows = [l for l in wsm.split('\r\n') if l and l[0].isdigit() and len(l.split(';')) >= 7]
    gap_lv = set(int(l.split(';')[2]) for l in rows if 500000 < int(l.split(';')[0]) < 600000)
    assert 0 not in gap_lv


# ============================================================ S2 (импорт-бомбы)

def test_sec01_sdb3_sweep_count_bounded(monkeypatch):
    monkeypatch.setattr(importers, 'MAX_IMPORT_POINTS', 1000)
    p = os.path.join(_tmpdir(), 'bomb.sdb3')
    with open(p, 'wb') as f:
        f.write(_sdb3(nsweeps=2000))
    with pytest.raises(ValueError):
        Spectrum.import_from_file(p)


def test_sec02_csv_bad_lines_bounded(monkeypatch):
    monkeypatch.setattr(importers, 'MAX_IMPORT_POINTS', 1000)
    p = os.path.join(_tmpdir(), 'bad.csv')
    with open(p, 'w', encoding='utf-8') as f:
        f.write('not,anumber\n' * 2000 + '470000,-95.5\n470025,-95.0\n')
    with pytest.raises(ValueError):
        Spectrum.import_from_file(p)


def test_sec03_npz_size_checked(monkeypatch):
    d = np.zeros(4, dtype=[('frequency', '<f8'), ('dbFS', '<f8')])
    d['frequency'] = [470.0, 470.025, 470.05, 470.075]
    d['dbFS'] = [-95.0, -94.0, -93.0, -92.0]
    p = os.path.join(_tmpdir(), 'tiny.npz')
    np.savez(p, sample_data=d)
    monkeypatch.setattr(importers, 'MAX_IMPORT_BYTES', 10)
    with pytest.raises(ValueError):
        Spectrum.import_from_file(p)


# ============================================================ S3 (конфиг)

def test_config01_negative_window_refused():
    cfg = ScanConfig()
    cfg['sampling']['window_size'] = -8
    assert cfg.check() is not None


def test_config01_nan_window_refused():
    cfg = ScanConfig()
    cfg['sampling']['window_size'] = float('nan')
    assert cfg.check() is not None


def test_config02_string_sample_rate_clean_error():
    cfg = ScanConfig()
    cfg['sampling']['sample_rate'] = 'x'
    assert cfg.check() is not None


def test_config03_fractional_sweeps_refused():
    cfg = ScanConfig()
    cfg['sampling']['sweeps_per_scan'] = 1.9
    assert cfg.check() is not None


def test_config03_samples_below_window_refused():
    cfg = ScanConfig()
    cfg['sampling']['window_size'] = 2048
    cfg['sampling']['samples_per_sweep'] = 1024
    assert cfg.check() is not None


def test_config04_string_overlap_clean_error():
    cfg = ScanConfig()
    cfg['sampling']['sweep_overlap_ratio'] = 'x'
    assert cfg.check() is not None


def test_config04_malformed_scan_ranges_clean_error():
    cfg = ScanConfig()
    cfg['scan_ranges'] = [[470]]
    assert cfg.check() is not None


# ============================================================ S3 (форматы)

def test_fmt01_sdb2_non_numeric_clean_error():
    xml = ('<?xml version="1.0"?><scan_data_source>'
           '<data_sets no_data_value="-140">'
           '<freq_set><f>abc</f></freq_set>'
           '<data_set date_time="1700000000000"><v>-95</v></data_set>'
           '</data_sets></scan_data_source>')
    p = os.path.join(_tmpdir(), 'bad.sdb2')
    with open(p, 'w', encoding='utf-8') as f:
        f.write(xml)
    with pytest.raises(ValueError) as ei:
        Spectrum.import_from_file(p)
    assert 'damaged' in str(ei.value) or 'not a supported' in str(ei.value), ei.value


def test_fmt04_small_gap_stays_gap():
    sp = Spectrum()
    f = np.concatenate([np.round(np.arange(30.000, 30.126, 0.025), 3),
                        np.round(np.arange(30.300, 30.426, 0.025), 3)])
    y = np.full(f.shape, -95.0)
    sp.add_sample_set(frequency=f, dbFS=y)
    grid, values = E.wwb_grid(sp, step=25, lo=30000, hi=2000000)
    gap = (grid > 30125) & (grid < 30300)
    assert gap.any()
    assert (values[gap] == E.NO_DATA_DB).all()


def test_fmt05_non_integer_nodata_still_gap():
    """FMT-05: нецелой NoDataValue не маскирует int16-значение разрыва (-1400)."""
    start, step, points = 470000, 25000, 2
    header = ('//@ShureScan\n'
              '{"Title":"x","BitWidth":16,"Scale Factor":1,"NoDataValue":-1400.5,'
              '"BinarySchema":[{"Curve":{"FreqRanges":[{"StartFreq":%d,"EndFreq":%d,"StepFreq":%d}]}},'
              '{"DataValue":"crc16","Bytes":2}],'
              '"FreqUnits":"KHz","StartDate":"11/04/2026","StartTime":"14:21:22"}\n'
              '@Binary:' % (start, start + (points - 1) * step, step))
    body = struct.pack('>h', -1400) * points + b'\x00\x00'
    p = os.path.join(_tmpdir(), 'gap.sdb3')
    with open(p, 'wb') as f:
        f.write(header.encode('utf-8') + body)
    # разрыв (-1400) должен быть отброшен, а не импортирован как измеренный -1400 дБ.
    # V22.14: в файле аудитора ВСЕ точки - разрыв, поэтому правильный итог -
    # отказ "нет измеренных точек" (P3-18); тест аудитора ждал успешный импорт
    with pytest.raises(ValueError, match='no measured point'):
        Spectrum.import_from_file(p)


def test_fmt06_khz_csv_below_10mhz():
    """FMT-06: CSV в кГц ниже 10 МГц читается как 5000-9000 МГц, а не 5-9 МГц."""
    p = os.path.join(_tmpdir(), 'khz.csv')
    with open(p, 'w', encoding='utf-8') as f:
        f.write('5000,-95.0\n6000,-94.0\n7000,-93.0\n8000,-92.0\n9000,-91.0\n')
    sp = Spectrum.import_from_file(p)
    assert float(sp.sample_data['frequency'].max()) < 100.0


def test_qp01_gap_edge_not_measured():
    """qp-01: точка ровно в 1 шаге от края разрыва экспортируется как измеренная."""
    f1 = np.round(np.arange(470.000, 500.001, 0.025), 3)
    f2 = np.round(np.arange(600.000, 630.001, 0.025), 3)
    sp = Spectrum()
    sp.add_sample_set(frequency=np.concatenate([f1, f2]), dbFS=np.full(f1.size + f2.size, -95.0))
    grid, values = E.wwb_grid(sp, step=25, lo=30000, hi=2000000)
    gap = (grid > 500000) & (grid < 600000)
    leaked = gap & (values != E.NO_DATA_DB)
    assert int(leaked.sum()) == 0


# ============================================================ S3/S4 (модель)

def test_arch05_samplearray_json_roundtrip_with_counts():
    """ARCH-05: to_json/from_json ломается на взвешенном SampleArray (counts)."""
    from wwb_scanner.scan_objects.samplearray import SampleArray
    a = SampleArray.create(frequency=np.array([100.0, 101.0]), dbFS=np.array([-50.0, -60.0]))
    b = SampleArray.create(frequency=np.array([100.0, 102.0]), dbFS=np.array([-40.0, -70.0]))
    a.insert_sorted(b)
    assert a.counts_if_weighted() is not None
    a2 = SampleArray.from_json(a.to_json())
    # V22.14: the points are a structured array: np.allclose can not compare
    # them (it raised DTypePromotionError whatever the values)
    assert np.array_equal(a2.data, a.data)
    assert np.array_equal(a2.counts_if_weighted(), a.counts_if_weighted())
