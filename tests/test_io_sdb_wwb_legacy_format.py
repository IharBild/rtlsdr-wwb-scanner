"""V23.1.1: .sdb - the XML scan file of WWB 7 that has no <freq_set>: one
<data_set start_freq stop_freq step_freq> with <v> values only. Layout taken
from WWB's own re-save of an exported scan (04.12.2026)."""
import re

import numpy as np

from wwb_scanner.file_handlers.exporters import BaseExporter
from wwb_scanner.file_handlers.importers import BaseImporter
from wwb_scanner.scan_objects.spectrum import Spectrum


def _spectrum_with_gap():
    f = np.concatenate([np.arange(600., 601., 0.025), np.arange(602., 603., 0.025)])
    sp = Spectrum()
    sp.add_sample_set(frequency=f, dbFS=np.full(f.size, -85.), force_lower_freq=True)
    return sp, f


def test_sdb_is_written_like_wwb_writes_it(tmp_path):
    sp, f = _spectrum_with_gap()
    p = str(tmp_path / 'a.sdb')
    BaseExporter.export_to_file(spectrum=sp, filename=p)
    raw = open(p, 'rb').read()
    text = raw.decode('utf-8')
    assert '<freq_set' not in text
    assert 'no_data_value="-140"' in text
    assert '<markers/>' in text
    assert re.search(r'<data_set index="0" freq_units="KHz" ampl_units="dBm" '
                     r'start_freq="600000.0" stop_freq="602975.0" step_freq="25.000"', text)
    vals = [float(x) for x in re.findall(r'<v>([^<]*)</v>', text)]
    assert len(vals) == 120                       # 600.000 ... 602.975 on 25 kHz
    assert vals.count(-140.) == 40                # the gap 601.000 ... 601.975


def test_sdb_roundtrip_keeps_the_gap(tmp_path):
    sp, f = _spectrum_with_gap()
    p = str(tmp_path / 'b.sdb')
    BaseExporter.export_to_file(spectrum=sp, filename=p)
    back = BaseImporter.import_file(p)
    fb = np.asarray(back.sample_data.frequency, float)
    assert fb.size == 80
    assert not np.any((fb > 600.975 + 1e-6) & (fb < 602. - 1e-6))
