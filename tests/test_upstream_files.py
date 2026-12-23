"""Rules of the original file handlers that no test held (mutation testing, 22.12.2026)."""
import xml.etree.ElementTree as ET

import numpy as np

from wwb_scanner.file_handlers.exporters import BaseExporter, WWBExporter
from wwb_scanner.file_handlers.importers import BaseImporter
from wwb_scanner.scan_objects.spectrum import Spectrum
from wwb_scanner.utils.color import Color

FREQS = 470. + np.arange(40) * 0.025


def scan(**kw):
    sp = Spectrum(name='hall', **kw)
    sp.add_sample_set(frequency=FREQS, dbFS=np.linspace(-100., -61., 40))
    return sp


def test_the_colour_of_a_curve_is_written_to_the_wwb_file_and_read_back(tmp_path):
    path = str(tmp_path / 'a.sdb2')
    scan(color=Color({'r': 1., 'g': 0.4, 'b': 0.})).export_to_file(filename=path)
    assert ET.parse(path).getroot().get('color') == '#ff6600'       # 0.4 x 255 = 102 = 0x66
    assert BaseImporter.import_file(path).color == [1., 0.4, 0., 1.]


def test_a_wwb_scan_is_called_by_the_name_in_the_file(tmp_path):
    """WWB keeps the name of a scan in the root element, whatever the file is called."""
    path = tmp_path / 'a.sdb2'
    scan().export_to_file(filename=str(path))
    text = path.read_text(encoding='utf-8')
    name = ET.fromstring(text.encode('utf-8')).get('name')
    path.write_text(text.replace('name="%s"' % name, 'name="Main hall, evening"'), encoding='utf-8')
    assert BaseImporter.import_file(str(path)).name == 'Main hall, evening'


def test_the_file_gets_the_extension_of_its_format(tmp_path):
    """The WWB writer called directly with another (or no) extension: WWB opens files by extension."""
    for typed in ('b', 'b.xml'):
        ex = WWBExporter(spectrum=scan(), filename=str(tmp_path / typed))
        assert ex.filename == str(tmp_path / 'b.sdb2')
    assert WWBExporter(spectrum=scan(), filename='b.SDB2').filename == 'b.SDB2'


def test_a_csv_in_capitals_is_written_as_csv(tmp_path):
    ex = BaseExporter.export_to_file(spectrum=scan(), filename=str(tmp_path / 'c.CSV'))
    assert ex.filename == str(tmp_path / 'c.csv')
    lines = (tmp_path / 'c.csv').read_bytes().split(b'\r\n')
    assert lines[0] == b'470.0,-100.0' and lines[-1] == b'470.975,-61.0' and len(lines) == 40
