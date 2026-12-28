# -*- coding: utf-8 -*-
"""Airspy Mini: how long after a retune do samples of the OLD frequency arrive?

airspy_probe.py watches only the level, so a burst in the air looks to it like
a receiver that has not settled. Here every block of 8192 samples is compared
by the shape of its spectrum with a steady recording of the frequency that was
left and of the new one. A block like neither is a burst and is counted apart,
unless it comes right after the retune or right after the old samples (the
tuner settling): then it belongs to the tail.

    python airspy_tail_probe.py                 antenna connected, window closed
    python airspy_tail_probe.py --trials 20     shorter

Changes nothing. Writes airspy_tail_<date>.txt next to this file.
"""
import argparse
import collections
import dataclasses
import datetime
import math
import os
import sys
import time

import numpy as np

BLOCK = 8192
SEG = 256
BUFFER = 65536
RATE = 6000000
REF = 1 << 21           # a steady recording of one frequency
BEFORE = 1 << 19        # thrown away on the frequency we leave
READ = 1 << 21          # looked at after the retune: 32 buffers, 350 ms
# pairs in MHz: broadcast FM against a place without it, and one tile step inside FM
PAIRS = ((98.0, 150.0), (94.0, 97.9))

Look = collections.namedtuple('Look', 'tail other')
Direction = collections.namedtuple('Direction', 'tails others lost')


class NotConclusive(Exception):
    pass


def shapes(x):
    """Spectrum of every whole block of ``x``, each scaled to a sum of 1."""
    n = x.size // BLOCK
    seg = x[:n * BLOCK].reshape(n, BLOCK // SEG, SEG) * np.hanning(SEG)
    p = (np.abs(np.fft.fft(seg, axis=2)) ** 2).mean(axis=1) + 1e-30
    return p / p.sum(axis=1, keepdims=True)


def distance(p, ref):
    return (p * np.log(p / ref)).sum(axis=1)


class Classifier(object):
    def __init__(self, old, new):
        po, pn = shapes(old), shapes(new)
        h = len(po) // 2
        self.old, self.new = po[:h].mean(axis=0), pn[:h].mean(axis=0)
        # the other halves say how steady air looks
        to, tn = po[h:], pn[h:]
        lead_o = distance(to, self.new) - distance(to, self.old)     # > 0: looks old
        lead_n = distance(tn, self.new) - distance(tn, self.old)
        lo, hi = np.percentile(lead_n, 99.5), np.percentile(lead_o, 5)
        if not lo < hi or hi <= 0:
            raise NotConclusive('the two frequencies look too much alike in this air')
        self.threshold = max((lo + hi) / 2., 0.)
        self.far = 3. * max(np.percentile(distance(to, self.old), 99),
                            np.percentile(distance(tn, self.new), 99))

    def look(self, x):
        p = shapes(x)
        d_old, d_new = distance(p, self.old), distance(p, self.new)
        other = np.minimum(d_old, d_new) > self.far
        old = (d_new - d_old > self.threshold) & ~other
        pair = old[:-1] & old[1:]               # one block alone can be chance
        idx = np.flatnonzero(pair)
        end = int(idx[-1]) + 2 if idx.size else 0
        # like neither, right at the start or right after the old ones: the tuner settling
        while end < other.size and other[end]:
            end += 1
        return Look(end * BLOCK, int(other.sum()))


def open_raw(lib=None):
    """The scanner's backend, but it hands over everything after a retune."""
    from wwb_scanner.receivers import airspy
    rx = airspy.AirspyReceiver(lib=lib)
    rx._profile = dataclasses.replace(rx.profile, settle_samples=0)
    rx.late_after = float('inf')      # nor the buffers queued during a pause (C-2)
    return rx


def steady(rx, hz):
    from wwb_scanner.receivers import SamplesDropped
    for _ in range(5):
        try:
            rx.tune(hz)
            rx.read(2 * REF)
            return rx.read(REF)
        except SamplesDropped:
            pass
    raise IOError('samples are lost all the time: try another USB port')


def direction(rx, src, dst, trials):
    from wwb_scanner.receivers import SamplesDropped
    clf = Classifier(steady(rx, src), steady(rx, dst))
    tails, others, lost = [], 0, 0
    while len(tails) < trials and lost < trials:
        try:
            rx.tune(src)
            rx.read(BEFORE)
            rx.tune(dst)
            x = rx.read(READ)
        except SamplesDropped:
            lost += 1
            continue
        got = clf.look(x)
        tails.append(got.tail)
        others += bool(got.other)
    return Direction(tails, others, lost)


def recommended(tails):
    """Buffers that cover the longest tail, and one more."""
    return int(math.ceil(max(tails) / float(BUFFER))) + 1


def describe(src, dst, res):
    lines = ['', '%.1f -> %.1f MHz, %d tries' % (src / 1e6, dst / 1e6, len(res.tails))]
    if res.tails:
        b = np.array(res.tails) / float(BUFFER)
        lines += ['  old samples after the retune, buffers: median %.2f, 95%% %.2f, max %.2f'
                  % (np.median(b), np.percentile(b, 95), b.max()),
                  '  tries with old samples beyond: ' + ', '.join(
                      '%d buf: %d' % (k, int((b > k).sum())) for k in (2, 3, 4, 9)),
                  '  every try, buffers: ' + ' '.join('%.1f' % v for v in b)]
    lines += ['  tries with a burst (like neither frequency): %d' % res.others,
              '  tries given up, samples lost on USB: %d' % res.lost]
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--trials', type=int, default=60)
    ap.add_argument('--gain', type=int, default=15)
    args = ap.parse_args(argv)
    try:
        rx = open_raw()
    except (IOError, RuntimeError) as exc:
        print(exc)
        return 1
    now = datetime.datetime.now()
    lines = ['airspy_tail_probe %s, Airspy %s, 6 MS/s, gain %d'
             % (now.strftime('%Y-%m-%d %H:%M'), rx.serial, args.gain)]
    tails, t0, code = [], time.time(), 0
    try:
        rx.sample_rate = RATE
        rx.gain = args.gain
        for a, b in PAIRS:
            for src, dst in ((a * 1e6, b * 1e6), (b * 1e6, a * 1e6)):
                print('%.1f -> %.1f MHz ...' % (src / 1e6, dst / 1e6), flush=True)
                try:
                    res = direction(rx, src, dst, args.trials)
                except NotConclusive as exc:
                    part = ['', '%.1f -> %.1f MHz' % (src / 1e6, dst / 1e6),
                            '  NOT CONCLUSIVE: %s' % exc]
                else:
                    tails += res.tails
                    part = describe(src, dst, res)
                lines += part
                print('\n'.join(part[:5]), flush=True)
    except (IOError, RuntimeError) as exc:
        lines += ['', 'The measurement stopped: %s' % exc]
        code = 1
    finally:
        rx.close()
    if tails:
        lines += ['', 'all directions: %d tries, longest tail %.2f buffers'
                  % (len(tails), max(tails) / float(BUFFER)),
                  'longest tail + 1 buffer of margin: %d' % recommended(tails)]
    else:
        lines += ['', 'No usable tries. Is the antenna connected?']
    lines += ['took %.0f s' % (time.time() - t0)]
    text = '\n'.join(lines) + '\n'
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        'airspy_tail_%s.txt' % now.strftime('%Y%m%d_%H%M%S'))
    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    print(text)
    print('written: %s' % path)
    return code


if __name__ == '__main__':
    sys.exit(main())
