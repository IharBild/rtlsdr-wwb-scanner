"""V23.4 (expert review ARCH-17): CSV with a tab between the columns or with quotes round the numbers is read."""
import pytest

from wwb_scanner.file_handlers.importers import BaseImporter


def _read(tmpdir, text, name='s.csv'):
    path = tmpdir.join(name)
    path.write(text)
    return BaseImporter.import_file(str(path))


def _rows(n=20, sep=',', quote='', dec='.'):
    out = []
    for i in range(n):
        f = ('%.3f' % (470.0 + 0.025 * i)).replace('.', dec)
        v = ('%.1f' % (-90.0 - i % 5)).replace('.', dec)
        out.append(quote + f + quote + sep + quote + v + quote)
    return '\n'.join(out) + '\n'


@pytest.mark.parametrize('kw', [dict(sep='\t'), dict(sep=','), dict(sep=',', quote='"'), dict(sep='\t', quote='"'),
                                dict(sep=';', quote='"', dec=','), dict(sep='\t', dec=',')])
def test_the_same_scan_in_every_spelling(tmpdir, kw):
    sp = _read(tmpdir, _rows(**kw))
    data = sp.sample_data.data
    assert data.size == 20
    assert data['frequency'][0] == pytest.approx(470.0) and data['dbFS'][0] == pytest.approx(-90.0)


def test_a_header_line_is_still_skipped(tmpdir):
    sp = _read(tmpdir, 'Frequency\tLevel\n' + _rows(sep='\t'))
    assert sp.sample_data.data.size == 20
