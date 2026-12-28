"""Deep test of 27.12.2026, C-4: an error in a step after the last tile left a fully measured scan uncropped,
uncleaned and out of the history."""
import logging

import numpy as np
import pytest

from sim import run_scan
from wwb_scanner.scanner import sample_processing as SP
from wwb_scanner.utils import dbstore

STEPS = ['retry_failed_tiles', 'remeasure_neighbours', 'remove_images', 'report_pll', 'report_overload']


@pytest.mark.parametrize('name', STEPS)
def test_the_measured_scan_is_cropped_saved_and_reported(monkeypatch, tmpdir, caplog, name):
    def boom(*args, **kwargs):
        raise MemoryError('injected')
    monkeypatch.setattr(SP.SampleCollection, name, boom)
    with caplog.at_level(logging.INFO, logger='wwb_scanner'):
        scanner = run_scan(monkeypatch, tmpdir, 470, 480)[0]
    assert scanner.error is None
    f = np.asarray(scanner.spectrum.sample_data['frequency'])
    assert 470. <= f.min() < 470.1 and 479.9 < f.max() <= 480.
    assert len(list(dbstore.db_store.get_all_scans())) == 1
    said = [r for r in caplog.records if r.name == 'wwb_scanner.status']
    assert said[-1].levelno == logging.WARNING and 'after the last tile failed' in said[-1].getMessage()
