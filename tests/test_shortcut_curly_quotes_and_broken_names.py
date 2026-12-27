"""Deep test of 27.12.2026: E-5 - PowerShell ends a single-quoted string at the curly quotes too (a folder
"O’Neil"); E-7 - a name with a broken character of a foreign session stopped the WSM export."""
import numpy as np
import pytest

from wwb_scanner import shortcut
from wwb_scanner.file_handlers import exporters
from wwb_scanner.scan_objects import Spectrum


@pytest.mark.parametrize('quote', ["'", '\u2018', '\u2019', '\u201a', '\u201b'])
def test_every_single_quote_of_powershell_is_doubled(quote):
    line = [l for l in shortcut.powershell_script('C:\\O%sNeil\\a.exe' % quote, 'i', 'w', 'd').splitlines()
            if 'TargetPath' in l][0]
    assert line.endswith("= 'C:\\O%s%sNeil\\a.exe'" % (quote, quote))


def test_the_wsm_file_is_written_for_a_name_with_a_broken_character(tmp_path):
    spectrum = Spectrum(name='hall \ud800')
    for mhz in np.round(np.arange(500, 501.0001, .025), 4):
        spectrum.add_sample(frequency=float(mhz), dbFS=-90., is_center_frequency=False)
    path = tmp_path / 'w.csv'
    exporters.CSVExporter.export_to_file(spectrum=spectrum, filename=str(path), frequency_format='wsm')
    assert path.read_text(encoding='utf-8').startswith('Receiver;RTL-SDR hall ?')
