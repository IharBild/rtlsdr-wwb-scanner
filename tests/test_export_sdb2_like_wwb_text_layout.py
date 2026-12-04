"""V23.1.1: the text layout of .sdb2 / .sdb as WWB 7.9 re-saves it (04.12.2026,
WWB's re-save of our file next to ours): 4 spaces, LF line ends on every system,
no line end after the last tag, the name attribute with '/'."""
import numpy as np
import pytest

from wwb_scanner.file_handlers.exporters import BaseExporter
from wwb_scanner.scan_objects.spectrum import Spectrum


def _sp():
    f = 600. + np.arange(0, 40) * 0.025
    sp = Spectrum()
    sp.add_sample_set(frequency=f, dbFS=np.full(f.size, -85.), force_lower_freq=True)
    return sp


@pytest.mark.parametrize('ext', ['sdb2', 'sdb'])
def test_xml_scan_file_has_the_layout_of_wwb(tmp_path, ext):
    p = str(tmp_path / ('x.' + ext))
    BaseExporter.export_to_file(spectrum=_sp(), filename=p)
    raw = open(p, 'rb').read()
    assert b'\r' not in raw
    assert b'\t' not in raw
    assert not raw.endswith(b'\n')
    assert raw.endswith(b'</scan_data_source>')
    lines = raw.decode('utf-8').split('\n')
    assert lines[2] == '    <data_sets count="1" no_data_value="-140">'
    assert lines[-2] == '    <markers/>'
    assert '\\' not in lines[1]
