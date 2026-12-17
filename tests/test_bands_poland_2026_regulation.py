"""17.12.2026 (expert review PRO-21): Poland. The table followed the regulation of 2022 (Dz.U. 2022 poz. 567) and
EU Decision 2014/641. Since 17.11.2026 the Rozporządzenie Ministra Cyfryzacji of 12.11.2026 (Dz.U. 2026 poz. 1500)
lists, in its annex 15, the PMSE devices that need no radio licence; EU Decision (EU) 2025/105 replaced 2014/641 on
01.07.2025. Source: eli.gov.pl/api/acts/DU/2026/1500 (text read 16.12.2026), eur-lex.europa.eu/eli/dec_impl/2025/105/oj."""
import pytest

from wwb_scanner import bands as B


def _at(f):
    got = B.regions('PL', f - 0.01, f + 0.01)
    return got[0] if got else None


@pytest.mark.parametrize('f', [29.8, 35.0, 46.9])
def test_the_vhf_low_band_29_7_to_47_is_open_without_a_licence(f):
    assert _at(f)['status'] == 'free'


@pytest.mark.parametrize('f', [29.0, 47.5])
def test_just_outside_that_range_nothing_is_promised(f):
    r = _at(f)
    assert r is None or r['status'] in ('unknown', 'no')


def test_the_ism_part_of_the_low_band_says_that_interference_must_be_accepted():
    r = _at(40.68)
    assert r['status'] == 'free' and 'ISM' in r['note']


@pytest.mark.parametrize('f', [174.5, 200.0, 215.5])
def test_174_to_216_needs_no_radio_licence(f):
    assert _at(f)['status'] == 'free'


@pytest.mark.parametrize('f,want', [(821.2, 'no'), (821.7, 'free'), (823.5, 'free'), (825.9, 'free'),
                                    (826.1, 'free'), (831.9, 'free'), (832.5, 'no')])
def test_the_800_mhz_ranges_follow_decision_2025_105_numbers_94_and_95(f, want):
    assert _at(f)['status'] == want


def test_821_5_to_823_is_no_longer_swallowed_by_the_mobile_guard_band():
    assert _at(822.0)['status'] == 'free'


@pytest.mark.parametrize('f', [1350.0 + 10, 1380.0, 1520.0])
def test_bands_that_are_not_in_annex_15_stay_not_allowed(f):
    assert _at(f)['status'] == 'no'


def test_the_old_decision_is_not_cited_any_more_and_the_new_one_is():
    text = ' '.join(r[3] for r in B.COUNTRIES['PL']['rules']) + ' ' + str(B.COUNTRIES['PL']['source']) \
           + ' ' + str(B.COUNTRIES['PL']['note'])
    assert '2014/641' not in text
    assert '2025/105' in text


def test_the_entry_names_the_act_and_the_date_of_the_check():
    c = B.COUNTRIES['PL']
    text = str(c['source']) + ' ' + str(c['note'])
    assert '2026 poz. 1500' in text and '2026-12' in text
    assert c['regulator'] == 'UKE'


def test_the_unverified_power_limit_is_marked_as_such():
    notes = ' '.join(r[3] for r in B.COUNTRIES['PL']['rules'])
    assert 'not re-checked' in notes
