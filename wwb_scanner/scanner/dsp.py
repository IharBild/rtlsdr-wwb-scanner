"""V23 stage 8b: the processing engine of a tile, chosen by name.

An engine turns the samples of a receiver into complex numbers, measures the
share of clipped samples and computes the Welch PSD. ``reference`` is the
code the program always used, unchanged; it is the default and the one every
other engine is compared with (tests/test_dsp_*.py). The setting is
``processing.backend``; sample_processing calls an engine only through
``backend_of``.
"""
import numpy as np

from wwb_scanner.scanner import psd as _psd

DEFAULT = 'reference'
MAX_THREADS = 32


class UnknownBackend(ValueError):
    """The settings name an engine the program does not have."""


class ReferenceBackend(object):
    name = 'reference'

    def __init__(self, threads=1):
        pass                            # one batched FFT: no threads of its own

    def iq_to_complex(self, iq):
        return np.asarray(iq, dtype=np.complex128)

    def clip_ratio(self, *args):
        """(iq) or (iq, level), as sample_processing.clip_ratio."""
        from wwb_scanner.scanner import sample_processing as sp     # it imports this module
        return sp.clip_ratio(*args)

    def welch(self, x, fs, window, nperseg=None):
        return _psd.welch(x, fs, window, nperseg)


BACKENDS = {'reference': ReferenceBackend}
_made = {}      # (name, threads): one engine for every scan of the process


def get_backend(name=None, threads=None):
    """The engine ``name`` (None: ``reference``)."""
    name = DEFAULT if name is None else name
    cls = BACKENDS.get(name) if isinstance(name, str) else None
    if cls is None:
        raise UnknownBackend('Unknown processing backend %r (known: %s).'
                             % (name, ', '.join(sorted(BACKENDS))))
    key = (name, int(threads or 1))
    engine = _made.get(key)
    if engine is None:
        engine = _made[key] = cls(threads=key[1])
    return engine


def backend_of(scanner):
    """The engine of the settings of a scanner; the default without settings."""
    conf = getattr(getattr(scanner, 'config', None), 'processing', None)
    if conf is None:
        return get_backend()
    return get_backend(conf.get('backend'), conf.get('dsp_threads'))
