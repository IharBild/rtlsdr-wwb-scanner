"""Frequency offset from LTE and NR cells (wwb_scanner/scanner/cell_dsp.py) on synthetic signals.

The signals are built here from the same sequences, so these tests show the search, not that the
sequences are the ones of 3GPP: the NR ones are pinned to values compared with py3gpp 24.12.2026
(all of nrPSS, 18 nrSSS), the LTE ones were checked only on public RTL-SDR recordings (not in the
repository)."""
import numpy as np
import pytest

from wwb_scanner.scanner import cell_dsp as c


def symbol(values, bins, cp):
    grid = np.zeros(c.NFFT, dtype=complex)
    grid[np.asarray(bins) % c.NFFT] = values
    s = np.fft.ifft(grid) * c.NFFT
    return np.concatenate((s[-cp:], s))


def qpsk(rng, n):
    return (rng.choice([-1., 1.], n) + 1j * rng.choice([-1., 1.], n)) / np.sqrt(2)


DATA_BINS = np.r_[np.arange(-36, 0), np.arange(1, 37)]


def cell_signal(rat, seconds, nid1=50, nid2=1, seed=1, sync=True):
    """Downlink at 1.92 MS/s, carrier centre at 0 Hz: LTE FDD (PSS symbol 6, SSS symbol 5 of
    slots 0 and 10) or NR (SS block from symbol 2 of every 20th subframe, sparse traffic)."""
    rng = np.random.RandomState(seed)
    out = []
    for slot in range(int(round(seconds / 0.0005))):
        for i in range(7):
            cp = 10 if i == 0 else 9
            values, bins = qpsk(rng, DATA_BINS.size), DATA_BINS
            if rat == 'nr' and rng.rand() > 0.3:
                values = values * 0
            if sync and rat == 'lte' and slot % 10 == 0 and i in (5, 6):
                bins = c.BINS['lte']
                values = (c.lte_pss(nid2) if i == 6
                          else c.lte_sss(nid1, nid2, 0 if slot % 20 == 0 else 5))
            if sync and rat == 'nr' and slot % 40 == 0 and i in (2, 4):
                bins = c.BINS['nr']
                values = c.nr_pss(nid2) if i == 2 else c.nr_sss(nid1, nid2)
            out.append(symbol(values, bins, cp))
    return np.concatenate(out)


def received(x, offset_hz, clock_ppm=0., snr_db=10., seed=2, start=1234):
    """As a dongle whose crystal is ``clock_ppm`` fast records it, ``offset_hz`` off."""
    x = x[start:]
    if clock_ppm:
        n = x.size
        up = np.fft.fft(x)
        wide = np.zeros(n * 4, dtype=complex)
        wide[:n // 2] = up[:n // 2]
        wide[-(n - n // 2):] = up[n // 2:]
        wide = np.fft.ifft(wide) * 4
        at = np.arange(int(n * (1 + clock_ppm * 1e-6)) - 4) / (1 + clock_ppm * 1e-6) * 4
        x = np.interp(at, np.arange(wide.size), wide)
    rng = np.random.RandomState(seed)
    power = np.mean(np.abs(x) ** 2)
    noise = (rng.randn(x.size) + 1j * rng.randn(x.size)) * np.sqrt(power / 2 / 10 ** (snr_db / 10.))
    return (x + noise) * np.exp(2j * np.pi * offset_hz / c.FS * np.arange(x.size))


def noise(n, seed=3):
    rng = np.random.RandomState(seed)
    return rng.randn(n) + 1j * rng.randn(n)


def test_nr_sequences_are_the_ones_of_38211():
    bits = lambda d: ''.join('0' if v > 0 else '1' for v in d[:16])
    assert bits(c.nr_pss(0)) == '0110111100111001'
    assert bits(c.nr_pss(2)) == '1111110001110110'
    assert bits(c.nr_sss(0, 0)) == '0000000000100000'
    assert bits(c.nr_sss(200, 1)) == '1000110101010100'


def test_lte_sequences_are_distinct():
    assert np.allclose(np.abs(c.lte_pss(0)), 1) and c.lte_pss(0).size == 62
    rows = {tuple(c.lte_sss(n1, 0, sf)) for n1 in range(168) for sf in (0, 5)}
    assert len(rows) == 336


@pytest.mark.parametrize('offset', [-6900., -800., 40., 3210., 7000.])
def test_prefix_gives_the_offset_modulo_15_khz(offset):
    x = received(cell_signal('lte', 0.08), offset + 2 * c.SCS)
    cp = c.cp_offset(x)
    assert cp.coherence > 0.95
    assert abs(cp.offset_hz - offset) < 30 and cp.stderr_hz < 30


def test_dc_and_a_standing_carrier_do_not_pull_the_offset():
    x = received(cell_signal('lte', 0.2), 4000.)
    amp = np.sqrt(np.mean(np.abs(x) ** 2))
    x = x + amp + amp * np.exp(2j * np.pi * 250e3 / c.FS * np.arange(x.size))
    cp = c.cp_offset(x)
    assert abs(cp.offset_hz - 4000.) < 80


def test_noise_is_not_an_ofdm_signal():
    assert c.cp_offset(noise(c.FS // 5)).coherence < c.MIN_COHERENCE


# (RAT, tuned frequency, carrier centre, crystal error): the carrier on its raster
@pytest.mark.parametrize('rat,tuned,carrier,ppm', [
    ('lte', 796e6, 796e6, 61.6 * 0.8), ('lte', 8e8, 8e8, -0.8),
    ('lte', 943.5e6 - 225e3, 943.5e6, 1.0), ('nr', 773.35e6, 773.35e6, 24.),
    ('nr', 773.35e6, 773.45e6, -0.5)])
def test_cell_found_with_its_whole_offset(rat, tuned, carrier, ppm):
    offset = carrier - tuned * (1 + ppm * 1e-6)
    x = received(cell_signal(rat, 0.21, nid1=77, nid2=2), offset, clock_ppm=ppm)
    cell = c.find_cell(x, rat, tuned, 260e3)
    assert cell is not None
    assert cell.pci == 3 * 77 + 2
    assert abs(cell.offset_hz - offset) < 40
    assert abs(c.error_ppm(rat, tuned, cell.offset_hz) - ppm) < 0.05


def test_raster():
    assert c.carrier_of('lte', 796.04e6) == 796.0e6
    assert c.carrier_of('nr', 773.37e6) == 773.35e6      # GSCN raster: ..., 773.25, 773.35, 773.45
    assert c.error_ppm('lte', 8e8, -8000.) == pytest.approx(10.)


def test_weak_cell_is_found():
    x = received(cell_signal('lte', 0.21), 1500., snr_db=-3.)
    cell = c.find_cell(x, 'lte', 8e8, 40e3)
    assert cell is not None and abs(cell.offset_hz - 1500.) < 100


@pytest.mark.parametrize('rat', ['lte', 'nr'])
def test_no_cell_without_synchronisation_signals(rat):
    ofdm = received(cell_signal(rat, 0.21, sync=False), 2000.)
    assert c.find_cell(ofdm, rat, 8e8, 260e3) is None
    assert c.find_cell(noise(ofdm.size), rat, 8e8, 260e3) is None


def test_short_or_dead_input_is_no_cell():
    assert c.find_cell(np.zeros(100, complex), 'lte', 8e8, 40e3) is None
    assert c.find_cell(np.zeros(c.FS // 5, complex), 'lte', 8e8, 40e3) is None
