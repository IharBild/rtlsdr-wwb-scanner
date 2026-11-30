"""V23: what a saved scan says about the receiver it was made with: the keys
``device_key``, ``sample_rate`` (Hz), ``bits`` and ``gain`` (in the unit of
that receiver) in the .npz files of the history and of the export. A file
without them is a scan of an RTL-SDR (all files before V23); its sample rate
and gain are then not known from the file.
"""
import re

import numpy as np

KEYS = ('device_key', 'sample_rate', 'bits', 'gain')
DEFAULT = dict(device_key='rtlsdr', sample_rate=None, bits=8, gain=None)
KEY_RE = re.compile(r'^[A-Za-z0-9_.-]{1,32}$')


def to_arrays(info):
    """The members of an .npz file for ``info``; unknown values are left out."""
    out = {}
    if info.get('device_key'):
        out['device_key'] = np.array([str(info['device_key'])])
    for name, dtype in (('sample_rate', np.float64), ('bits', np.int64), ('gain', np.float64)):
        if info.get(name) is not None:
            out[name] = np.array([info[name]], dtype=dtype)
    return out


def _one(arrays, name, kinds):
    a = arrays.get(name)
    if a is None or np.size(a) != 1:
        return None
    a = np.ravel(a)
    return a[0] if a.dtype.kind in kinds else None


def from_arrays(arrays):
    """The receiver info of the members ``arrays`` of an .npz file; None when
    the file does not name a receiver (or the name is damaged). A damaged
    value is not used."""
    key = _one(arrays, 'device_key', 'U')
    if key is None or not KEY_RE.match(str(key)):
        return None
    from wwb_scanner.receivers.profile import PROFILES
    known = PROFILES.get(str(key))
    rate, bits, gain = (_one(arrays, n, 'fiu') for n in ('sample_rate', 'bits', 'gain'))
    return dict(
        device_key=str(key),
        sample_rate=float(rate) if rate is not None and np.isfinite(rate) and rate > 0 else None,
        bits=int(bits) if bits is not None and 1 <= bits <= 32 else
        (None if known is None else known.bits),
        gain=float(gain) if gain is not None and np.isfinite(gain) else None)
