"""V22.14 "Bands", Belarus: SCRF decision 12K/12, annex 10 (ed. 06.09.2022)."""
import pytest

from wwb_scanner import bands as B


def _at(f):
    return B.regions('BY', f - 0.001, f + 0.001)[0]


@pytest.mark.parametrize('f,want', [
    (25, 'unknown'), (29.69, 'unknown'), (29.71, 'free'), (46.99, 'free'), (47.01, 'unknown'),
    (58, 'unknown'),                    # a single frequency without a width: not in the table
    (70, 'free'), (80, 'unknown'), (89, 'free'), (96, 'no'), (104, 'free'), (110, 'unknown'),
    (143.99, 'unknown'), (145, 'free'), (146.99, 'free'), (147.01, 'no'), (150.99, 'no'),
    (151.01, 'free'), (162.8, 'no'), (163.01, 'free'), (168.49, 'free'), (170, 'no'),
    (173.99, 'no'), (174.01, 'free'), (215.99, 'free'), (216.01, 'free'), (229.99, 'free'),
    (230.01, 'unknown'), (433, 'unknown'),
    (469.99, 'unknown'), (470.01, 'free'), (600, 'free'), (693.99, 'free'), (694.01, 'allowed'),
    (720, 'allowed'), (785.99, 'allowed'), (786.01, 'allowed'), (788.99, 'allowed'), (789.5, 'unknown'),
    (790.01, 'no'), (822.99, 'no'), (823.01, 'free'), (831.99, 'free'), (832.01, 'no'),
    (861.99, 'no'), (862.5, 'unknown'), (863.01, 'free'), (864.99, 'free'), (865.01, 'unknown'),
    (868, 'unknown'),                   # 865-870 was only a rule for the 2019 Games
    (900, 'no'), (940, 'no'), (1349.9, 'unknown'), (1375, 'free'), (1450, 'unknown'),
    (1500, 'limited'), (1520, 'limited'), (1600, 'unknown'), (1658, 'no'), (1730, 'no'),
])
def test_by_status_at_frequency(f, want):
    assert _at(f)['status'] == want


@pytest.mark.parametrize('f,text', [
    (40, '10 mW'), (70, '20 mW'), (180, '50 mW'), (220, '20 mW'), (600, '50 mW ERP'),
    (720, 'check that the frequency is empty'), (787, '12 mW'), (824, 'body-worn up to 100 mW'), (828, '100 mW EIRP'),
    (864, '10 mW'), (1500, 'indoor only'), (1520, 'indoor only'),
])
def test_by_conditions(f, text):
    assert text in _at(f)['note']


def test_by_source_and_expiry():
    c = B.COUNTRIES['BY']
    assert '12K/12' in c['source'] and '30.09.2027' in c['source']
    assert 'checked 2026-11' in c['source']
    assert c['url'].startswith('https://') and c['regulator']
    assert 'not checked' in c['note']


def test_by_above_dongle_range_is_listed():
    r = B.regions('BY', 1786, 1800)
    assert [p['status'] for p in r] == ['free']


@pytest.mark.parametrize('sys_id,want', [
    ('Shure|QLX-D|G51', 'free'), ('Shure|QLX-D|V51', 'free'), ('Shure|ULX-D|P51', 'allowed'),
    ('Shure|SLX-D|S50', 'free'), ('Shure|PSM 900|R22', 'no'),
    ('Shure|PSM 900|Q15', 'unknown'),       # 750-790: 789-790 is in no list
    ('Sennheiser|ew 100 G3/G4|E', 'no'),
])
def test_by_system_summary(sys_id, want):
    assert B.system_summary('BY', sys_id)['status'] == want
