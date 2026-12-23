"""What a person should check in a scan, as data for the window (redesign
stage 2). No Qt, nothing is changed in the scan.

It is built from what is stored with the scan (points, requested ranges, marks,
cleanup_info), so a scan from the history or a session gets the same answer.
What was not measured is an error; a file without the settings of its scan was
not checked and is never called clean."""
import numpy as np

from wwb_scanner import bands
from wwb_scanner.coordination import DEAF_DB, _arrays, _spans, _step

EDGE_MHZ = 0.05     # the first and last point may be this far inside the range (at least)
IMAGE_MHZ = 0.15    # an image this close to a point changed the scan (half the width of an image)


def requested_ranges(spectrum):
    """[(lo, hi)] MHz the scan was asked to measure; [] when not known."""
    config = getattr(spectrum, 'scan_config', None)
    if config is None:
        return []
    out = bands.parse_ranges(config.get('scan_ranges'))
    return out or bands.parse_ranges([config.get('scan_range') or ()])


def not_measured(freqs, levels, requested=()):
    """[(lo, hi)] MHz without a measured point: inside the requested ranges, or,
    when they are not known, between the first and the last point."""
    f, y, have = _arrays(freqs, levels)
    if not f.size:
        return [tuple(r) for r in requested]
    step = _step(f)
    holes = _spans(f, ~have, step)
    jumps = np.flatnonzero(np.diff(f) > 1.5 * step)
    holes += [(f[i] + step / 2., f[i + 1] - step / 2.) for i in jumps]
    if requested:
        tol = max(2. * step, EDGE_MHZ)
        found = []
        for lo, hi in requested:
            a, b = np.searchsorted(f, lo - tol), np.searchsorted(f, hi + tol, side='right')
            if a == b:
                found.append((lo, hi))
                continue
            if f[a] - lo > tol:
                found.append((lo, f[a] - step / 2.))
            if hi - f[b - 1] > tol:
                found.append((f[b - 1] + step / 2., hi))
            for x, z in holes:
                x2, z2 = max(x, lo), min(z, hi)
                # a sliver at the edge of a range is the grid, not a hole
                at_edge = x2 <= lo or z2 >= hi
                if z2 - x2 > (tol if at_edge else 0.):
                    found.append((x2, z2))
        holes = found
    merged = []
    for lo, hi in sorted((float(a), float(b)) for a, b in holes):
        if merged and lo <= merged[-1][1] + 1e-6:
            merged[-1] = (merged[-1][0], max(merged[-1][1], hi))
        else:
            merged.append((lo, hi))
    return merged


def measured_share(holes, requested):
    """Part (0 .. below 1) of the asked ranges that has points, for a scan with holes. None when
    there are no holes or the asked ranges are not known: it is never worked out from guesses,
    and a scan with holes never reads 100 %."""
    if not holes or not requested:
        return None
    asked = sum(max(0., float(b) - float(a)) for a, b in requested)
    if asked <= 0:
        return None
    lost = 0.
    for a, b in holes:
        for lo, hi in requested:
            lost += max(0., min(float(b), float(hi)) - max(float(a), float(lo)))
    return min(max(0., 1. - lost / asked), 0.999)


def pending(spectrum):
    """[(lo, hi)] MHz a running scan was asked to read and has not read yet."""
    requested = requested_ranges(spectrum)
    if not requested:
        return []
    data = spectrum.sample_data
    return not_measured(data['frequency'], data['dbFS'], requested)


def _marks(spectrum, name):
    return [m for m in getattr(spectrum, name, None) or [] if isinstance(m, dict)]


def _remark(kind, level, spans=(), freqs=(), count=None, db=None, text=''):
    spans = [(float(a), float(b)) for a, b in spans]
    freqs = [float(f) for f in freqs]
    if count is None:
        count = len(freqs) or len(spans)
    return dict(kind=kind, level=level, spans=spans, freqs=freqs, count=int(count), db=db, text=text)


def _in_scan(freqs, f, near):
    return not freqs.size or float(np.abs(freqs - f).min()) <= near


def _remarks_of_marks(spectrum):
    freqs = np.asarray(spectrum.sample_data['frequency'], dtype=np.float64)
    out = []
    bands_ = _marks(spectrum, 'unmeasurable_bands')
    if bands_:
        out.append(_remark('unmeasurable', 'warning', spans=[(m['lo'], m['hi']) for m in bands_]))
    # a receiver without a second reading (Airspy Mini): the clipped tiles stay as measured
    # direct sampling (V3 below 24 MHz): the same mark, a card without advice about the gain
    for kind, direct in (('overload', False), ('overload_direct', True)):
        clipped = [m for m in _marks(spectrum, 'overload_bands') if bool(m.get('direct')) == direct]
        if clipped:
            out.append(_remark(kind, 'warning', spans=[(m['lo'], m['hi']) for m in clipped]))
    loss = _marks(spectrum, 'loss_bands')
    deaf = [m for m in loss if m.get('db', DEAF_DB) >= DEAF_DB]
    weak = [m for m in loss if m.get('db', DEAF_DB) < DEAF_DB]
    if deaf:
        out.append(_remark('deaf', 'warning', spans=[(m['lo'], m['hi']) for m in deaf],
                           db=max(float(m.get('db', DEAF_DB)) for m in deaf)))
    for kind, name, hidden in (('images', 'image_marks', False), ('images_hidden', 'image_marks', True),
                               ('products', 'product_marks', None), ('one_tile', 'overlap_marks', None)):
        # a mark outside the scan (the first tile reaches below its start)
        # is not a thing to check there; an image has a width, a product or a
        # one-tile mark is one point of the grid
        near = IMAGE_MHZ if name == 'image_marks' else _step(freqs)
        found = [m['f'] for m in _marks(spectrum, name)
                 if (hidden is None or bool(m.get('hidden')) == hidden) and _in_scan(freqs, m['f'], near)]
        if found:
            out.append(_remark(kind, 'warning', freqs=found))
    if weak:
        out.append(_remark('weak', 'info', spans=[(m['lo'], m['hi']) for m in weak],
                           db=max(float(m['db']) for m in weak)))
    return out


def _remarks_of_settings(spectrum):
    """What the settings stored with the scan say about all of its points: the warnings of a sample rate that
    scans, but not well (PC check 22.12.2026: in the status line the next message replaced them)."""
    warnings = getattr(getattr(spectrum, 'scan_config', None), 'warnings', None)
    lines = warnings() if warnings is not None else []
    return [_remark('rate', 'warning', text='\n'.join(lines))] if lines else []


def _remarks_of_cleaning(spectrum):
    info = getattr(spectrum, 'cleanup_info', None)
    if not isinstance(info, dict):
        return []
    out = []
    if info.get('floor_skipped'):
        out.append(_remark('floor', 'warning', text=str(info['floor_skipped'])))
    if info.get('own_lines_not_hidden'):
        out.append(_remark('own_not_hidden', 'warning'))
    gains = (info.get('hf') or {}).get('no_calibration')
    if gains:
        out.append(_remark('hf', 'warning', count=len(gains)))
    for text in info.get('model_warnings') or []:
        out.append(_remark('model', 'warning', text=str(text)))
    kept = list(info.get('spurs_kept') or []) + list(info.get('own_lines') or [])
    hidden = len(info.get('spurs_removed') or []) + len(info.get('own_lines_hidden') or [])
    for key in ('comb', 'hf'):
        extra = info.get(key) or {}
        kept += list(extra.get('kept') or [])
        hidden += len(extra.get('hidden') or [])
    # V23.2: own gain per band - bands moved up to the floor of the scan gain
    stitched, missed = [], []
    for b in info.get('bands') or []:
        if not isinstance(b, dict) or not b.get('ranges'):
            continue
        span = (b['ranges'][0][0], b['ranges'][-1][1])
        st = b.get('floor_stitch_db')
        if st is not None and max(abs(st[0]), abs(st[1])) >= 0.05:
            stitched.append((span, max(st, key=abs)))
        elif b.get('floor_not_stitched'):
            missed.append((span, str(b['floor_not_stitched'])))
    if stitched:
        out.append(_remark('stitched', 'info', spans=[s for s, _ in stitched],
                           db=float(max((d for _, d in stitched), key=abs))))
    for span, why in missed:
        out.append(_remark('not_stitched', 'warning', spans=[span], text=why))
    if kept:
        out.append(_remark('kept', 'info', freqs=sorted(item[0] for item in kept)))
    if hidden:
        out.append(_remark('hidden', 'info', count=hidden))
    return out


def summarize(spectrum):
    """dict(state, remarks, ours). state: 'empty' (no points), 'gaps' (parts not
    measured), 'remarks', 'clean', 'imported' (nothing to say, but the file does
    not tell how the scan went). ours: the settings of the scan are known. share: the part of the
    asked ranges that was measured, only for a scan with holes whose asked ranges are known."""
    data = getattr(spectrum, 'sample_data', None)
    if data is None or not getattr(data, 'size', 0):
        return dict(state='empty', remarks=[], ours=False, share=None)
    requested = requested_ranges(spectrum)
    holes = not_measured(data['frequency'], data['dbFS'], requested)
    remarks = [_remark('not_measured', 'error', spans=holes)] if holes else []
    remarks += _remarks_of_settings(spectrum) + _remarks_of_marks(spectrum) + _remarks_of_cleaning(spectrum)
    order = {'error': 0, 'warning': 1, 'info': 2}
    remarks.sort(key=lambda r: order[r['level']])
    levels = set(r['level'] for r in remarks)
    if 'error' in levels:
        state = 'gaps'
    elif 'warning' in levels:
        state = 'remarks'
    else:
        state = 'clean' if requested else 'imported'
    return dict(state=state, remarks=remarks, ours=bool(requested), share=measured_share(holes, requested))
