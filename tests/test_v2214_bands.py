"""V22.14, block 8: bands checked against their sources on 27.11.2026.

w3b-001  Shure S8 is 823-832 MHz (PSM 300, BLX); 863-865 MHz is T11. The two
         parts together are the SLX-D / QLX-D / ULX-D S50.
w3b-003  Lithuania: tuning range A4 is 733-757.5 MHz (ERC/REC 25-10 Annex 4).
w3b-005  Serbia: the CEPT table ends at 786 MHz.
"""
import pytest

from wwb_scanner import bands as B


def _ranges(maker, system, band):
    found = [s for s in B.SYSTEMS if s['id'] == '%s|%s|%s' % (maker, system, band)]
    assert len(found) == 1
    return [tuple(r) for r in found[0]['ranges']]


@pytest.mark.parametrize('system', ['PSM 300', 'BLX'])
def test_s8_is_one_range(system):
    assert _ranges('Shure', system, 'S8') == [(823, 832)]
    assert _ranges('Shure', system, 'T11') == [(863, 865)]


@pytest.mark.parametrize('system', ['QLX-D', 'ULX-D', 'SLX-D'])
def test_s50_keeps_both_ranges(system):
    assert _ranges('Shure', system, 'S50') == [(823, 832), (863, 865)]


def _status(code, f):
    return [p for p in B.regions(code) if p['lo'] <= f < p['hi']][0]['status']


@pytest.mark.parametrize('code, f, want', [
    ('LT', 600.0, 'light'), ('LT', 698.0, 'limited'), ('LT', 710.0, 'no'),
    ('LT', 733.0, 'limited'), ('LT', 757.4, 'limited'), ('LT', 757.6, 'no'),
    ('LT', 757.99, 'no'), ('LT', 760.0, 'no'), ('LT', 1500.0, 'no'),
    ('RS', 693.9, 'allowed'), ('RS', 694.0, 'unknown'), ('RS', 785.9, 'unknown'),
    ('RS', 786.5, 'unknown'),
])
def test_status_at_the_edges(code, f, want):
    assert _status(code, f) == want


def test_serbia_note_ends_at_786():
    notes = [p for p in B.regions('RS') if 'possible up to 786' in p['note']]
    assert [(p['lo'], p['hi']) for p in notes] == [(694.0, 786.0)]
