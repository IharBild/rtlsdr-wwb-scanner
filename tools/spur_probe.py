#!/usr/bin/env python3
"""Замер для DSP-1 (В): свой спур донгла или чужой передатчик (V23.5, TODO-HW, на железе НЕ проверялся).

Идея эксперта: свой спур донгла стоит ровно на k x 14,4 МГц по шкале самого приёмника, а настоящий передатчик
сдвинут ошибкой кварца донгла. Скрипт читает узкое окно (~300 Гц на бин) вокруг каждой заданной частоты и печатает,
на сколько Гц от номинала стоит самый высокий пик и насколько он выше шума.

    python tools/spur_probe.py                       частоты 489.6 518.4 547.2 и усиление 29.7 dB
    python tools/spur_probe.py 518.4 576.0 --gain 29.7 --seconds 2
    python tools/spur_probe.py 518.4 --ref 100.1     вдобавок опорная частота (известная FM-станция)

Шаги замера на ПК: 1) терминатор 50 Ом на входе, 2) то же с антенной, 3) то же с включённым микрофоном на
частоте спура. Сохраните вывод каждого в файл и пришлите. Ничего не пишет на диск и не меняет настройки программы.
"""
import argparse
import sys

import numpy as np

NFFT = 8192                     # 2.4 MS/s / 8192 = 293 Hz per bin
OFFSET_HZ = 400e3               # the tuner is set this far below the frequency to look at
DISCARD = 16384                 # samples after a retune that are thrown away (as in the scan)


def analyze(iq, fs, nominal_hz, center_hz, span_hz=5000., noise_span_hz=100000., nfft=NFFT):
    """(offset of the highest peak from ``nominal_hz`` in Hz, its level above the median of the neighbourhood in
    dB) for a record ``iq`` taken at ``fs`` with the tuner at ``center_hz``. The estimate uses the three bins
    around the peak (parabola on the dB values), so it is finer than one bin (~293 Hz)."""
    iq = np.asarray(iq)
    nseg = (len(iq) - nfft // 2) // (nfft // 2)
    if nseg < 1:
        raise ValueError('record too short')
    win = np.hanning(nfft + 1)[:-1]
    p = np.zeros(nfft)
    for i in range(nseg):
        seg = iq[i * (nfft // 2): i * (nfft // 2) + nfft]
        p += np.abs(np.fft.fft(seg * win)) ** 2
    p = np.fft.fftshift(p) / nseg
    f = center_hz + np.fft.fftshift(np.fft.fftfreq(nfft, 1. / fs))
    db = 10. * np.log10(p + 1e-30)
    near = np.abs(f - nominal_hz) <= span_hz
    around = (np.abs(f - nominal_hz) <= noise_span_hz) & ~near
    if not near.any() or not around.any():
        raise ValueError('the frequency is outside the record')
    idx = np.flatnonzero(near)
    k = idx[int(np.argmax(db[idx]))]
    if 0 < k < nfft - 1:
        a, b, c = db[k - 1], db[k], db[k + 1]
        den = a - 2 * b + c
        shift = 0.5 * (a - c) / den if den != 0 else 0.
    else:
        shift = 0.
    bin_hz = fs / nfft
    peak_hz = f[k] + shift * bin_hz
    return float(peak_hz - nominal_hz), float(db[k] - np.median(db[around]))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('freqs', nargs='*', type=float, default=[489.6, 518.4, 547.2], help='MHz')
    ap.add_argument('--gain', type=float, default=29.7)
    ap.add_argument('--seconds', type=float, default=1.0)
    ap.add_argument('--ref', type=float, default=None, help='MHz of a known transmitter (for the crystal error)')
    a = ap.parse_args(argv)
    try:
        from wwb_scanner.receivers.librtlsdr import RtlSdr
    except ImportError:
        raise SystemExit('WWB Scanner is not installed in this Python: use the venv of the program.')
    fs = 2.4e6
    sdr = RtlSdr()
    try:
        sdr.sample_rate = fs
        sdr.gain = a.gain
        n = max(NFFT * 8, int(fs * a.seconds) // 1024 * 1024)
        print('gain %.1f dB, %.1f s per frequency, bin %.0f Hz (TODO-HW: not verified on hardware)'
              % (a.gain, a.seconds, fs / NFFT))
        print('%-10s %-14s %-12s' % ('MHz', 'peak - nominal', 'above noise'))
        for mhz in list(a.freqs) + ([a.ref] if a.ref else []):
            centre = mhz * 1e6 - OFFSET_HZ          # not at the centre: the DC spike of the dongle sits there
            sdr.center_freq = centre
            sdr.read_samples(DISCARD)
            iq = sdr.read_samples(n)
            off, snr = analyze(iq, fs, mhz * 1e6, centre)
            print('%-10.3f %+10.0f Hz   %6.1f dB%s' % (mhz, off, snr, '   (reference)' if mhz == a.ref else ''))
    finally:
        sdr.close()


if __name__ == '__main__':
    sys.exit(main())
