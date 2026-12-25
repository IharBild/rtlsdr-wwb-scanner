"""Intermodulation between own transmitters: which of My frequencies is hit by
a product of the others. No Qt.

2T3O = 2A-B, 2T5O = 3A-2B, 2T7O = 4A-3B, 2T9O = 5A-4B, 3T3O = A+B-C (the names
are those of Wireless Workbench). A conflict: the product, or for ``ch_ch`` the
other carrier, is closer than the spacing (kHz); a spacing of 0 switches a check
off. All listed frequencies are taken as on at once and as sources; front-end
filters of the receivers are not modelled, so far-apart sources count too. It
only computes: it says nothing about what is on the air."""
import numpy as np

ORDERS = (('imd_2t3o', 2), ('imd_2t5o', 3), ('imd_2t7o', 4), ('imd_2t9o', 5))
NAMES = {'imd_2t3o': '2T3O', 'imd_2t5o': '2T5O', 'imd_2t7o': '2T7O',
         'imd_2t9o': '2T9O', 'imd_3t3o': '3T3O'}
KEYS = ('ch_ch', 'imd_2t3o', 'imd_2t5o', 'imd_2t7o', 'imd_2t9o', 'imd_3t3o')
# starting values of the program, kHz: not a maker's rule; a show file brings its own
DEFAULT_SPACING = dict(ch_ch=350, imd_2t3o=200, imd_2t5o=0, imd_2t7o=0, imd_2t9o=0, imd_3t3o=100)
LISTED = 40


class _Hits(object):
    """Counts every conflict, keeps the ``limit`` closest."""

    def __init__(self, hz, limit):
        self.hz, self.limit = hz, limit
        self.order = np.argsort(hz, kind='stable')
        self.sorted = hz[self.order]
        self.counts, self.kept = {}, []

    def near(self, kind, products, sources, spacing_hz):
        """products[n] made by the carriers sources[n, :] (indexes)."""
        lo = np.searchsorted(self.sorted, products - spacing_hz, side='right')
        hi = np.searchsorted(self.sorted, products + spacing_hz, side='left')
        many = np.maximum(hi - lo, 0)
        which = np.repeat(np.arange(products.size), many)
        if not which.size:
            return
        at = np.arange(which.size) - np.repeat(np.cumsum(many) - many, many) + lo[which]
        victim = self.order[at]
        own = (self.hz[sources[which]] == self.hz[victim][:, None]).any(axis=1)
        self.add(kind, victim[~own], sources[which][~own], products[which][~own], spacing_hz)

    def add(self, kind, victim, sources, products, spacing_hz):
        if not victim.size:
            return
        self.counts[kind] = self.counts.get(kind, 0) + int(victim.size)
        offset = self.hz[victim] - products
        ratio = np.abs(offset) / float(spacing_hz)
        best = np.argsort(ratio, kind='stable')[:self.limit]
        self.kept += [(float(ratio[n]), KEYS.index(kind), int(victim[n]),
                       tuple(int(i) for i in sources[n]), int(offset[n])) for n in best]
        if len(self.kept) > 4 * self.limit:
            self.kept = sorted(self.kept)[:self.limit]


def check(frequencies, spacing, limit=LISTED):
    """dict(hits=[dict(kind, victim, name, sources, source_names, offset_khz)],
    total, counts). ``frequencies``: [(MHz, name)]."""
    names = [n for _, n in frequencies]
    mhz = [f for f, _ in frequencies]
    hz = np.array([int(round(f * 1e6)) for f in mhz], dtype=np.int64)
    n = hz.size
    out = _Hits(hz, limit)
    width = dict((k, int(round(float(spacing.get(k) or 0) * 1000))) for k in KEYS)
    if n >= 2:
        first, second = np.triu_indices(n, 1)
        if width['ch_ch'] > 0:
            close = np.abs(hz[second] - hz[first]) < width['ch_ch']
            out.add('ch_ch', second[close], first[close][:, None], hz[first][close], width['ch_ch'])
        a, b = np.r_[first, second], np.r_[second, first]
        differ = hz[a] != hz[b]
        a, b = a[differ], b[differ]
        for kind, m in ORDERS:
            if width[kind] > 0 and a.size:
                out.near(kind, m * hz[a] - (m - 1) * hz[b], np.column_stack((a, b)), width[kind])
        if width['imd_3t3o'] > 0 and n >= 3:
            total = hz[first] + hz[second]
            for c in range(n):
                use = (first != c) & (second != c) & (hz[first] != hz[c]) & (hz[second] != hz[c])
                src = np.column_stack((first[use], second[use], np.full(int(use.sum()), c)))
                out.near('imd_3t3o', total[use] - hz[c], src, width['imd_3t3o'])
    hits = [dict(kind=KEYS[k], victim=mhz[v], name=names[v], sources=tuple(mhz[i] for i in s),
                 source_names=tuple(names[i] for i in s), offset_khz=off / 1000.)
            for _, k, v, s, off in sorted(out.kept)[:limit]]
    return dict(hits=hits, total=sum(out.counts.values()), counts=out.counts)


def _who(mhz, name):
    return ('%.3f %s' % (mhz, name)).rstrip()


def _offset(khz):
    return '0' if round(khz) == 0 else '%+d' % round(khz)


def report(frequencies, spacing, limit=LISTED):
    """The text for the window, one fact a line (translated line by line)."""
    if len(frequencies) < 2:
        return 'Add at least two frequencies to check them.'
    products = ['%s %d' % (NAMES[k], spacing.get(k)) for k in KEYS[1:] if spacing.get(k)]
    if not products and not spacing.get('ch_ch'):
        return 'All spacings are zero: nothing is checked.'
    got = check(frequencies, spacing, limit)
    lines = ['Checked, kHz: carriers %d, products %s' % (spacing.get('ch_ch') or 0, ', '.join(products) or '-')]
    if not got['total']:
        lines.append('No conflicts at these spacings.')
    else:
        lines.append('Conflicts: %d, closest first' % got['total'])
    for h in got['hits']:
        victim = _who(h['victim'], h['name'])
        src = [_who(f, n) for f, n in zip(h['sources'], h['source_names'])]
        if h['kind'] == 'ch_ch':
            lines.append('%s: %d kHz from %s' % (victim, round(abs(h['offset_khz'])), src[0]))
        elif h['kind'] == 'imd_3t3o':
            lines.append('%s: 3T3O of %s + %s - %s, %s kHz' % (victim, src[0], src[1], src[2],
                                                             _offset(h['offset_khz'])))
        else:
            lines.append('%s: %s of %s and %s, %s kHz' % (victim, NAMES[h['kind']], src[0], src[1],
                                                        _offset(h['offset_khz'])))
    if got['total'] > len(got['hits']):
        lines.append('And %d more.' % (got['total'] - len(got['hits'])))
    lines.append('All listed frequencies are taken as switched on at once.')
    return '\n'.join(lines)
