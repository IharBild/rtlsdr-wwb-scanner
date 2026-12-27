"""Intermodulation between own transmitters (25.12.2026). The expected
products are worked out by hand from 500, 501 and 504 MHz."""
import pytest

from wwb_scanner import intermod

NONE = dict(ch_ch=0, imd_2t3o=0, imd_2t5o=0, imd_2t7o=0, imd_2t9o=0, imd_3t3o=0)


def only(**kw):
    return dict(NONE, **kw)


def found(freqs, spacing):
    got = intermod.check([(f, '') for f in freqs], spacing)
    return sorted((h['kind'], h['victim'], h['sources'], round(h['offset_khz'])) for h in got['hits'])


@pytest.mark.parametrize('kind, victim, sources', [
    ('imd_2t3o', 499.0, (500.0, 501.0)),    # 2*500 - 501
    ('imd_2t5o', 498.0, (500.0, 501.0)),    # 3*500 - 2*501
    ('imd_2t7o', 497.0, (500.0, 501.0)),    # 4*500 - 3*501
    ('imd_2t9o', 496.0, (500.0, 501.0)),    # 5*500 - 4*501
])
def test_two_transmitter_products(kind, victim, sources):
    assert (kind, victim, sources, 0) in found([500.0, 501.0, victim], only(**{kind: 100}))


def test_equal_spacing_hits_from_both_sides():
    # 499, 500, 501: 2*500 - 501 = 499 and 2*500 - 499 = 501
    assert found([500.0, 501.0, 499.0], only(imd_2t3o=100)) == [
        ('imd_2t3o', 499.0, (500.0, 501.0), 0), ('imd_2t3o', 501.0, (500.0, 499.0), 0)]


def test_two_transmitter_product_above_the_pair():
    assert found([500.0, 501.0, 502.0], only(imd_2t3o=100)) == [
        ('imd_2t3o', 500.0, (501.0, 502.0), 0), ('imd_2t3o', 502.0, (501.0, 500.0), 0)]


def test_three_transmitter_product():
    # 500 + 504 - 501 = 503
    got = found([500.0, 501.0, 504.0, 503.0], only(imd_3t3o=50))
    assert ('imd_3t3o', 503.0, (500.0, 504.0, 501.0), 0) in got


def test_each_three_transmitter_product_is_listed_once():
    got = found([500.0, 501.0, 504.0, 503.0], only(imd_3t3o=50))
    assert len(got) == len(set((v, frozenset(s[:2]), s[2]) for _, v, s, _ in got))


def test_a_product_is_never_blamed_on_the_victim_itself():
    for _, victim, sources, _ in found([500.0, 501.0, 502.0, 503.0],
                                       only(imd_2t3o=100, imd_3t3o=100)):
        assert victim not in sources


@pytest.mark.parametrize('victim, offset', [(499.075, 75), (498.925, -75)])
def test_the_distance_from_the_product_is_signed(victim, offset):
    assert found([500.0, 501.0, victim], only(imd_2t3o=100))[0][3] == offset


def test_exactly_the_spacing_is_enough():
    assert found([500.0, 501.0, 499.1], only(imd_2t3o=100)) == []
    assert found([500.0, 501.0, 499.099], only(imd_2t3o=100)) != []


def test_zero_spacing_means_not_checked():
    assert found([500.0, 501.0, 499.0, 498.0], NONE) == []


def test_carriers_that_are_too_close():
    assert found([500.0, 500.3], only(ch_ch=350)) == [('ch_ch', 500.3, (500.0,), 300)]


def test_two_channels_on_one_frequency_are_reported():
    assert found([500.0, 500.0], only(ch_ch=350)) == [('ch_ch', 500.0, (500.0,), 0)]


def test_many_frequencies_count_everything_and_list_the_closest():
    got = intermod.check([(500.0 + 0.4 * i, '') for i in range(60)], only(imd_2t3o=100, imd_3t3o=100), limit=10)
    assert len(got['hits']) == 10
    assert got['total'] > 1000
    assert got['total'] == sum(got['counts'].values())


def test_report_names_the_transmitters():
    text = intermod.report([(500.0, 'Vox'), (501.0, 'Gtr'), (499.0, 'Bass')], only(imd_2t3o=100))
    assert '499.000 Bass: 2T3O of 500.000 Vox and 501.000 Gtr, 0 kHz' in text


def test_report_of_a_clean_set_says_what_was_checked():
    text = intermod.report([(500.0, ''), (502.3, '')], only(ch_ch=350, imd_2t3o=75))
    assert 'No conflicts' in text and 'carriers 350' in text and '2T3O 75' in text
    assert '2T5O' not in text


def test_report_needs_two_frequencies_and_a_spacing():
    assert 'two' in intermod.report([(500.0, '')], only(ch_ch=350))
    assert 'zero' in intermod.report([(500.0, ''), (501.0, '')], NONE)
