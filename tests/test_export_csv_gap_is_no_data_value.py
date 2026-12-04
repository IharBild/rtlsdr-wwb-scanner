"""V23.1.1 (owner, 04.12.2026, checked in Shure WWB 7.9): a gap of a scan in the Shure CSV
is written as -140.0, the no-data value of .sdb2 (WWB shows it hatched as not scanned).
Rows left out were drawn by WWB as a straight line, -120 as a measured level, -1400 gave
artefacts. Read back, -140 rows are a gap again."""
import io
import os

import numpy as np

from wwb_scanner.file_handlers import exporters as E
from wwb_scanner.file_handlers.importers import BaseImporter
from wwb_scanner.scan_objects.spectrum import Spectrum


def _two_ranges():
    f = np.concatenate([518 + np.arange(0, 400) * 0.025, 686 + np.arange(0, 400) * 0.025])
    sp = Spectrum()
    sp.name = 'two'
    sp.add_sample_set(frequency=f, dbFS=np.full(f.size, -85.), force_lower_freq=True)
    return sp


def test_shure_csv_writes_the_gap_as_no_data_value(tmpdir):
    p = str(tmpdir.join('g.csv'))
    _two_ranges().export_to_file(filename=p, frequency_format='khz')
    rows = [l.split(',') for l in io.open(p).read().split('\n')]
    fk = np.array([int(r[0]) for r in rows])
    v = np.array([float(r[1]) for r in rows])
    assert np.all(np.diff(fk) == 25), 'a regular 25 kHz grid with no holes'
    gap = (fk > 528000) & (fk < 686000)
    assert gap.sum() > 6000 and np.all(v[gap] == E.NO_DATA_DB)
    assert rows[int(np.argmax(gap))][1] == '-140.0'
    inside = (fk <= 527975) | ((fk >= 686000) & (fk <= 695975))
    assert np.all(v[inside] == -85.)


def test_a_csv_read_back_has_no_points_in_the_gap(tmpdir):
    p = str(tmpdir.join('g.csv'))
    _two_ranges().export_to_file(filename=p, frequency_format='khz')
    back = BaseImporter.import_file(p)
    fb = np.asarray(back.sample_data.frequency, float)
    yb = np.asarray(back.sample_data['dbFS'], float)
    assert not ((fb > 529) & (fb < 685)).any()
    assert yb.min() > E.NO_DATA_DB + 40
    assert fb.min() < 519 and fb.max() > 695
