"""V23.1.1: sdb3 with whole dB turned the noise floor (+-0.5 dB) into a flat line in WWB
(owner, 04.12.2026). "Scale Factor" 10 keeps 0.1 dB; WWB 7.9 opens such a file, shows the
noise and hatches the gaps (checked by the owner on 04.12.2026)."""
import numpy as np

from wwb_scanner.file_handlers.exporters import BaseExporter
from wwb_scanner.file_handlers.importers import BaseImporter
from wwb_scanner.scan_objects.spectrum import Spectrum


def test_sdb3_export_keeps_a_tenth_of_a_db(tmp_path):
    f = 600. + np.arange(0, 200) * 0.025
    y = -90. + 0.4 * np.sin(np.arange(200))           # noise floor of +-0.4 dB
    sp = Spectrum()
    sp.add_sample_set(frequency=f, dbFS=y, force_lower_freq=True)
    p = str(tmp_path / 'n.sdb3')
    BaseExporter.export_to_file(spectrum=sp, filename=p)
    back = BaseImporter.import_file(p)
    yb = np.asarray(back.sample_data['dbFS'], float)
    assert b'"Scale Factor" : 10' in open(p, 'rb').read()
    assert np.unique(np.round(yb, 1)).size > 5           # not a flat line
    assert np.max(np.abs(yb - y)) <= 0.051
