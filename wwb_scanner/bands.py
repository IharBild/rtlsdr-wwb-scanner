# -*- coding: utf-8 -*-
"""V18 "Bands": where wireless microphones and in-ear monitors may work.

Two tables and a few helpers, no Qt (the window, a future web page and the
tests use the same code):

* SYSTEMS   - frequency bands of Shure and Sennheiser systems (EU variants and
              the Shure variants sold in the USA).
* COUNTRIES - what the regulator of each country allows for PMSE audio
              (radio microphones, in-ear monitors) in each part of the
              spectrum the RTL-SDR can see.

Sources (checked 2026-11):
* CEPT ECO, ERC/REC 25-10 Annex 4, national implementation table (EFIS)
  https://efis.cept.org/ -> Reports -> ERC/REC 25-10 Annex 4
* Germany: Bundesnetzagentur, Vfg. 37/2026 of 15.04.2026 (general allocation for
  wireless microphones): 470-608 and 614-698 MHz until 31.12.2030, professional
  productions only; 174-230, 736-753 and 1350-1400 MHz until 31.03.2036
  (V21.1: was "until 31.12.2032")
* Romania: ANCOM RO-IR MICRO, edition 5/2025 (22.12.2025)
* Ukraine: NKEK resolution No 361 of 03.07.2024 (lists of radio equipment)
* Belarus (V22.14): State Commission on Radio Frequencies (SCRF) decision No 12K/12
  of 28.08.2012, edition of 06.09.2022, annex 10, valid until 30.09.2027; no
  frequency permit: Ministry of Communications resolution No 9 of 01.07.2013,
  item 11; no registration: resolution No 7 of 14.06.2013, item 11.
  Item 18 of resolution No 9 (66-74, 174-230, 470-790, 821-832, 863-870 MHz) was
  only for Minsk during the 2019 European Games and is NOT used here.
* USA (checked 2026-12): 47 CFR 15.236 (unlicensed) and 74.802 / 74.803 / 74.861
  (licensed, Part 74), eCFR; FCC fact sheet "Operation of wireless microphones".
* Manufacturer band charts (Shure, Sennheiser) for the systems; US variants from
  the Shure user guides, spec sheets and frequency supplements (2026-12).

The tables are a guide for planning, not a legal document: rules change
and many countries ask for a licence or registration. Always check the
national regulator before a show.
"""
from __future__ import division

import math

from wwb_scanner.limits import MIN_FREQ_MHZ, MAX_FREQ_MHZ

DATA_DATE = '2026-11'
DONGLE_MIN_MHZ = 24.0
DONGLE_MAX_MHZ = MAX_FREQ_MHZ

# status -> (short label, explanation, colour)
STATUS = {
    'free':    ('Licence-free', 'general authorisation, nothing to apply for', '#3aa169'),
    'light':   ('Registration', 'allowed after a simple registration / light licence', '#acd982'),
    'allowed': ('Allowed', 'allowed for PMSE; ask the regulator for the conditions', '#f3f65b'),
    'licence': ('Licence', 'needs a licence / frequency assignment', '#de9623'),
    'limited': ('Limited', 'only part of the band, lower power or indoor only', '#bd6600'),
    'no':      ('Not allowed', 'not for wireless mics here (mobile network, military...)', '#ab2202'),
    'unknown': ('Rule unknown', 'no reliable data: check with the regulator', '#6f7680'),
}
# for a warning the worst part counts
SEVERITY = ['free', 'light', 'allowed', 'licence', 'limited', 'unknown', 'no']


# ------------------------------------------------------------------ systems
# (maker, system, band name, [(lo, hi), ...] MHz, note)
_S = [
    ('Shure', 'PSM 300', 'H8E/H20', [(518, 542)], ''),
    ('Shure', 'PSM 300', 'K3E', [(606, 630)], ''),
    ('Shure', 'PSM 300', 'K14', [(614, 638)], ''),
    ('Shure', 'PSM 300', 'L19', [(630, 654)], ''),
    ('Shure', 'PSM 300', 'M16', [(686, 710)], ''),
    ('Shure', 'PSM 300', 'Q25', [(742, 766)], ''),
    ('Shure', 'PSM 300', 'S8', [(823, 832)], ''),    # V22.14: 863-865 is T11
    ('Shure', 'PSM 300', 'T11', [(863, 865)], ''),
    ('Shure', 'PSM 900', 'G6E', [(470, 506)], ''),
    ('Shure', 'PSM 900', 'G7E', [(506, 542)], ''),
    ('Shure', 'PSM 900', 'K1E', [(596, 632)], ''),
    ('Shure', 'PSM 900', 'L6E', [(656, 692)], ''),
    ('Shure', 'PSM 900', 'P7', [(702, 742)], ''),
    ('Shure', 'PSM 900', 'Q15', [(750, 790)], ''),
    ('Shure', 'PSM 900', 'R22', [(790, 830)], ''),
    ('Shure', 'PSM 1000', 'G10E', [(470, 542)], ''),
    ('Shure', 'PSM 1000', 'J8E', [(554, 626)], ''),
    ('Shure', 'PSM 1000', 'K10E', [(596, 668)], ''),
    ('Shure', 'PSM 1000', 'L8E', [(626, 698)], ''),
    ('Shure', 'PSM 1000', 'L9E', [(670, 742)], ''),
    ('Shure', 'PSM 1000', 'Q22E', [(750, 822)], ''),
    ('Shure', 'PSM 200', 'H2', [(518, 554)], ''),
    ('Shure', 'PSM 200', 'K9E', [(606, 638)], ''),
    ('Shure', 'PSM 200', 'Q3', [(748, 784)], ''),
    ('Shure', 'PSM 200', 'S5', [(842, 865)], ''),
    ('Shure', 'QLX-D', 'G51', [(470, 534)], ''),
    ('Shure', 'QLX-D', 'H51', [(534, 598)], ''),
    ('Shure', 'QLX-D', 'K51', [(606, 670)], ''),
    ('Shure', 'QLX-D', 'L52', [(632, 694)], ''),
    ('Shure', 'QLX-D', 'P51', [(710, 782)], ''),
    ('Shure', 'QLX-D', 'V51', [(174, 216)], ''),
    ('Shure', 'QLX-D', 'S50', [(823, 832), (863, 865)], ''),
    ('Shure', 'ULX-D', 'G51', [(470, 534)], ''),
    ('Shure', 'ULX-D', 'H51', [(534, 598)], ''),
    ('Shure', 'ULX-D', 'K51', [(606, 670)], ''),
    ('Shure', 'ULX-D', 'P51', [(710, 782)], ''),
    ('Shure', 'ULX-D', 'V51', [(174, 216)], ''),
    ('Shure', 'ULX-D', 'S50', [(823, 832), (863, 865)], ''),
    ('Shure', 'SLX-D', 'G59', [(470, 514)], ''),
    ('Shure', 'SLX-D', 'H55', [(514, 558)], ''),
    ('Shure', 'SLX-D', 'H56', [(518, 562)], ''),
    ('Shure', 'SLX-D', 'J53', [(562, 606)], ''),
    ('Shure', 'SLX-D', 'K59', [(606, 650)], ''),
    ('Shure', 'SLX-D', 'L56', [(650, 694)], ''),
    ('Shure', 'SLX-D', 'P53', [(710, 754)], ''),                # V21.1: in Shure's European list
    ('Shure', 'SLX-D', 'S50', [(823, 832), (863, 865)], ''),    # V21.1: 863-865 was missing
    ('Shure', 'Axient Digital', 'G56', [(470, 636)], ''),
    ('Shure', 'Axient Digital', 'K55', [(606, 694)], ''),
    ('Shure', 'Axient Digital', 'K56', [(606, 714)], ''),
    ('Shure', 'UHF-R', 'G1E', [(470, 530)], ''),
    ('Shure', 'UHF-R', 'H4E', [(518, 578)], ''),
    ('Shure', 'UHF-R', 'J5E', [(578, 638)], ''),
    ('Shure', 'UHF-R', 'K4E', [(606, 666)], ''),
    ('Shure', 'UHF-R', 'L3E', [(638, 698)], ''),
    ('Shure', 'UHF-R', 'P8', [(710, 790)], ''),
    ('Shure', 'UHF-R', 'Q5', [(740, 814)], ''),
    ('Shure', 'UHF-R', 'R9', [(790, 865)], ''),
    ('Shure', 'BLX', 'H8E', [(518, 542)], ''),
    ('Shure', 'BLX', 'K3E', [(606, 630)], ''),
    ('Shure', 'BLX', 'K14', [(614, 638)], ''),
    ('Shure', 'BLX', 'M17', [(662, 686)], ''),
    ('Shure', 'BLX', 'Q25', [(742, 766)], ''),
    ('Shure', 'BLX', 'S8', [(823, 832)], ''),        # V22.14: 863-865 is T11
    ('Shure', 'BLX', 'T11', [(863, 865)], ''),
    ('Shure', 'SLX', 'G4E', [(470, 494)], ''),
    ('Shure', 'SLX', 'G5E', [(494, 518)], ''),
    ('Shure', 'SLX', 'H5', [(518, 542)], ''),
    ('Shure', 'SLX', 'J3', [(572, 596)], ''),
    ('Shure', 'SLX', 'K3E', [(606, 630)], ''),
    ('Shure', 'SLX', 'L4E', [(638, 662)], ''),
    ('Shure', 'SLX', 'P4', [(702, 726)], ''),
    ('Shure', 'SLX', 'S6', [(838, 865)], ''),
    ('Shure', 'PGX', 'H6', [(524, 542)], ''),
    ('Shure', 'PGX', 'K5E', [(606, 630)], ''),
    ('Shure', 'GLX-D', '2.4 GHz', [(2400, 2483.5)], 'above 1766 MHz: the RTL-SDR can not see it'),
    ('Sennheiser', 'ew 100 G3/G4', 'A1', [(470, 516)], ''),
    ('Sennheiser', 'ew 100 G3/G4', 'A', [(516, 558)], ''),
    ('Sennheiser', 'ew 100 G3/G4', 'AS', [(520, 558)], ''),
    ('Sennheiser', 'ew 100 G3/G4', 'G', [(566, 608)], ''),
    ('Sennheiser', 'ew 100 G3/G4', 'GB', [(606, 648)], ''),
    ('Sennheiser', 'ew 100 G3/G4', 'B', [(626, 668)], ''),
    ('Sennheiser', 'ew 100 G3/G4', 'C', [(734, 776)], ''),
    ('Sennheiser', 'ew 100 G3/G4', 'D', [(780, 822)], ''),
    ('Sennheiser', 'ew 100 G3/G4', 'E', [(823, 865)], ''),
    ('Sennheiser', 'ew 100 G3/G4', '1G8', [(1785, 1800)], 'above 1766 MHz: the RTL-SDR can not see it'),
    ('Sennheiser', 'ew 300 G4', 'Aw+', [(470, 558)], ''),
    ('Sennheiser', 'ew 300 G4', 'AS', [(520, 558)], ''),
    ('Sennheiser', 'ew 300 G4', 'Gw1', [(558, 608)], ''),
    ('Sennheiser', 'ew 300 G4', 'Gw', [(558, 626)], ''),
    ('Sennheiser', 'ew 300 G4', 'GBw', [(606, 678)], ''),
    ('Sennheiser', 'ew 300 G4', 'Bw', [(626, 698)], ''),
    ('Sennheiser', 'ew 300 G4', 'Cw', [(718, 790)], ''),
    ('Sennheiser', 'ew 300 G4', 'Dw', [(790, 865)], ''),
    ('Sennheiser', 'ew 300 G4', '1G8', [(1785, 1800)], 'above 1766 MHz: the RTL-SDR can not see it'),
    # Sennheiser digital (25.12.2026): docs.cloud.sennheiser.com, EW-D "Specifications >
    # System" and the Digital 6000 instruction manual 07/2026. The Japanese and Korean
    # variants of Digital 6000 are not listed (those countries are not in COUNTRIES).
    ('Sennheiser', 'EW-D', 'Q1-6', [(470.2, 526)], ''),
    ('Sennheiser', 'EW-D', 'R1-6', [(520, 576)], ''),
    ('Sennheiser', 'EW-D', 'R4-9', [(552, 607.8)], ''),
    ('Sennheiser', 'EW-D', 'S1-7', [(606.2, 662)], ''),
    ('Sennheiser', 'EW-D', 'S4-7', [(630, 662)], ''),
    ('Sennheiser', 'EW-D', 'S7-10', [(662, 693.8)], ''),
    ('Sennheiser', 'EW-D', 'T1/7', [(694.5, 702.7), (748.3, 757.7)], ''),
    ('Sennheiser', 'EW-D', 'T12', [(806.125, 809.75)], ''),
    ('Sennheiser', 'EW-D', 'T13-14', [(819.2, 823)], ''),
    ('Sennheiser', 'EW-D', 'U1/5', [(823.2, 831.8), (863.2, 864.8)], ''),
    ('Sennheiser', 'EW-D', 'V3-4', [(925.2, 937.3)], ''),
    ('Sennheiser', 'EW-D', 'Y1-3', [(1785.2, 1799.8)], 'above 1766 MHz: the RTL-SDR can not see it'),
    ('Sennheiser', 'EW-DX', 'Q1-9', [(470.2, 550)], ''),
    ('Sennheiser', 'EW-DX', 'R1-9', [(520, 607.8)], ''),
    ('Sennheiser', 'EW-DX', 'S1-10', [(606.2, 693.8)], ''),
    ('Sennheiser', 'EW-DX', 'S2-10', [(614.2, 693.8)], ''),
    ('Sennheiser', 'EW-DX', 'S4-10', [(630, 693.8)], ''),
    ('Sennheiser', 'EW-DX', 'U1/5', [(823.2, 831.8), (863.2, 864.8)], ''),
    ('Sennheiser', 'EW-DX', 'V3-4', [(925.2, 937.3)], ''),
    ('Sennheiser', 'EW-DX', 'V5-7', [(941.7, 951.8), (953.05, 956.05), (956.65, 959.65)], ''),
    ('Sennheiser', 'EW-DX', 'W5-6', [(1240.1, 1251.875), (1253.125, 1259.9)], ''),
    ('Sennheiser', 'EW-DX', 'Y1-3', [(1785.2, 1799.8)], 'above 1766 MHz: the RTL-SDR can not see it'),
    ('Sennheiser', 'Digital 6000', 'A1-A4', [(470.2, 558)], ''),
    ('Sennheiser', 'Digital 6000', 'A5-A8', [(550, 638)], ''),
    ('Sennheiser', 'Digital 6000', 'B1-B4', [(630, 718)], ''),
    ('Sennheiser', 'Digital 6000', 'A5-A8 US', [(550, 607.8)], ''),
    # USA (checked 2026-12): FCC rules. Sennheiser sells the same range codes as
    # in Europe (A1, A, G, Gw1, Aw+); Shure uses other codes:
    ('Shure', 'PSM 300', 'G20', [(488, 512)], ''),
    ('Shure', 'PSM 300', 'H20', [(518, 542)], ''),
    ('Shure', 'PSM 300', 'J13', [(566, 590)], ''),
    ('Shure', 'PSM 900', 'G6', [(470, 506)], ''),
    ('Shure', 'PSM 900', 'G7', [(506, 542)], ''),
    ('Shure', 'PSM 900', 'K1', [(596, 632)], ''),
    ('Shure', 'PSM 900', 'L6', [(656, 692)], ''),
    ('Shure', 'PSM 1000', 'G10', [(470, 542)], ''),
    ('Shure', 'PSM 1000', 'H8Z', [(518, 582)], ''),
    ('Shure', 'PSM 1000', 'J8A', [(554, 608), (614, 616)], ''),
    ('Shure', 'PSM 1000', 'L8A', [(653, 663)], ''),
    ('Shure', 'QLX-D', 'G50', [(470, 534)], ''),
    ('Shure', 'QLX-D', 'H50', [(534, 598)], ''),
    ('Shure', 'QLX-D', 'J50A', [(572, 608), (614, 616)], ''),
    ('Shure', 'QLX-D', 'V50', [(174, 216)], ''),
    ('Shure', 'QLX-D', 'X52', [(902, 928)], ''),
    ('Shure', 'ULX-D', 'G50', [(470, 534)], ''),
    ('Shure', 'ULX-D', 'H50', [(534, 598)], ''),
    ('Shure', 'ULX-D', 'J50A', [(572, 608), (614, 616)], ''),
    ('Shure', 'ULX-D', 'V50', [(174, 216)], ''),
    ('Shure', 'ULX-D', 'X52', [(902, 928)], ''),
    ('Shure', 'SLX-D', 'G58', [(470, 514)], ''),
    ('Shure', 'SLX-D', 'J52', [(558, 602), (614, 616)], ''),   # 25.12.2026: was 558-616 (spec sheet)
    ('Shure', 'Axient Digital', 'G57', [(470, 608), (614, 616)], ''),
    ('Shure', 'Axient Digital', 'K54', [(606, 608), (614, 616), (653, 663)], ''),
    ('Shure', 'Axient Digital', 'X55', [(941, 960)], ''),
    ('Shure', 'BLX', 'H9', [(512, 542)], ''),
    ('Shure', 'BLX', 'H10', [(542, 572)], ''),
    ('Shure', 'BLX', 'H11', [(572, 596)], ''),
    ('Shure', 'BLX', 'J10', [(584, 608)], ''),
    ('Shure', 'BLX', 'J11', [(596, 616)], ''),
]


def _sys_id(maker, system, band):
    return '%s|%s|%s' % (maker, system, band)


SYSTEMS = [dict(id=_sys_id(m, s, b), maker=m, system=s, band=b,
                ranges=[(float(lo), float(hi)) for lo, hi in r], note=n)
           for m, s, b, r, n in _S]
SYSTEMS_BY_ID = dict((s['id'], s) for s in SYSTEMS)


# ------------------------------------------------------------------ countries
# CEPT ERC/REC 25-10 annex 4 bands
A2 = (174.0, 216.0)
A3 = (470.0, 694.0)
A5 = (823.0, 832.0)
A6 = (863.0, 865.0)
A7 = (1350.0, 1400.0)
A8 = (1518.0, 1525.0)
GAP700 = [(694.0, 703.0), (733.0, 758.0)]       # centre and duplex gap of the 700 MHz band

# Bands used by mobile networks in the EU/EEA, CH and UK (700 MHz band
# re-farmed). Applied first; a national PMSE rule on top wins.
_MOBILE = [
    (694, 703, 'no', '700 MHz centre gap: not open for PMSE here'),
    (733, 758, 'no', '700 MHz duplex gap: not open for PMSE here'),
    (788, 791, 'no', 'guard band of the mobile networks'),
    (821, 823, 'no', 'guard band of the mobile networks'),
    (862, 863, 'no', 'guard band of the mobile networks'),
    (703, 733, 'no', 'LTE/5G 700 MHz (mobile uplink)'),
    (758, 788, 'no', 'LTE/5G 700 MHz (mobile downlink)'),
    (791, 821, 'no', 'LTE 800 MHz (mobile downlink)'),
    (832, 862, 'no', 'LTE 800 MHz (mobile uplink)'),
    (880, 915, 'no', 'GSM/LTE 900 (mobile)'),
    (925, 960, 'no', 'GSM/LTE 900 (mobile)'),
    (1427, 1517, 'no', '1.5 GHz mobile downlink (SDL)'),
    (1710, 1766, 'no', 'LTE 1800 (mobile uplink)'),
]
_SRD = [(863, 865, 'free', 'EU short range devices: wireless audio 10 mW, no licence')]


def _r(rng, status, note=''):
    return (float(rng[0]), float(rng[1]), status, note)


def _gaps(status, note=''):
    return [_r(g, status, note) for g in GAP700]


def _country(code, name, group, rules, source='CEPT', regulator=None, url=None, note='',
             mobile=True, srd=True):
    full = []
    if mobile:
        full += [_r((a, b), s, n) for a, b, s, n in _MOBILE]
    if srd:
        full += [_r((a, b), s, n) for a, b, s, n in _SRD]
    full += list(rules)
    return dict(code=code, name=name, group=group, rules=full, source=source,
                regulator=regulator, url=url, note=note)


_CEPT = 'CEPT ERC/REC 25-10 Annex 4, national implementation (EFIS), 2026-11'
_EU, _EEA, _OTHER = 'EU', 'Schengen / EEA', 'Other'

_C = [
    # 17.12.2026 (expert review PRO-21), checked 2026-12-16: Rozporządzenie Ministra Cyfryzacji of 12.11.2026,
    # Dz.U. 2026 poz. 1500 (in force 17.11.2026; replaces Dz.U. 2022 poz. 567), annex 15: these PMSE ranges need no
    # radio licence ("bez pozwolenia radiowego"), under the conditions of ERC/REC 70-03, EN 300 422 and Decision
    # (EU) 2025/105 (it repealed 2014/641/EU on 01.07.2025). The annex gives no power figures itself; the power
    # limits written below come from the earlier table and were not re-checked against ERC/REC 70-03.
    # 1350-1400 and 1518-1525 MHz are not in annex 15: kept "not allowed" (the old note "military" was not verified).
    _country('PL', 'Poland', _EU, [
        _r((29.7, 47.0), 'free', 'annex 15 of Dz.U. 2026 poz. 1500, range a1 (EN 300 422), no radio licence'),
        _r((40.66, 40.70), 'free', 'shared with ISM equipment: must accept interference from ISM'),
        _r(A2, 'free', 'annex 15, no radio licence (ERC/REC 70-03 range e)'),
        _r(A3, 'free', 'annex 15, no radio licence (range f1); up to 50 mW (EN 300 422; not re-checked)'),
        _r((694, 698), 'limited', '700 MHz centre gap, only 694-698 (annex 15, range f5)'),
        _r((736, 738), 'limited', '700 MHz duplex gap, only 736-738 (annex 15, range f6)'),
        _r((821.5, 826), 'free', 'annex 15, Decision (EU) 2025/105 no. 94: 100 mW body-worn / 20 mW other '
                                 '(power: EU decision, not re-checked)'),
        _r((826, 832), 'free', 'annex 15, Decision (EU) 2025/105 no. 95: 100 mW (power: EU decision, not re-checked)'),
        _r(A7, 'no', 'not in annex 15 of Dz.U. 2026 poz. 1500'),
        _r(A8, 'no', 'not in annex 15 of Dz.U. 2026 poz. 1500'),
    ], source='UKE; Rozporzadzenie Ministra Cyfryzacji of 12.11.2026, Dz.U. 2026 poz. 1500 (annex 15); '
              'Decision (EU) 2025/105; ' + _CEPT,
        regulator='UKE', url='https://eli.gov.pl/api/acts/DU/2026/1500/text/I/D20261500.pdf',
        note='Checked 2026-12-16 against the text of Dz.U. 2026 poz. 1500 (in force 17.11.2026). '
             'Power limits are not in the act: see ERC/REC 70-03 and EN 300 422.'),
    _country('DE', 'Germany', _EU, [
        _r((174, 230), 'free', 'general allocation, up to 50 mW'),
        _r((470, 608), 'free', 'general allocation (BNetzA Vfg. 37/2026) until 31.12.2030, '
                               'professional productions only, up to 50 mW'),
        _r((608, 614), 'no', 'radio astronomy (TV channel 38)'),
        _r((614, 698), 'free', 'general allocation until 31.12.2030, professional productions only; '
                               '5G Broadcast tests: 614-622 Berlin, '
                               '622-630 Hamburg/Halle/Stuttgart, 646-654 Munich'),
        _r((736, 753), 'free', '700 MHz duplex gap, general allocation'),
        _r(A5, 'limited', 'up to 100 mW (823-826 MHz: 82 mW handheld)'),
        _r(A7, 'limited', 'indoor only'),
        _r((1492, 1518), 'limited', 'indoor only, with an assignment'),
        _r(A8, 'limited', 'indoor only'),
    ], source='Bundesnetzagentur general allocation; ' + _CEPT, regulator='BNetzA',
        url='https://www.bundesnetzagentur.de'),
    # V22.14: ERC/REC 25-10 Annex 4 (edition of 12.10.2023), checked 27.11.2026:
    # tuning range A4 is 733-757.5 MHz (757.5-758 was shown as open). 694-703 MHz
    # is not part of that table and was not checked again.
    _country('LT', 'Lithuania', _EU, [
        _r(A2, 'light', 'light licensing (registration)'),
        _r(A3, 'light', 'light licensing (registration)'),
        _r((694.0, 703.0), 'limited', 'being re-farmed for mobile (IMT 700)'),
        _r((733.0, 757.5), 'limited', 'being re-farmed for mobile (IMT 700)'),
        _r(A5, 'light', 'light licensing (registration)'),
        _r(A7, 'light', 'light licensing (registration)'),
        _r(A8, 'light', 'light licensing (registration)'),
    ], regulator='RRT', url='https://www.rrt.lt'),
    _country('AT', 'Austria', _EU, [
        _r(A2, 'light', 'light licensing, up to 50 mW'),
        _r(A3, 'light', 'TV white spaces, light licensing'),
    ] + _gaps('limited', 'only the part not used by mobile') + [
        _r(A5, 'allowed', '823-826: 100 mW body-worn / 20 mW; 826-832: 100 mW'),
        _r(A7, 'light', 'light licensing'), _r(A8, 'light', 'light licensing'),
    ]),
    _country('BE', 'Belgium', _EU, [
        _r(A2, 'limited', 'conditions apply'),
        _r(A3, 'allowed', 'conditions apply (not detailed in the CEPT table)'),
    ] + _gaps('limited', 'conditions apply') + [
        _r(A5, 'unknown', 'no entry in the CEPT table'),
        _r(A7, 'no', ''), _r(A8, 'no', ''),
    ]),
    _country('BG', 'Bulgaria', _EU, [
        _r(A2, 'allowed'), _r(A3, 'allowed'),
        _r((723, 733), 'limited', 'listed in the CEPT table: 723-753 and 778-789'),
        _r((733, 753), 'limited', 'listed in the CEPT table: 723-753 and 778-789'),
        _r((778, 789), 'limited', 'listed in the CEPT table: 723-753 and 778-789'),
        _r(A5, 'allowed'), _r(A7, 'allowed'), _r(A8, 'allowed'),
    ]),
    _country('HR', 'Croatia', _EU, [
        _r(A2, 'no'), _r(A3, 'allowed'),
    ] + _gaps('no') + [
        _r(A5, 'limited', 'only 823-832'),
        _r(A7, 'no'), _r(A8, 'no'),
    ]),
    _country('CY', 'Cyprus', _EU, [
        _r(A3, 'allowed'),
    ] + _gaps('limited')),
    _country('CZ', 'Czechia', _EU, [
        _r((174, 230), 'free', 'general authorisation 50 mW (100 mW with an individual licence)'),
        _r(A3, 'free', 'general authorisation'),
    ] + _gaps('limited', 'up to 50 mW') + [
        _r(A5, 'allowed'), _r(A7, 'no'), _r(A8, 'no'),
    ]),
    _country('DK', 'Denmark', _EU, [
        _r(A2, 'no'),
        _r(A3, 'limited', 'only TV white spaces (TV channels not used locally)'),
        _r((695, 703), 'limited', 'only 695-703'),
        _r(A5, 'allowed'),
    ]),
    _country('EE', 'Estonia', _EU, [
        _r(A2, 'allowed', 'up to 50 mW'), _r(A3, 'allowed', 'up to 50 mW'),
    ] + _gaps('no') + [
        _r(A5, 'allowed'), _r(A7, 'no'), _r(A8, 'no'),
    ]),
    _country('FI', 'Finland', _EU, [
        _r((174, 195), 'free', 'licence-exempt'), _r((216, 225), 'free', 'licence-exempt'),
        _r(A3, 'free', 'licence-exempt, up to 50 mW'),
    ] + _gaps('no') + [
        _r(A5, 'limited', 'only 823-832'),
        _r(A7, 'no'), _r((1519.2, 1524.8), 'limited', 'only 1519.2-1524.8'),
    ]),
    _country('FR', 'France', _EU, [
        _r(A2, 'allowed', 'up to 50 mW'), _r(A3, 'allowed', 'up to 50 mW'),
    ] + _gaps('no', 'closed for PMSE since 2019') + [
        _r(A5, 'limited', 'only 823-832'),
        _r(A7, 'limited', 'temporary licences'), _r(A8, 'no'),
    ]),
    _country('GR', 'Greece', _EU, [
        _r(A2, 'allowed', 'licence above 50 mW'),
        _r(A3, 'limited', 'licence above 50 mW, geographic limits'),
    ] + _gaps('limited', 'licence above 50 mW') + [
        _r((788, 790), 'limited', 'up to 12 mW'),
        _r(A5, 'allowed'), _r(A7, 'no'), _r(A8, 'no'),
    ]),
    _country('HU', 'Hungary', _EU, [
        _r(A2, 'free', 'licence-exempt'), _r(A3, 'free', 'licence-exempt'),
    ] + _gaps('limited', 'licence-exempt') + [
        _r(A5, 'allowed'), _r(A7, 'no'), _r(A8, 'no'),
    ]),
    _country('IE', 'Ireland', _EU, [
        _r(A2, 'licence', 'temporary licence (ComReg)'),
        _r(A3, 'licence', 'temporary licence, up to 50 mW'),
        _r((733, 753), 'licence', 'licence'),
        _r(A5, 'licence', 'licence, 823-832'),
        _r((1370, 1385), 'licence', 'only 1370-1385'), _r(A8, 'no'),
    ]),
    _country('IT', 'Italy', _EU, [
        _r((174, 223), 'allowed'), _r(A3, 'allowed'),
        _r((694, 698), 'limited', 'only 694-698'), _r((736, 738), 'limited', 'only 736-738'),
        _r(A5, 'limited', 'only 823-832'),
        _r(A7, 'no'), _r(A8, 'allowed'),
    ]),
    _country('LV', 'Latvia', _EU, [
        _r(A2, 'allowed'), _r(A3, 'allowed'),
    ] + _gaps('no') + [
        _r(A5, 'allowed'), _r(A7, 'allowed'), _r(A8, 'no'),
    ]),
    _country('LU', 'Luxembourg', _EU, [
        _r(A3, 'allowed'),
    ] + _gaps('no') + [
        _r(A5, 'allowed'), _r(A7, 'no'), _r(A8, 'no'),
    ]),
    _country('MT', 'Malta', _EU, [
        _r(A2, 'limited', 'temporary licences'), _r(A3, 'limited'),
    ] + _gaps('no') + [
        _r(A5, 'limited'), _r(A7, 'no'), _r(A8, 'no'),
    ]),
    _country('NL', 'Netherlands', _EU, [
        _r((195, 202), 'free', 'licence-exempt, up to 100 mW'),
        _r((470, 556), 'free', 'licence-exempt, up to 100 mW'),
        _r((556, 558), 'no', 'not in the exemption'),
        _r((558, 564), 'free', 'licence-exempt, up to 100 mW'),
        _r((564, 566), 'no', 'not in the exemption'),
        _r((566, 572), 'free', 'licence-exempt, up to 100 mW'),
        _r((572, 574), 'no', 'not in the exemption'),
        _r((574, 580), 'free', 'licence-exempt, up to 100 mW'),
        _r((580, 582), 'no', 'not in the exemption'),
        _r((582, 588), 'free', 'licence-exempt, up to 100 mW'),
        _r((588, 590), 'no', 'not in the exemption'),
        _r((590, 604), 'free', 'licence-exempt, up to 100 mW'),
        _r((604, 608), 'no', 'not in the exemption'),
        _r((608, 614), 'licence', 'individual licence'),
        _r((614, 694), 'free', 'licence-exempt, up to 100 mW'),
        _r((736, 753), 'free', 'licence-exempt, up to 50 mW'),
        _r((821.5, 832), 'allowed'),
        _r(A7, 'licence'), _r(A8, 'licence'),
    ]),
    _country('PT', 'Portugal', _EU, [
        _r((174, 223), 'allowed', 'licence above 50 mW'),
        _r(A3, 'allowed'),
        _r((694, 703), 'limited'), _r((733, 750), 'limited'),
        _r((750, 758), 'no', '750-758 not allowed'),
        _r(A5, 'allowed'), _r(A7, 'no'), _r(A8, 'no'),
    ]),
    _country('RO', 'Romania', _EU, [
        _r((29.7, 30.3), 'free', '10 mW'), _r((30.5, 32.15), 'free', '10 mW'),
        _r((32.45, 33.1), 'free', '10 mW'), _r((33.6, 34.975), 'free', '10 mW'),
        _r((37.5, 40.02), 'free', '10 mW'), _r((40.66, 41.015), 'free', '10 mW'),
        _r((44.5, 45.2), 'free', '10 mW'),
        _r(A2, 'free', '50 mW; near TV transmitters agree with ANCOM'),
        _r((470, 574), 'free', '50 mW; near TV transmitters agree with ANCOM'),
        _r((574, 582), 'licence', 'licensed sub-band'),
        _r((582, 694), 'free', '50 mW; near TV transmitters agree with ANCOM'),
        _r((821.5, 826), 'free', '100 mW body-worn / 20 mW other'),
        _r((826, 832), 'free', '100 mW'),
    ], source='ANCOM RO-IR MICRO edition 5/2025 (22.12.2025)', regulator='ANCOM',
        url='https://www.ancom.ro'),
    _country('SK', 'Slovakia', _EU, [
        _r(A2, 'licence', 'individual licence'), _r(A3, 'licence', 'individual licence'),
    ] + _gaps('licence', 'individual licence') + [
        _r(A5, 'free', 'general authorisation'), _r(A7, 'no'), _r(A8, 'no'),
    ]),
    _country('SI', 'Slovenia', _EU, [
        _r(A2, 'allowed'), _r(A3, 'allowed'),
        _r((694, 698), 'limited', 'only 694-698'), _r((736, 738), 'limited', 'only 736-738'),
        _r(A5, 'allowed'), _r(A7, 'allowed'), _r(A8, 'limited', 'conditions not defined yet'),
    ]),
    _country('ES', 'Spain', _EU, [
        _r(A2, 'no', 'only 5 single channels'),
        _r((174.0, 174.2), 'limited', 'channel 174.1 MHz'), _r((174.2, 174.4), 'limited', 'channel 174.3 MHz'),
        _r((175.4, 175.6), 'limited', 'channel 175.5 MHz'), _r((176.2, 176.4), 'limited', 'channel 176.3 MHz'),
        _r((179.2, 179.4), 'limited', 'channel 179.3 MHz'),
        _r(A3, 'allowed', 'TV white spaces, up to 50 mW'),
    ] + _gaps('no') + [
        _r(A5, 'allowed'), _r(A7, 'no'), _r(A8, 'no'),
    ]),
    _country('SE', 'Sweden', _EU, [
        _r(A2, 'allowed'), _r(A3, 'licence', 'licensed TV white spaces (PTS)'),
    ] + _gaps('no') + [
        _r(A5, 'free', 'licence-exempt'), _r(A7, 'no'), _r(A8, 'no'),
    ]),
    _country('NO', 'Norway', _EEA, [
        _r(A2, 'no'),
        _r((470, 494), 'unknown', 'only 494-694 is licence-free'),
        _r((494, 694), 'free', 'licence-free, up to 50 mW'),
        _r((733, 758), 'limited', 'up to 50 mW'),
        _r(A5, 'limited', 'only 823-832'), _r(A7, 'no'), _r(A8, 'no'),
    ]),
    _country('IS', 'Iceland', _EEA, [
        _r(A2, 'allowed', 'secondary basis'), _r(A3, 'allowed', 'TV channels not in use'),
    ] + _gaps('no') + [
        _r(A5, 'allowed'), _r(A7, 'no'), _r(A8, 'no'),
    ]),
    _country('CH', 'Switzerland', _EEA, [
        _r((174, 223), 'allowed', 'up to 50 mW'),
        _r(A3, 'allowed', 'up to 50 mW; 608-614 not near Bleien (radio astronomy)'),
    ] + _gaps('no') + [
        _r((821.5, 832), 'allowed'), _r(A7, 'limited', 'indoor only'), _r(A8, 'no'),
    ]),
    _country('LI', 'Liechtenstein', _EEA, [
        _r((174, 223), 'allowed', 'up to 50 mW'), _r(A3, 'allowed', 'up to 50 mW'),
    ] + _gaps('no') + [
        _r((821.5, 832), 'allowed'), _r(A7, 'limited', 'indoor only'), _r(A8, 'no'),
    ]),
    _country('GB', 'United Kingdom', _OTHER, [
        _r(A2, 'no', 'only designated channels'),
        _r((175.15, 175.35), 'licence', 'designated channel'),
        _r((191.6, 193.1), 'licence', 'audio links'),
        _r((207.6, 210.1), 'licence', 'designated channels'),
        _r(A3, 'licence', 'Ofcom PMSE licence (shared)'),
        _r((606, 614), 'licence', 'channel 38: UK-wide Ofcom licence'),
        _r(A5, 'limited', 'general licence, 823-832'),
        _r(A7, 'no'), _r(A8, 'licence'),
    ] + _gaps('no'), regulator='Ofcom', url='https://www.ofcom.org.uk'),
    _country('UA', 'Ukraine', _OTHER, [
        _r(A2, 'licence', 'frequency assignment (NKEK, DB-5), no interference to others'),
        _r((470, 789), 'licence', 'frequency assignment (NKEK, DB-5), no interference to others'),
        _r(A5, 'licence', 'frequency assignment (NKEK, DB-5)'),
        _r(A6, 'free', 'general authorisation (ZD-7); not within 3 km of airports'),
    ], source='NKEK resolution No 361 of 03.07.2024', regulator='NKEK',
        url='https://nkek.gov.ua', mobile=False, srd=False,
        note='700 MHz band still used for TV; mobile bands not marked'),
    _country('RS', 'Serbia', _OTHER, [
        _r(A3, 'allowed', 'CEPT table: 470-786 possible'),
        # V22.14: ERC/REC 25-10 Annex 4 (edition of 12.10.2023), checked
        # 27.11.2026: the CEPT table ends at 786 MHz
        _r((694, 786), 'unknown', 'CEPT table: possible up to 786; the 700 MHz band may be '
                                  'given to mobile networks - check with RATEL'),
    ], regulator='RATEL', url='https://www.ratel.rs', mobile=False, srd=False,
        note='only partial data in the CEPT table'),
    # V22.14: SCRF decision 12K/12, annex 10 (short range audio devices), checked 27.11.2026.
    # Only the bands listed there; everything else stays 'unknown' or is a known mobile band.
    _country('BY', 'Belarus', _OTHER, [
        _r((29.7, 47.0), 'free', 'up to 10 mW ERP, channel up to 50 kHz'),
        _r((66.0, 74.0), 'free', 'up to 20 mW ERP (transmitter 10 mW, antenna 3 dB)'),
        _r((87.5, 92.0), 'free', 'up to 20 mW ERP (transmitter 10 mW, antenna 3 dB)'),
        _r((92.0, 100.0), 'no', 'only 50 nW FM transmitters, no radio microphones'),
        _r((100.0, 108.0), 'free', 'up to 20 mW ERP (transmitter 10 mW, antenna 3 dB)'),
        _r((144.0, 174.0), 'free', 'up to 20 mW ERP'),
        _r((147.0, 151.0), 'no', 'excluded from the 144-230 MHz allocation'),
        _r((162.7, 163.0), 'no', 'excluded from the 144-230 MHz allocation'),
        _r((168.5, 174.0), 'no', 'excluded from the 144-230 MHz allocation'),
        _r(A2, 'free', 'up to 50 mW ERP'),
        _r((216.0, 230.0), 'free', 'up to 20 mW ERP'),
        _r((470.0, 694.0), 'free', 'up to 50 mW ERP'),
        # still in annex 10, but TV is being cleared from 694-790 for mobile: not plain 'free'
        _r((694.0, 786.0), 'allowed', 'up to 50 mW ERP; planned for mobile networks: check that '
                                      'the frequency is empty'),
        _r((786.0, 789.0), 'allowed', 'up to 12 mW ERP; planned for mobile networks: check that '
                                      'the frequency is empty'),
        _r((790.0, 823.0), 'no', 'LTE 800 (mobile)'),
        _r((823.0, 826.0), 'free', 'up to 20 mW EIRP, body-worn up to 100 mW'),
        _r((826.0, 832.0), 'free', 'up to 100 mW EIRP'),
        _r((832.0, 862.0), 'no', 'LTE 800 (mobile)'),
        _r(A6, 'free', 'up to 10 mW ERP'),
        _r((880.0, 915.0), 'no', 'GSM/UMTS 900 (mobile)'),
        _r((925.0, 960.0), 'no', 'GSM/UMTS 900 (mobile)'),
        _r(A7, 'free', '20/500 mW EIRP as listed; body-worn or scanning (SSP) devices up to 50 mW'),
        _r((1492.0, 1518.0), 'limited', 'indoor only, up to 50 mW EIRP'),
        _r(A8, 'limited', 'indoor only, up to 50 mW EIRP'),
        _r((1656.5, 1660.5), 'no', 'hearing assistance only (2 mW), not for radio microphones'),
        _r((1710.0, 1766.0), 'no', 'LTE/GSM 1800 (mobile)'),
        _r((1785.0, 1804.8), 'free', '20/50 mW EIRP; body-worn or scanning (SSP) devices up to 50 mW'),
    ], source='SCRF decision 12K/12 (ed. 06.09.2022) annex 10, valid until 30.09.2027; '
              'MinSvyazi resolutions 7 and 9 of 2013; checked 2026-11',
        regulator='SCRF / BelGIE', url='https://www.belgie.by/upload/files/pdf/reshenie_12k_12.pdf',
        mobile=False, srd=False,
        note='equipment must match these terms and the technical regulations; no interference, '
             'no protection. Resolution 7 was amended on 11.02.2025: that text is not checked'),
    # USA: not CEPT, so none of the European mobile / SRD rows. TV channels are
    # open only where no TV station uses them, hence 'allowed' with the condition.
    _country('US', 'United States', _OTHER, [
        _r((54, 72), 'allowed', 'on a locally unused TV channel, up to 50 mW EIRP (Part 15)'),
        _r((76, 88), 'allowed', 'on a locally unused TV channel, up to 50 mW EIRP (Part 15)'),
        _r((174, 216), 'allowed', 'on a locally unused TV channel, up to 50 mW EIRP (Part 15)'),
        _r((470, 608), 'allowed', 'on a locally unused TV channel, 4 km outside its protected '
                                  'contour; up to 50 mW EIRP unlicensed (Part 15)'),
        _r((608, 614), 'no', 'TV channel 37 (radio astronomy, medical telemetry)'),
        _r((614, 616), 'allowed', '600 MHz guard band, up to 20 mW EIRP'),
        _r((616, 653), 'no', '600 MHz mobile service band'),
        _r((653, 657), 'licence', '600 MHz duplex gap, Part 74 licence only, up to 20 mW EIRP'),
        _r((657, 663), 'allowed', '600 MHz duplex gap, up to 20 mW EIRP'),
        _r((663, 698), 'no', '600 MHz mobile service band'),
        _r((698, 806), 'no', '700 MHz band: prohibited for wireless microphones'),
        _r((902, 928), 'allowed', 'unlicensed ISM band (Part 15), shared with many other devices'),
        _r((941.5, 944), 'licence', 'Part 74 licence only, secondary (also to Federal users)'),
        _r((944, 952), 'licence', 'Part 74 licence only, secondary'),
        _r((952.85, 956.25), 'licence', 'Part 74 licence only, secondary'),
        _r((956.45, 959.85), 'licence', 'Part 74 licence only, secondary'),
        _r((1435, 1525), 'licence', 'Part 74, only for specific large events, coordinated with '
                                    'AFTRCC beforehand'),
    ], source='47 CFR 15.236 and 74.802 (eCFR); FCC fact sheet; checked 2026-12',
        regulator='FCC', url='https://www.ecfr.gov/current/title-47/chapter-I/subchapter-A/part-15',
        mobile=False, srd=False,
        note='licensed (Part 74) users have higher power limits and other conditions'),
]

COUNTRIES = dict((c['code'], c) for c in _C)
COUNTRY_ORDER = [c['code'] for c in sorted(_C, key=lambda c: ({_EU: 0, _EEA: 1}.get(c['group'], 2), c['name']))]


# ------------------------------------------------------------------ helpers

def merge_ranges(ranges, join_gap=0.0):
    """Sorted, merged [(lo, hi)]; ranges closer than ``join_gap`` MHz become one."""
    rs = sorted((float(min(a, b)), float(max(a, b))) for a, b in ranges if a is not None and b is not None)
    out = []
    for lo, hi in rs:
        if hi <= lo:
            continue
        if out and lo <= out[-1][1] + join_gap:
            out[-1] = (out[-1][0], max(out[-1][1], hi))
        else:
            out.append((lo, hi))
    return out


def scan_segments(ranges, join_gap=2.0, lo_limit=MIN_FREQ_MHZ, hi_limit=DONGLE_MAX_MHZ):
    """Ranges to scan: merged, clipped to what the dongle reaches.
    Returns (segments, outside) - outside: parts the dongle can not see."""
    segs, outside = [], []
    for lo, hi in merge_ranges(ranges, join_gap):
        if hi <= lo_limit or lo >= hi_limit:
            outside.append((lo, hi))
            continue
        if lo < lo_limit:
            outside.append((lo, lo_limit))
        if hi > hi_limit:
            outside.append((hi_limit, hi))
        segs.append((max(lo, lo_limit), min(hi, hi_limit)))
    return segs, outside


def estimate_seconds(segments, step_mhz=0.775, tile_s=0.078):
    """Rough scan time: tiles x time per tile (V16 timing, 2.4 MS/s)."""
    n = 0
    for lo, hi in segments:
        n += int(math.floor((hi - lo) / step_mhz)) + 1
    return n * tile_s


def regions(code, lo=DONGLE_MIN_MHZ, hi=DONGLE_MAX_MHZ):
    """What the country allows from ``lo`` to ``hi``: a list of
    dict(lo, hi, status, note), one after another without holes (places
    without a rule are 'unknown'). A later rule in the table wins."""
    c = COUNTRIES.get(code)
    rules = c['rules'] if c else []
    pts = set([float(lo), float(hi)])
    for a, b, s, n in rules:
        if b > lo and a < hi:
            pts.add(max(a, lo))
            pts.add(min(b, hi))
    pts = sorted(pts)
    out = []
    for a, b in zip(pts[:-1], pts[1:]):
        if b - a < 1e-9:
            continue
        mid = (a + b) / 2.0
        st, note = 'unknown', ''
        for ra, rb, s, n in rules:
            if ra <= mid < rb:
                st, note = s, n
        if out and out[-1]['status'] == st and out[-1]['note'] == note and abs(out[-1]['hi'] - a) < 1e-9:
            out[-1]['hi'] = b
        else:
            out.append(dict(lo=a, hi=b, status=st, note=note))
    return out


def worst(statuses):
    st = [s for s in statuses if s in SEVERITY]
    return max(st, key=SEVERITY.index) if st else 'unknown'


def check(code, ranges):
    """For each range: (lo, hi, [regions inside], worst status)."""
    out = []
    for lo, hi in ranges:
        if lo >= DONGLE_MAX_MHZ:
            out.append((lo, hi, [], 'unknown'))
            continue
        parts = regions(code, lo, hi)
        out.append((lo, hi, parts, worst(p['status'] for p in parts)))
    return out


def fmt_mhz(x):
    return ('%.3f' % x).rstrip('0').rstrip('.')


def describe(code, ranges):
    """Short lines of text for the window: per range, the parts and the rule."""
    lines = []
    for lo, hi, parts, w in check(code, ranges):
        if not parts:
            lines.append('%s-%s MHz: above %d MHz, the RTL-SDR can not scan it'
                         % (fmt_mhz(lo), fmt_mhz(hi), DONGLE_MAX_MHZ))
            continue
        for p in parts:
            lab = STATUS[p['status']][0]
            lines.append('%s-%s MHz: %s%s' % (fmt_mhz(p['lo']), fmt_mhz(p['hi']), lab,
                                              (' - ' + p['note']) if p['note'] else ''))
    return lines


def system_summary(code, sys_id):
    """dict(status, lines) for one system band in one country."""
    s = SYSTEMS_BY_ID[sys_id]
    res = check(code, s['ranges'])
    st = worst(r[3] for r in res)
    return dict(status=st, lines=describe(code, s['ranges']), note=s['note'])


def selection(sys_ids, extra_ranges=()):
    """All ranges of the chosen system bands (+ own ranges), merged."""
    rs = []
    for i in sys_ids:
        s = SYSTEMS_BY_ID.get(i)
        if s:
            rs += s['ranges']
    rs += [tuple(r) for r in extra_ranges]
    return merge_ranges(rs)


def parse_ranges(value):
    """[(lo, hi)] from a list or a JSON text such as '[[470, 534], [823, 832]]'.
    Anything wrong gives []: the scan then uses its single range."""
    import json
    if value is None or value == '':
        return []
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return []
    out = []
    try:
        for r in value:
            lo, hi = float(r[0]), float(r[1])
            if math.isfinite(lo) and math.isfinite(hi) and hi > lo:
                out.append((lo, hi))
    except (TypeError, ValueError, IndexError):
        return []
    return out


def countries_list():
    return [dict(code=k, name=COUNTRIES[k]['name'], group=COUNTRIES[k]['group'],
                 source=COUNTRIES[k]['source'], regulator=COUNTRIES[k]['regulator'] or '',
                 url=COUNTRIES[k]['url'] or '', note=COUNTRIES[k]['note'])
            for k in COUNTRY_ORDER]
