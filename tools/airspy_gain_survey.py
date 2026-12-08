# -*- coding: utf-8 -*-
"""Замер всех ступеней усиления Airspy Mini по всему диапазону.

Каждая плитка (4 МГц, через каждые --step МГц) читается на всех индексах
sensitivity 0-21 подряд: вверх и обратно вниз. По разнице двух проходов видно,
где эфир успел измениться. Из этих чисел делаются таблица ступеней усиления и
профиль для "Suggest gain".

    python airspy_gain_survey.py --antenna       антенна на обычном месте,
                                                 свои передатчики выключены
    python airspy_gain_survey.py --terminator    на входе заглушка 50 Ом

Один замер идёт около 19 минут (расчёт по времени перестройки). Программа
сканера должна быть закрыта. Bias tee не включается. Результат: файл
airspy_gain_results/<режим>_<дата-время>.npz рядом со скриптом; пишется по
ходу работы, прерванный замер тоже годится.
"""
import argparse
import datetime
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
FS = 6000000
KEEP_MHZ = 2.0          # of a tile: the flat part at 6 MS/s (measured 08.12.2026)
GAINS = tuple(range(22))
NFFT = 1024
SAMPLES = 131072        # 22 ms
SAVE_EVERY = 10         # tiles
MAX_REOPENS = 3


def tiles(lo, hi, step):
    """Centre frequencies (MHz)."""
    return [lo + KEEP_MHZ + step * k for k in range(int((hi - lo - 2 * KEEP_MHZ) // step) + 1)]


def keep_awake():
    if sys.platform == 'win32':
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)


def spectrum(x):
    """(dBFS/Hz, fftshifted) of the complex samples, Hann, no overlap."""
    w = np.hanning(NFFT)
    blocks = x[:x.size // NFFT * NFFT].reshape(-1, NFFT)
    p = (np.abs(np.fft.fft(blocks * w, axis=1)) ** 2).mean(axis=0) / (FS * np.sum(w ** 2))
    return 10 * np.log10(np.fft.fftshift(p) + 1e-30)


def read_stats(rx, samples, level):
    x = np.asarray(rx.read(samples))
    peak = float(max(np.abs(x.real).max(), np.abs(x.imag).max()))
    clipped = float(np.mean((np.abs(x.real) >= level) | (np.abs(x.imag) >= level)))
    power = float(10 * np.log10(np.mean(np.abs(x - x.mean()) ** 2) + 1e-30))
    return spectrum(x), power, peak, clipped


def survey(rx, mode, outdir, lo=24., hi=1700., step=8., samples=SAMPLES, reopen=None):
    """Read every tile at every gain and return the path of the .npz."""
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, '%s_%s.npz' % (mode, datetime.datetime.now().strftime('%Y%m%d-%H%M%S')))
    offset = np.fft.fftshift(np.fft.fftfreq(NFFT, 1.0 / FS)) / 1e6
    keep = np.abs(offset) <= KEEP_MHZ
    cols = {k: [] for k in ('tile_mhz', 'gain', 'down', 'power_db', 'peak', 'clip_share', 'psd_db')}
    meta = {'mode': mode, 'gain_mode': rx.profile.gain_mode, 'clip_level': rx.profile.clip_level,
            'sample_rate': FS, 'samples': samples, 'serial': getattr(rx, 'serial_number', None),
            'started': datetime.datetime.now().isoformat(timespec='seconds'),
            'errors': [], 'finished': False}
    centres = tiles(lo, hi, step)
    reopens, t0 = 0, time.time()

    def save():
        tmp = path + '.tmp.npz'
        np.savez_compressed(tmp, offset_mhz=offset[keep], meta=json.dumps(meta),
                            **{k: np.asarray(v) for k, v in cols.items()})
        os.replace(tmp, path)

    rx.sample_rate = FS
    i = 0
    while i < len(centres):
        mhz = centres[i]
        rows = []
        try:
            rx.tune(mhz * 1e6)
            for down, gains in ((0, GAINS), (1, GAINS[::-1])):
                for g in gains:
                    rx.gain = g
                    psd, power, peak, clipped = read_stats(rx, samples, rx.profile.clip_level)
                    rows.append((mhz, g, down, power, peak, clipped, psd[keep].astype(np.float32)))
        except Exception as exc:
            meta['errors'].append('%.1f MHz: %s' % (mhz, exc))
            print('  %.1f MHz: %s' % (mhz, exc), flush=True)
            if reopen is None or reopens >= MAX_REOPENS:
                break
            reopens += 1
            try:
                rx.close()
            except Exception:
                pass
            time.sleep(2.)
            rx = reopen()
            rx.sample_rate = FS
            continue                    # the same tile again
        for row in rows:
            for key, value in zip(('tile_mhz', 'gain', 'down', 'power_db', 'peak', 'clip_share', 'psd_db'), row):
                cols[key].append(value)
        i += 1
        if i % SAVE_EVERY == 0 or i == len(centres):
            save()
            left = (time.time() - t0) / i * (len(centres) - i)
            print('%3d из %d плиток, %.0f МГц, осталось около %.0f мин' % (i, len(centres), mhz, left / 60.),
                  flush=True)
    meta['finished'] = i == len(centres)
    save()
    if reopens:
        rx.close()              # the one opened here; the caller closes its own
    return path


# ------------------------------------------------------------------ the profile

BANDS_MHZ = ((24, 88), (88, 108), (108, 174), (174, 240), (240, 400), (400, 470), (470, 560),
             (560, 700), (700, 790), (790, 960), (960, 1190), (1190, 1700))
PROFILE_GAINS = tuple(range(8, 22))     # below 8 no step could be measured on a signal
STRONG_DB = 10.                         # a signal: this far over the floor of its tile
# |I| or |Q| from which the steps of the survey's signals get smaller. Used only to leave
# such tiles out of the step measurement; the overload level of the program stays at 0.25
# (the raw samples of 08.12.2026 stopped at 1400-1550 of 2047; not reconciled with this).
COMPRESSED = 0.5
OVERLOAD_SHARE = 1e-3                   # as sample_processing.OVERLOAD_RATIO


def _table(path):
    """tiles (MHz), psd as power [tile, pass, gain, bin], peak and share of
    samples over the program's overload level [tile, gain]."""
    d = np.load(path)
    centres = sorted(set(d['tile_mhz'].tolist()))
    at = {t: i for i, t in enumerate(centres)}
    sel = np.abs(d['offset_mhz']) > 0.1
    psd = np.full((len(centres), 2, len(GAINS), int(sel.sum())), np.nan)
    peak = np.zeros((len(centres), len(GAINS)))
    over = np.zeros_like(peak)
    for mhz, down, g, row, top, share in zip(d['tile_mhz'], d['down'], d['gain'], d['psd_db'], d['peak'],
                                             d['clip_share']):
        psd[at[mhz], down, g] = 10 ** (row[sel] / 10.)
        peak[at[mhz], g] = max(peak[at[mhz], g], top)
        over[at[mhz], g] = max(over[at[mhz], g], share)
    return np.array(centres), psd, peak, over


def gain_steps(psd, peak):
    """dB from index g-1 to g (NaN: not measured), on signals the antenna heard."""
    floor = np.median(psd, axis=3, keepdims=True)
    steps = np.full(len(GAINS), np.nan)
    for g in range(1, len(GAINS)):
        found = []
        for t in range(psd.shape[0]):
            if peak[t, g] >= COMPRESSED:
                continue
            strong = np.all(psd[t, :, g - 1] > floor[t, :, g - 1] * 10 ** (STRONG_DB / 10.), axis=0)
            if strong.sum() < 3:
                continue
            low = psd[t, :, g - 1][:, strong] - floor[t, :, g - 1]
            high = np.maximum(psd[t, :, g][:, strong] - floor[t, :, g], 1e-30)
            d = 10 * np.log10(high / low)                       # up pass and down pass
            same = np.abs(d[0] - d[1]) < 1.
            if same.sum() >= 3:
                found.append(np.median(d.mean(axis=0)[same]))
        if len(found) >= 3:
            steps[g] = np.median(found)
    return steps


def build_profile(antenna_path, terminator_path):
    """What "Suggest gain" reads: per band and index the sensitivity lost (the
    noise with the terminator, referred to the input) and the share of tiles
    the program would call overloaded (the clip_level of the profile)."""
    centres, psd, peak, over = _table(antenna_path)
    quiet_centres, quiet, _, _ = _table(terminator_path)
    steps = gain_steps(psd, peak)
    if not np.all(np.isfinite(steps[PROFILE_GAINS[1]:])):
        raise ValueError('not every gain step from %d on could be measured' % PROFILE_GAINS[1])
    gain = np.zeros(len(GAINS))             # dB relative to the highest index
    for g in range(GAINS[-1] - 1, PROFILE_GAINS[0] - 1, -1):
        gain[g] = gain[g + 1] - steps[g + 1]
    floor = 10 * np.log10(np.mean(10 ** (np.median(10 * np.log10(quiet), axis=3) / 10.), axis=1))
    index = list(PROFILE_GAINS)
    bands = []
    for lo, hi in BANDS_MHZ:
        here = (quiet_centres >= lo) & (quiet_centres < hi)
        seen = (centres >= lo) & (centres < hi)
        if not here.any() or not seen.any():
            continue
        noise = np.median(floor[here][:, index], axis=0) - gain[index]
        bands.append({'lo': lo, 'hi': hi,
                      'loss': [round(float(v), 2) for v in noise - noise.min()],
                      'clip': [round(float(v), 3) for v in np.mean(over[seen][:, index] >= OVERLOAD_SHARE, axis=0)]})
    return {'version': 1, 'gains': index, 'bands': bands,
            'steps_db': {str(g): round(float(steps[g]), 2) for g in index[1:]},
            'note': 'Airspy Mini, sensitivity gain, gain surveys of 08.12.2026 in Warsaw, '
                    'own transmitters off; one receiver, one site.'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--antenna', action='store_true')
    group.add_argument('--terminator', action='store_true')
    group.add_argument('--analyze', nargs=3, metavar=('ANTENNA.npz', 'TERMINATOR.npz', 'OUT.json'))
    parser.add_argument('--step', type=float, default=8.)
    args = parser.parse_args(argv)
    if args.analyze:
        with open(args.analyze[2], 'w', encoding='utf-8') as fh:
            json.dump(build_profile(*args.analyze[:2]), fh, indent=1)
        return 0
    from wwb_scanner.receivers.airspy import AirspyReceiver
    keep_awake()
    mode = 'antenna' if args.antenna else 'terminator'
    print('Замер "%s". Окно не закрывать.' % mode, flush=True)
    rx = AirspyReceiver()
    try:
        path = survey(rx, mode, os.path.join(HERE, 'airspy_gain_results'), step=args.step,
                      reopen=AirspyReceiver)
    finally:
        rx.close()
    done = json.loads(str(np.load(path)['meta']))['finished']
    print('%s: %s' % ('Готово' if done else 'НЕ ДО КОНЦА', path), flush=True)
    return 0 if done else 1


if __name__ == '__main__':
    sys.exit(main())
