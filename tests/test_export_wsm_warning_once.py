"""V23.1.1: the status line said "WSM export: N points were not measured..." twice (the
exporter built the data twice) and did not say what WSM does with such points: WSM has
no 'not scanned' mark, it treats an unscanned frequency as free and may place a
microphone there (checked in WSM by the owner, 04.12.2026)."""
import logging

import numpy as np

from wwb_scanner.file_handlers.exporters import BaseExporter
from wwb_scanner.scan_objects.spectrum import Spectrum


class _Grab(logging.Handler):
    def __init__(self):
        super().__init__(logging.WARNING)
        self.msgs = []

    def emit(self, record):
        self.msgs.append(record.getMessage())


def _export(tmp_path):
    f = np.concatenate([518 + np.arange(0, 100) * 0.025, 530 + np.arange(0, 100) * 0.025])
    sp = Spectrum()
    sp.add_sample_set(frequency=f, dbFS=np.full(f.size, -85.), force_lower_freq=True)
    h, log = _Grab(), logging.getLogger('wwb_scanner.status')
    log.addHandler(h)
    try:
        BaseExporter.export_to_file(spectrum=sp, filename=str(tmp_path / 'w.csv'),
                                    frequency_format='wsm')
    finally:
        log.removeHandler(h)
    return h.msgs


def test_unmeasured_warning_is_given_once(tmp_path):
    msgs = _export(tmp_path)
    assert sum('were not measured' in m for m in msgs) == 1


def test_warning_says_wsm_treats_unscanned_as_free(tmp_path):
    msgs = _export(tmp_path)
    assert sum('WSM treats frequencies that were not scanned as free' in m for m in msgs) == 1
