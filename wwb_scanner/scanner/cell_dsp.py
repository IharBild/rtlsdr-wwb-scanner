"""Frequency offset of the receiver, measured on 4G LTE and 5G NR base stations: the signal processing.

A wide area base station keeps its carrier within 0.05 ppm (3GPP TS 36.104 / 38.104, 6.5.1), so
what a dongle reads differently is its own crystal (the job of "kalibrate-rtl" with GSM). Every
function here works on complex samples at ``FS`` = 1.92 MS/s (128-point FFT, 15 kHz subcarriers;
LTE and the 15 kHz NR carriers of band n28 alike). Three steps:

1. ``cp_offset``: the cyclic prefix repeats the end of its OFDM symbol, so the phase between the
   two copies gives the offset modulo 15 kHz. Precise, but blind to whole subcarriers.
2. ``find_pss``: the primary synchronisation signal at every whole-subcarrier shift.
3. ``find_cell``: the secondary synchronisation signal decides which of the PSS candidates is a
   real cell. It is needed for LTE, whose Zadoff-Chu PSS gives a strong peak (shifted in time)
   at a wrong whole-subcarrier shift too.

The offset returned is where the carrier centre (LTE) or the SS block centre (NR) lies relative to
the tuned frequency, Hz. 3GPP TS 36.211 6.11, TS 38.211 7.4.2 and 7.4.3.

# TODO-HW: the thresholds below were chosen on synthetic signals and on public RTL-SDR recordings of
# other people's dongles. One run on a dongle of the project (25.12.2026) found 6 cells with them.
"""
import math
from collections import namedtuple

import numpy as np

FS = 1920000
NFFT = 128
SCS = 15000                     # Hz, subcarrier spacing
SLOT = 960                      # 0.5 ms
CP = 9                          # samples of a normal cyclic prefix (the first of a slot: 10)
SYMBOL = NFFT + CP
# where the 7 symbols of a slot start
_STARTS = np.array([0] + [138 + SYMBOL * i for i in range(6)])

BLOCK = 19200                   # 10 ms: the sample clock drifts below 2 samples inside one
MIN_BLOCKS = 4
MIN_COHERENCE = 0.6             # of the block phases; noise gives about 1 / sqrt(blocks)
MIN_PSS_Z = 15.0                # the folded PSS peak above the spread of the fold (noise: up to 12)
MIN_SSS = 0.25                  # mean normalised SSS correlation (noise: below 0.12)
SEARCH_S = 0.2                  # of the samples used to search the cell
MAX_CANDIDATES = 8

PERIOD = {'lte': 9600, 'nr': 38400}     # PSS every 5 ms; SS block: 20 ms assumed
# SSS symbol relative to the PSS symbol: LTE FDD one before (normal CP), NR SS block two after
SSS_AT = {'lte': -SYMBOL, 'nr': 2 * SYMBOL}
# subcarriers of PSS and SSS relative to the centre
BINS = {'lte': np.r_[np.arange(-31, 0), np.arange(1, 32)], 'nr': np.arange(-64, 63)}

Cp = namedtuple('Cp', 'offset_hz stderr_hz coherence blocks')
Pss = namedtuple('Pss', 'shift nid2 start z')
Cell = namedtuple('Cell', 'offset_hz stderr_hz pci sss_score pss_z')


# ------------------------------------------------------------------ raster

def carrier_of(rat, hz):
    """The nearest frequency a carrier centre (LTE: 100 kHz channel raster) or an SS block centre
    (NR below 3 GHz: N x 1200 kHz + 50, 150 or 250 kHz) can have."""
    if rat == 'lte':
        return round(hz / 1e5) * 1e5
    return round((hz - 5e4) / 1e5) * 1e5 + 5e4


def error_ppm(rat, tuned_hz, offset_hz):
    """The error of the receiver's crystal (positive: it runs fast) from a cell found
    ``offset_hz`` from the tuned frequency. Unambiguous below 50 ppm (half the raster)."""
    seen = tuned_hz + offset_hz
    return (carrier_of(rat, seen) - seen) / float(tuned_hz) * 1e6


# ------------------------------------------------------------------ sequences

def _msequence(length, taps, init):
    x = list(init)
    n = len(init)
    for i in range(length - n):
        x.append(sum(x[i + t] for t in taps) % 2)
    return 1 - 2 * np.array(x, dtype=np.float64)


def lte_pss(nid2):
    u = (25, 29, 34)[nid2]
    n = np.arange(63)
    d = np.exp(-1j * np.pi * u * n * (n + 1) / 63.)
    return np.delete(d, 31)


_S = _msequence(31, (2, 0), (0, 0, 0, 0, 1))
_C = _msequence(31, (3, 0), (0, 0, 0, 0, 1))
_Z = _msequence(31, (4, 2, 1, 0), (0, 0, 0, 0, 1))


def _lte_m0_m1(nid1):
    q1 = nid1 // 30
    q = (nid1 + q1 * (q1 + 1) // 2) // 30
    m = nid1 + q * (q + 1) // 2
    m0 = m % 31
    return m0, (m0 + m // 31 + 1) % 31


def lte_sss(nid1, nid2, subframe):
    """62 values of the LTE SSS in subframe 0 or 5 (FDD)."""
    m0, m1 = _lte_m0_m1(nid1)
    n = np.arange(31)
    s0, s1 = _S[(n + m0) % 31], _S[(n + m1) % 31]
    c0, c1 = _C[(n + nid2) % 31], _C[(n + nid2 + 3) % 31]
    z0, z1 = _Z[(n + m0) % 31], _Z[(n + m1) % 31]
    d = np.empty(62)
    if subframe == 0:
        d[0::2], d[1::2] = s0 * c0, s1 * c1 * z0
    else:
        d[0::2], d[1::2] = s1 * c0, s0 * c1 * z1
    return d


_NR_PSS = _msequence(127, (4, 0), (0, 1, 1, 0, 1, 1, 1))
_NR_X0 = _msequence(127, (4, 0), (1, 0, 0, 0, 0, 0, 0))
_NR_X1 = _msequence(127, (1, 0), (1, 0, 0, 0, 0, 0, 0))


def nr_pss(nid2):
    return _NR_PSS[(np.arange(127) + 43 * nid2) % 127]


def nr_sss(nid1, nid2):
    n = np.arange(127)
    m0 = 15 * (nid1 // 112) + 5 * nid2
    m1 = nid1 % 112
    return _NR_X0[(n + m0) % 127] * _NR_X1[(n + m1) % 127]


def _pss_values(rat, nid2):
    return lte_pss(nid2) if rat == 'lte' else nr_pss(nid2)


def _sss_table(rat, nid2):
    """(hypotheses, subframes, subcarriers); NR has one kind of SS block."""
    if rat == 'lte':
        return np.array([[lte_sss(n1, nid2, sf) for sf in (0, 5)] for n1 in range(168)])
    return np.array([[nr_sss(n1, nid2)] for n1 in range(336)])


def pss_time(rat, nid2):
    """The PSS symbol without its cyclic prefix, 128 samples."""
    grid = np.zeros(NFFT, dtype=np.complex128)
    grid[BINS[rat] % NFFT] = _pss_values(rat, nid2)
    return np.fft.ifft(grid)


# ------------------------------------------------------------------ 1. cyclic prefix

def cp_offset(iq):
    """``Cp``: the offset modulo 15 kHz, in [-7.5, 7.5) kHz. ``coherence`` near 1 for an OFDM
    signal with 15 kHz subcarriers, low for noise; a standing carrier or DC does not count
    (it correlates alike at every position of the slot, and that mean is taken out)."""
    x = np.asarray(iq, dtype=np.complex128)
    x = x - x.mean()
    values = []
    for at in range(0, x.size - BLOCK - NFFT - CP + 1, BLOCK):
        seg = x[at:at + BLOCK + NFFT + CP]
        d = seg[:-NFFT] * np.conj(seg[NFFT:])
        s = np.concatenate(([0], np.cumsum(d)))
        s = (s[CP:] - s[:-CP])[:BLOCK]                    # sum over one prefix
        fold = s.reshape(-1, SLOT).sum(axis=0)
        fold = fold - fold.mean()
        comb = sum(np.roll(fold, -o) for o in _STARTS)    # the 7 prefixes of a slot together
        values.append(comb[np.argmax(np.abs(comb))])
    n = len(values)
    if n < MIN_BLOCKS:
        return Cp(float('nan'), float('nan'), 0., n)
    v = np.array(values)
    total = v.sum()
    weight = np.abs(v)
    if weight.sum() <= 0 or abs(total) <= 0:
        return Cp(float('nan'), float('nan'), 0., n)
    coherence = float(abs(total) / weight.sum())
    hz_per_rad = FS / (2 * np.pi * NFFT)
    offset = -np.angle(total) * hz_per_rad
    residual = np.angle(v * np.conj(total))
    spread = np.sqrt(np.sum(weight * residual ** 2) / weight.sum())
    return Cp(float(offset), float(spread * hz_per_rad / np.sqrt(n - 1)), coherence, n)


def resample(iq, fs_in):
    """``iq`` recorded at ``fs_in`` (whole Hz) as samples at ``FS``: the spectrum within +-FS/2 is kept
    (FFT method), the frequencies stay as they are. For a receiver that can not record at ``FS``."""
    x = np.asarray(iq, dtype=np.complex128)
    common = math.gcd(int(FS), int(fs_in))
    up, down = int(FS) // common, int(fs_in) // common
    blocks = x.size // down
    n, m = blocks * down, blocks * up
    spectrum = np.fft.fft(x[:n])
    kept = np.concatenate((spectrum[:m // 2], spectrum[n - (m - m // 2):]))
    return np.fft.ifft(kept) * (m / float(n))


# ------------------------------------------------------------------ 2. PSS

def _shifted(iq, hz):
    return iq * np.exp(-2j * np.pi * hz / FS * np.arange(iq.size))


def find_pss(iq, rat, frac_hz, shifts, tuned_hz):
    """PSS candidates of ``iq`` (best first) for the whole-subcarrier ``shifts``."""
    y = _shifted(np.asarray(iq[:int(SEARCH_S * FS)], dtype=np.complex128), frac_hz)
    y -= y.mean()
    size = 1 << int(np.ceil(np.log2(y.size + NFFT)))
    spectrum = np.fft.fft(y, size)
    energy = np.concatenate(([0.], np.cumsum(np.abs(y) ** 2)))
    energy = energy[NFFT:] - energy[:-NFFT]
    valid = energy.size
    energy = np.maximum(energy, 1e-3 * np.median(energy) + 1e-30)
    period = PERIOD[rat]
    n = np.arange(valid)
    found = []
    templates = []
    for nid2 in range(3):
        t = pss_time(rat, nid2)
        templates.append((np.conj(np.fft.fft(t, size)), float(np.sum(np.abs(t) ** 2))))
    for shift in shifts:
        # the dongle's sample clock runs off the same crystal as its tuner
        clock = 1. + error_ppm(rat, tuned_hz, frac_hz + shift * SCS) * 1e-6
        index = np.rint(n / clock).astype(np.int64) % period
        count = np.maximum(np.bincount(index, minlength=period), 1)
        for nid2, (conj_t, t_energy) in enumerate(templates):
            corr = np.fft.ifft(spectrum * np.roll(conj_t, shift * size // NFFT))[:valid]
            metric = np.abs(corr) ** 2 / (energy * t_energy)
            fold = np.bincount(index, weights=metric, minlength=period) / count
            at = int(np.argmax(fold))
            med = np.median(fold)
            mad = 1.4826 * np.median(np.abs(fold - med))
            z = float((fold[at] - med) / (mad + 1e-30))
            found.append(Pss(shift, nid2, at, z))
    found.sort(key=lambda p: -p.z)
    return found[:MAX_CANDIDATES]


# ------------------------------------------------------------------ 3. SSS

def check_sss(iq, rat, frac_hz, pss, tuned_hz):
    """(score, cell identity) of one PSS candidate: the SSS equalised by the channel of its PSS."""
    offset = frac_hz + pss.shift * SCS
    y = _shifted(np.asarray(iq[:int(SEARCH_S * FS)], dtype=np.complex128), offset)
    clock = 1. + error_ppm(rat, tuned_hz, offset) * 1e-6
    period = PERIOD[rat]
    bins = BINS[rat] % NFFT
    conj_pss = np.conj(_pss_values(rat, pss.nid2))
    table = _sss_table(rat, pss.nid2)
    rows = []
    k = 0
    while True:
        at = int(round((pss.start + k * period) * clock))
        if at + max(SSS_AT[rat], 0) + NFFT > y.size:
            break
        s_at = at + SSS_AT[rat]
        if at >= 0 and s_at >= 0:
            h = np.fft.fft(y[at:at + NFFT])[bins] * conj_pss
            s = np.fft.fft(y[s_at:s_at + NFFT])[bins]
            norm = np.sqrt(np.sum(np.abs(h) ** 2) * np.sum(np.abs(s) ** 2))
            if norm > 0:
                z = s * np.conj(h) / norm
                rows.append((k, np.real(np.tensordot(table, z, axes=(2, 0)))))
        k += 1
    if len(rows) < 2:
        return 0., None
    if rat == 'lte':            # subframes 0 and 5 take turns; which one came first is unknown
        total = np.array([sum(r[:, (k + first) % 2] for k, r in rows) for first in (0, 1)])
        best = total.max(axis=0)
    else:
        best = sum(r[:, 0] for _k, r in rows)
    n1 = int(np.argmax(best))
    return float(best[n1] / len(rows)), 3 * n1 + pss.nid2


def find_cell(iq, rat, tuned_hz, max_shift_hz):
    """The strongest cell of ``rat`` ('lte' or 'nr') in ``iq``, or None. ``max_shift_hz``: how far
    from the tuned frequency its centre may lie (dongle error plus an inexact tuning)."""
    cp = cp_offset(iq)
    if not cp.coherence >= MIN_COHERENCE:
        return None
    span = int(np.ceil(max_shift_hz / float(SCS)))
    best = None
    for pss in find_pss(iq, rat, cp.offset_hz, range(-span, span + 1), tuned_hz):
        if pss.z < MIN_PSS_Z:
            continue
        score, pci = check_sss(iq, rat, cp.offset_hz, pss, tuned_hz)
        if score >= MIN_SSS and (best is None or score > best.sss_score):
            best = Cell(cp.offset_hz + pss.shift * SCS, cp.stderr_hz, pci, score, pss.z)
    return best
