"""USA: FCC rules and the Shure band variants sold there (checked 2026-12)."""
import pytest

from wwb_scanner import bands


def status(mhz):
    return bands.regions('US', mhz - 0.005, mhz + 0.005)[0]['status']


@pytest.mark.parametrize('mhz, expected', [
    (190.0, 'allowed'), (471.0, 'allowed'), (607.9, 'allowed'),
    (608.1, 'no'), (613.9, 'no'),              # TV channel 37
    (614.1, 'allowed'), (615.9, 'allowed'),    # 600 MHz guard band
    (616.5, 'no'), (630.0, 'no'), (652.5, 'no'),
    (653.1, 'licence'), (656.9, 'licence'),    # Part 74 only
    (657.1, 'allowed'), (662.9, 'allowed'),
    (663.1, 'no'), (697.9, 'no'), (700.0, 'no'), (805.9, 'no'),
    (915.0, 'allowed'),
    (942.0, 'licence'), (950.0, 'licence'), (955.0, 'licence'), (958.0, 'licence'),
    (1480.0, 'licence'),
    (850.0, 'unknown'), (952.5, 'unknown'), (300.0, 'unknown'),
])
def test_us_status_at_a_frequency(mhz, expected):
    assert status(mhz) == expected


def test_us_does_not_inherit_the_european_rules():
    # 863-865 is licence-free in Europe and nothing of the kind in the USA
    assert status(864.0) == 'unknown'


def test_us_entry_names_its_source_and_check_date():
    us = bands.COUNTRIES['US']
    assert '15.236' in us['source'] and '74.802' in us['source']
    assert '2026-12' in us['source']
    assert us['url'].startswith('https://www.ecfr.gov/')


@pytest.mark.parametrize('system, band, ranges', [
    ('PSM 300', 'G20', [(488, 512)]),
    ('PSM 300', 'J13', [(566, 590)]),
    ('PSM 900', 'G6', [(470, 506)]),
    ('PSM 900', 'G7', [(506, 542)]),
    ('PSM 1000', 'G10', [(470, 542)]),
    ('PSM 1000', 'J8A', [(554, 608), (614, 616)]),
    ('QLX-D', 'G50', [(470, 534)]),
    ('QLX-D', 'H50', [(534, 598)]),
    ('QLX-D', 'J50A', [(572, 608), (614, 616)]),
    ('ULX-D', 'G50', [(470, 534)]),
    ('SLX-D', 'G58', [(470, 514)]),
    ('SLX-D', 'J52', [(558, 602), (614, 616)]),
    ('Axient Digital', 'G57', [(470, 608), (614, 616)]),
    ('Axient Digital', 'K54', [(606, 608), (614, 616), (653, 663)]),
    ('BLX', 'H9', [(512, 542)]),
    ('BLX', 'J11', [(596, 616)]),
])
def test_us_system_band(system, band, ranges):
    s = bands.SYSTEMS_BY_ID[bands._sys_id('Shure', system, band)]
    assert s['ranges'] == [(float(a), float(b)) for a, b in ranges]


def test_system_ids_are_unique():
    assert len(bands.SYSTEMS_BY_ID) == len(bands.SYSTEMS)
