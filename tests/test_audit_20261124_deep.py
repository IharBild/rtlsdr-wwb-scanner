# -*- coding: utf-8 -*-
# V22.14: тесты внешнего аудитора, взяты в набор по плану исправлений V22.14.
# Изменено только: временная папка (была жёстко C:\\WWB-Scanner\\...) и пометки V22.14.
"""Дополнительные падающие тесты (вторая/третья волна) — находки без формального теста.
Запуск: PYTHONPATH=C:/WWB-Scanner/rtlsdr-wwb-scanner-22.13 WWB_SCANNER_DATA=<tmp> python -m pytest tests/test_audit_20261124_deep.py -q"""
import os
import tempfile

import numpy as np
import pytest

from wwb_scanner.scan_objects import Spectrum
from wwb_scanner.scanner.config import ScanConfig

_TMP = os.path.join(tempfile.gettempdir(), 'tmp_deep_tests')


def _tmpdir():
    os.makedirs(_TMP, exist_ok=True)
    return tempfile.mkdtemp(prefix='t_', dir=_TMP)


# SEC-NPZ-NAMES (S2): namelist() без лимита числа членов
def test_npz_member_count_is_bounded():
    d = np.zeros(2, dtype=[('frequency', '<f8'), ('dbFS', '<f8')])
    d['frequency'] = [470.0, 470.025]
    d['dbFS'] = [-95.0, -94.0]
    p = os.path.join(_tmpdir(), 'many.npz')
    arrays = {'sample_data': d}
    for i in range(2000):
        arrays['extra_%d' % i] = np.zeros(1)
    np.savez(p, **arrays)
    # импорт архива с неограниченным числом членов должен быть отклонён (лимит)
    with pytest.raises(ValueError):
        Spectrum.import_from_file(p)


# DSPC-01 (S3): tile_keep_ratio / tile_center_gap_hz не валидируются в check()
def test_tile_keep_ratio_zero_refused():
    cfg = ScanConfig()
    cfg['sampling']['tile_keep_ratio'] = 0
    assert cfg.check() is not None


def test_tile_keep_ratio_negative_refused():
    cfg = ScanConfig()
    cfg['sampling']['tile_keep_ratio'] = -0.1
    assert cfg.check() is not None


def test_tile_keep_gap_exceeding_refused():
    cfg = ScanConfig()
    cfg['sampling']['tile_center_gap_hz'] = 2.0e6  # >= half*rs (1.2e6)
    assert cfg.check() is not None


# FMT-02 (S3): импорт sdb2 игнорирует freq_units
def test_sdb2_freq_units_mhz_is_honored():
    xml = ('<?xml version="1.0"?><scan_data_source>'
           '<data_sets no_data_value="-140">'
           '<freq_set><f>572.0</f><f>573.0</f></freq_set>'
           '<data_set freq_units="MHz" date_time="1700000000000"><v>-95</v><v>-94</v></data_set>'
           '</data_sets></scan_data_source>')
    p = os.path.join(_tmpdir(), 'mhz.sdb2')
    with open(p, 'w', encoding='utf-8') as f:
        f.write(xml)
    sp = Spectrum.import_from_file(p)
    # freq_units=MHz: 572.0 -> 572 МГц, а не 0.572
    assert float(sp.sample_data['frequency'].max()) > 500.0
