"""V23.4 (expert review ARCH-5): the .sdb2 / .sdb writer put 100 000 elements through minidom and took 3.5 s in the
window thread. The big lists are now written as text; the bytes must stay exactly the same."""
import io
import time
import xml.dom.minidom as minidom
import xml.etree.ElementTree as ET

import numpy as np
import pytest

from wwb_scanner.file_handlers import exporters as ex
from wwb_scanner.scan_objects.spectrum import Spectrum


def _spectrum(n, gap=False, name='Stage <left> & "right"'):
    sp = Spectrum()
    sp.name = name
    f = 470.0 + 0.025 * np.arange(n)
    db = -90.0 + 3.0 * np.sin(np.arange(n) / 7.0)
    if gap:
        keep = np.ones(n, bool)
        keep[n // 3:n // 3 + 40] = False
        f, db = f[keep], db[keep]
    sp.add_sample_set(frequency=f, dbFS=db)
    return sp


def _old_bytes(exporter):
    """The writer before V23.4, kept here as the reference."""
    tree = exporter.build_data()
    fd = io.BytesIO()
    tree.write(fd, encoding='UTF-8', xml_declaration=True)
    doc = minidom.parseString(fd.getvalue())
    s = doc.toprettyxml(indent='    ', newl='\n', encoding='UTF-8')
    if isinstance(s, bytes):
        s = s.decode('UTF-8')
    return s.rstrip('\n').encode('utf-8')


@pytest.mark.parametrize('cls,ext', [(ex.WWBExporter, 'sdb2'), (ex.WWBLegacyExporter, 'sdb')])
@pytest.mark.parametrize('n,gap', [(400, False), (400, True), (3000, False), (6, False)])
def test_the_bytes_are_those_of_the_old_writer(tmpdir, monkeypatch, cls, ext, n, gap):
    import uuid
    monkeypatch.setattr(uuid, 'uuid4', lambda: uuid.UUID(int=12345))
    sp = _spectrum(n, gap)
    path = str(tmpdir.join('a.' + ext))
    cls.export_to_file(spectrum=sp, filename=path)
    reference = cls(spectrum=sp, filename=path)
    assert open(path, 'rb').read() == _old_bytes(reference)


def test_a_full_scan_is_written_in_well_under_a_second(tmpdir):
    sp = _spectrum(70000)
    path = str(tmpdir.join('big.sdb2'))
    t0 = time.time()
    ex.WWBExporter.export_to_file(spectrum=sp, filename=path)
    assert time.time() - t0 < 0.7       # 0.89 s before V23.4 and 0.39 s after, in the same sandbox
