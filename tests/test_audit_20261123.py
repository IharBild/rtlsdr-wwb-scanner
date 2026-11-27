# -*- coding: utf-8 -*-
# V22.14: тесты внешнего аудитора, взяты в набор по плану исправлений V22.14.
# Изменено только: временная папка (была жёстко C:\\WWB-Scanner\\...) и пометки V22.14.
r"""Копия эталонных падающих тестов аудита V22.13 (b3d6e75) для подтверждения
открытых находок на b3d6e75. Исходник: C:\WWB-Scanner\audit\tests\test_audit_20261123.py
(_TMP перенесён в изолированную WWB_SCANNER_DATA)."""
import os
import struct
import tempfile

import numpy as np
import pytest

from wwb_scanner.scan_objects import Spectrum
from wwb_scanner.file_handlers import importers
from wwb_scanner.scanner.config import ScanConfig

_TMP = os.path.join(tempfile.gettempdir(), 'tmp_ref_tests')


def _tmpdir():
    os.makedirs(_TMP, exist_ok=True)
    return tempfile.mkdtemp(prefix='t_', dir=_TMP)


def _sdb3(nsweeps, points=1):
    start = 470000
    step = 25000
    end = start + (points - 1) * step
    header = ('//@ShureScan\n'
              '{"Title":"x","BitWidth":16,"Scale Factor":1,"NoDataValue":-1400,'
              '"BinarySchema":[{"Curve":{"FreqRanges":[{"StartFreq":%d,"EndFreq":%d,"StepFreq":%d}]}},'
              '{"DataValue":"crc16","Bytes":2}],'
              '"FreqUnits":"KHz","StartDate":"11/04/2026","StartTime":"14:21:22"}\n'
              '@Binary:' % (start, end, step))
    body = b''.join(struct.pack('>h', -100) * points + b'\x00\x00' for _ in range(nsweeps))
    return header.encode('utf-8') + body


def test_sdb3_sweep_count_is_bounded(monkeypatch):
    monkeypatch.setattr(importers, 'MAX_IMPORT_POINTS', 1000)
    p = os.path.join(_tmpdir(), 'bomb.sdb3')
    with open(p, 'wb') as f:
        f.write(_sdb3(nsweeps=2000))
    with pytest.raises(ValueError):
        Spectrum.import_from_file(p)


def test_csv_bad_lines_are_bounded(monkeypatch):
    monkeypatch.setattr(importers, 'MAX_IMPORT_POINTS', 1000)
    p = os.path.join(_tmpdir(), 'bad.csv')
    with open(p, 'w', encoding='utf-8') as f:
        f.write('not,anumber\n' * 2000 + '470000,-95.5\n470025,-95.0\n')
    with pytest.raises(ValueError):
        Spectrum.import_from_file(p)


def test_npz_size_is_checked(monkeypatch):
    d = np.zeros(4, dtype=[('frequency', '<f8'), ('dbFS', '<f8')])
    d['frequency'] = [470.0, 470.025, 470.05, 470.075]
    d['dbFS'] = [-95.0, -94.0, -93.0, -92.0]
    p = os.path.join(_tmpdir(), 'tiny.npz')
    np.savez(p, sample_data=d)
    monkeypatch.setattr(importers, 'MAX_IMPORT_BYTES', 10)
    with pytest.raises(ValueError):
        Spectrum.import_from_file(p)


def test_negative_window_size_is_refused():
    cfg = ScanConfig()
    cfg['sampling']['window_size'] = -8
    assert cfg.check() is not None


def test_nan_window_size_is_refused():
    cfg = ScanConfig()
    cfg['sampling']['window_size'] = float('nan')
    assert cfg.check() is not None


def test_string_sample_rate_is_a_clean_error():
    cfg = ScanConfig()
    cfg['sampling']['sample_rate'] = 'x'
    assert cfg.check() is not None


def test_fractional_sweeps_are_refused():
    cfg = ScanConfig()
    cfg['sampling']['sweeps_per_scan'] = 1.9
    assert cfg.check() is not None


def test_sdb2_non_numeric_freq_is_a_clean_error():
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


def test_small_gap_between_ranges_stays_a_gap():
    from wwb_scanner.file_handlers.exporters import wwb_grid, NO_DATA_DB
    sp = Spectrum()
    f = np.concatenate([np.round(np.arange(30.000, 30.126, 0.025), 3),
                        np.round(np.arange(30.300, 30.426, 0.025), 3)])
    y = np.full(f.shape, -95.0)
    sp.add_sample_set(frequency=f, dbFS=y)
    grid, values = wwb_grid(sp, step=25, lo=30000, hi=2000000)
    gap = (grid > 30125) & (grid < 30300)
    assert gap.any()
    assert (values[gap] == NO_DATA_DB).all()
