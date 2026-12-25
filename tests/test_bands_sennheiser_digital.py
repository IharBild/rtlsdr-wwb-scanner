"""SLX-D J52 and the Sennheiser digital families (25.12.2026).

Expected values are those of the manufacturers:
* Shure SLX-D spec sheet and user guide: J52 is 558-602 and 614-616 MHz
* docs.cloud.sennheiser.com, EW-D "Specifications > System" (EW-D and EW-DX)
* docs.cloud.sennheiser.com, Digital 6000 instruction manual 07/2026
"""
import pytest

from wwb_scanner import bands

J52 = [(558.0, 602.0), (614.0, 616.0)]

EW_D = {
    'Q1-6': [(470.2, 526)], 'R1-6': [(520, 576)], 'R4-9': [(552, 607.8)],
    'S1-7': [(606.2, 662)], 'S4-7': [(630, 662)], 'S7-10': [(662, 693.8)],
    'T1/7': [(694.5, 702.7), (748.3, 757.7)], 'T12': [(806.125, 809.75)],
    'T13-14': [(819.2, 823)], 'U1/5': [(823.2, 831.8), (863.2, 864.8)],
    'V3-4': [(925.2, 937.3)], 'Y1-3': [(1785.2, 1799.8)],
}
EW_DX = {
    'Q1-9': [(470.2, 550)], 'R1-9': [(520, 607.8)], 'S1-10': [(606.2, 693.8)],
    'S2-10': [(614.2, 693.8)], 'S4-10': [(630, 693.8)],
    'U1/5': [(823.2, 831.8), (863.2, 864.8)], 'V3-4': [(925.2, 937.3)],
    'V5-7': [(941.7, 951.8), (953.05, 956.05), (956.65, 959.65)],
    'W5-6': [(1240.1, 1251.875), (1253.125, 1259.9)],
    'Y1-3': [(1785.2, 1799.8)],
}
D6000 = {
    'A1-A4': [(470.2, 558)], 'A5-A8': [(550, 638)], 'B1-B4': [(630, 718)],
    'A5-A8 US': [(550, 607.8)],
}


def ranges(maker, system, band):
    return bands.SYSTEMS_BY_ID['%s|%s|%s' % (maker, system, band)]['ranges']


def test_slxd_j52_has_the_600_mhz_gap():
    assert ranges('Shure', 'SLX-D', 'J52') == J52


@pytest.mark.parametrize('system, table', [('EW-D', EW_D), ('EW-DX', EW_DX),
                                           ('Digital 6000', D6000)])
def test_sennheiser_digital_bands_are_the_makers(system, table):
    listed = {s['band']: s['ranges'] for s in bands.SYSTEMS
              if s['maker'] == 'Sennheiser' and s['system'] == system}
    assert listed == {b: [(float(a), float(c)) for a, c in r] for b, r in table.items()}


@pytest.mark.parametrize('system', ['EW-D', 'EW-DX'])
def test_a_band_the_dongle_can_not_reach_says_so(system):
    assert 'can not see it' in bands.SYSTEMS_BY_ID['Sennheiser|%s|Y1-3' % system]['note']
