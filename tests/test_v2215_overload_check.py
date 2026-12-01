"""V22.15: second-gain check of peaks next to carriers that clip the ADC
(user's PC 01.12.2026: four PSM900 and a PSM300 at 5-7 m, gain 36.4 dB,
"Overload: re-measure with less gain" off). Products of the clipping at
504.700 and 597.675 MHz stayed in the scan unmarked: the second normal
reading clipped again, so every such peak was "unclear" and nothing was
said. Also the overload line said "-0.4-1.4" for a scan from 0.5 MHz and
"... and 3 more MHz"."""
import logging

import pytest

import sim
from wwb_scanner.scanner import sample_processing as sp

F1, F2 = 600.0, 600.4
REAL = 601.95                     # a real weak carrier inside a clipped tile


def _scan(monkeypatch, tmpdir, amp, real=True):
    a = sim.Air(noise=0.01)
    a.tone(F1 * 1e6, amp)
    a.tone(F2 * 1e6, amp)
    if real:
        a.tone(REAL * 1e6, amp * 10 ** (-25 / 20.))
    return sim.run_scan(monkeypatch, tmpdir, 597., 604., gain=33.8, auto_gain=False,
                        verify_peaks=True, sdr_kwargs={'air': a, 'gain_affects': True})


def _by_f(checks, mhz):
    hit = [c for c in checks if abs(c['f'] - mhz) < 0.02]
    return hit[0] if hit else None


def test_products_of_a_clipped_tile_are_found(monkeypatch, tmpdir):
    sc, sdr, _ = _scan(monkeypatch, tmpdir, 0.7)
    coll = sc.sample_collection
    assert coll.overload                                 # clipped at the scan gain
    checks = coll.peak_checks
    for m in (2 * F1 - F2, 2 * F2 - F1):                 # 599.6, 600.8
        c = _by_f(checks, m)
        assert c is not None and c['kind'] == 'product', (m, checks)
    assert 'products of the dongle (not in the air) at' in coll.overload_note
    assert sc.spectrum.product_marks
    assert sdr.gain == pytest.approx(33.8)               # gain set back


def test_real_signal_in_a_clipped_tile_is_not_a_product(monkeypatch, tmpdir):
    sc, sdr, _ = _scan(monkeypatch, tmpdir, 0.7)
    c = _by_f(sc.sample_collection.peak_checks, REAL)
    assert c is not None and c['kind'] != 'product', sc.sample_collection.peak_checks
    assert all(abs(m['f'] - REAL) > 0.02 for m in sc.spectrum.product_marks)


def test_still_clipped_with_11_db_less_goes_deeper(monkeypatch, tmpdir, capsys):
    """-11 dB still clips: the tile is read with 20 / 30 dB less gain."""
    sc, sdr, _ = _scan(monkeypatch, tmpdir, 4.0)
    coll = sc.sample_collection
    checks = coll.peak_checks
    for m in (2 * F1 - F2, 2 * F2 - F1):
        c = _by_f(checks, m)
        assert c is not None and c['kind'] == 'product' and c['drop'] > 15., (m, checks)
    r = _by_f(checks, REAL)
    assert r is None or r['kind'] != 'product', checks
    assert 'clipped' not in [c['kind'] for c in checks]
    assert 'clipped with less gain, read with' in capsys.readouterr().out
    assert sdr.gain == pytest.approx(33.8)               # gain set back


def test_clipped_even_with_30_db_less_gain_is_said(monkeypatch, tmpdir):
    sc, sdr, _ = _scan(monkeypatch, tmpdir, 60.0, real=False)
    coll = sc.sample_collection
    kinds = [c['kind'] for c in coll.peak_checks]
    assert 'clipped' in kinds and 'product' not in kinds, coll.peak_checks
    assert coll.peak_check_clipped == kinds.count('clipped')
    assert 'not checked: the dongle clipped there even with 3' in coll.overload_note, coll.overload_note
    assert 'Overload: re-measure with less gain' in coll.overload_note
    assert sdr.gain == pytest.approx(33.8)


def test_overload_zone_is_cut_to_the_scan_range(monkeypatch, tmpdir, caplog):
    air = sim.Air(noise=0.01).tone(0.9e6, 1.5)
    caplog.set_level(logging.INFO)
    sc, sdr, dt = sim.run_scan(monkeypatch, tmpdir, 0.5, 2.0, sdr_kwargs={'air': air},
                               auto_gain=False)
    ov = sc.sample_collection.overload
    assert ov and all(0.5 <= lo < hi <= 2.0 for lo, hi, r in ov), ov
    assert any(lo < 0.9 < hi for lo, hi, r in ov)
    text = [r.getMessage() for r in caplog.records if 'Overload' in r.getMessage()]
    assert text and '-0.' not in text[0] and ' MHz, up to ' in text[0], text


def test_overload_line_names_zones_not_megahertz():
    spans = [(100. + i, 100.5 + i, 0.1) for i in range(9)]
    text = sp.SampleCollection._mhz_at(spans)
    assert text.endswith('105.0-105.5 MHz and 3 more zone(s)'), text
    assert sp.SampleCollection._mhz_at(spans[:2]) == '100.0-100.5, 101.0-101.5 MHz'


def test_deep_check_needs_12_db_not_0_7_of_the_drop():
    # 30 dB less gain: fell 19 dB more than the gain - a product (was "unclear")
    assert sp.classify_peak(-70., -70., [-89., -89.], -110., 30.1)[0] == 'product'
    # a real signal stays, whatever the drop
    assert sp.classify_peak(-70., -70., [-71., -70.5], -110., 30.1)[0] == 'real'
    # the usual 11 dB check is unchanged: 7 dB < 0.7 x 10.9
    assert sp.classify_peak(-80., -80., [-87., -87.], -110., 10.9)[0] == 'unclear'
