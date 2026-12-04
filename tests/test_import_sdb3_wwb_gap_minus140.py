"""V23.1.1: WWB re-saves a scan with gaps as an sdb3 whose gap points hold the
raw value -140 while the header still says NoDataValue -1400 (checked on
WWB's own re-save of a scan with gaps, 04.12.2026). Such points are gaps."""
import numpy as np

from wwb_scanner.file_handlers.exporters import sdb3_bytes
from wwb_scanner.file_handlers.importers import BaseImporter


def test_sdb3_import_reads_minus140_as_a_gap(tmp_path):
    f = np.arange(600000, 600000 + 25 * 40, 25)
    dB = np.full(f.size, -80.)
    dB[10:20] = -140.                      # the way WWB writes a gap
    p = tmp_path / 'wwb_gap.sdb3'
    p.write_bytes(sdb3_bytes(f, dB, title='wwb_gap'))   # no no_data mask: raw -140
    sp = BaseImporter.import_file(str(p))
    got = np.asarray(sp.sample_data.frequency, float)
    assert got.size == 30
    lo, hi = f[10] / 1000., f[19] / 1000.
    assert not np.any((got >= lo - 1e-9) & (got <= hi + 1e-9))
