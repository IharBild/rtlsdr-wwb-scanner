"""V23 stage 8b: the processing engine of a tile, chosen by name.

An engine turns the samples of a receiver into complex numbers, measures the
share of clipped samples and computes the Welch PSD. ``reference`` is the
code the program always used, unchanged; it is the default and the one every
other engine is compared with (tests/test_dsp_*.py). The setting is
``processing.backend``; sample_processing calls an engine only through
``backend_of``.
"""
import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from numpy.lib.stride_tricks import as_strided

from wwb_scanner.scanner import psd as _psd

DEFAULT = 'reference'
MAX_THREADS = 32
# np.fft takes ``out`` and keeps single precision from NumPy 2.0 on
NUMPY_2 = int(np.__version__.split('.')[0]) >= 2
# FFT data of one block of segments. Fixed: the blocks, and with them every
# sum, are the same whatever the number of threads.
BLOCK_BYTES = 256 << 10
PSD_MAX_BYTES = _psd.welch.__defaults__[-1]     # the block size of psd.welch


def block_segments(nperseg, dtype):
    """Segments of one block of the engines opt64 and f32."""
    return max(1, BLOCK_BYTES // (int(nperseg) * np.dtype(dtype).itemsize))


class UnknownBackend(ValueError):
    """The settings name an engine the program does not have."""


class ReferenceBackend(object):
    name = 'reference'
    sample_dtype = np.complex128    # asked from a receiver that has the choice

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


class _BlockBackend(ReferenceBackend):
    """The Welch PSD of psd.welch computed block by block in buffers that are
    kept: window, FFT and square in place. With ``threads`` > 1 blocks are
    transformed side by side; their sums are added in the order of the segments."""
    cdtype = rdtype = None

    def __init__(self, threads=1):
        self.threads = int(threads)
        self._local = threading.local()     # buffers of one calling or pool thread
        self._pool = None
        self._pool_lock = threading.Lock()

    def _buffers(self, rows, n):
        have = getattr(self._local, 'buffers', None)
        if have is None or have[0].shape[1] != n or have[0].shape[0] < rows:
            self._local.buffers = have = None       # free the old ones first
            have = (np.empty((rows, n), self.cdtype),
                    np.empty((rows, n), self.cdtype) if NUMPY_2 else None)
            self._local.buffers = have
        return have

    def _executor(self):
        with self._pool_lock:
            if self._pool is None:
                self._pool = ThreadPoolExecutor(self.threads, thread_name_prefix='wwb-dsp')
            return self._pool

    def _slots(self, rows, n):
        """Power buffers of the calling thread: one per block of a wave, the
        first row for the sum so far."""
        have = getattr(self._local, 'slots', None)
        if have is None or have[0].shape[1] != n or have[0].shape[0] < rows + 1:
            self._local.slots = have = None
            have = [np.empty((rows + 1, n), np.float64) for _ in range(self.threads)]
            self._local.slots = have
        return have

    def welch(self, x, fs, window, nperseg=None):
        win = np.asarray(window)
        n = int(nperseg if nperseg is not None else win.size)
        x = np.asarray(x)
        if win.size != n or x.size < n or not np.iscomplexobj(x):
            return _psd.welch(x, fs, window, nperseg)    # its errors, and real input
        x = np.ascontiguousarray(x, dtype=self.cdtype).ravel()
        step = n - n // 2
        nseg = (x.size - n // 2) // step
        item = x.strides[0]
        segs = as_strided(x, shape=(nseg, n), strides=(item * step, item), writeable=False)
        win = win.astype(np.float64, copy=False)
        taper = win.astype(self.rdtype, copy=False)
        block = block_segments(n, self.cdtype)
        rows = min(block, nseg)
        slots = self._slots(rows, n)
        # psd.welch adds its own blocks of segments one after the other
        group = max(1, PSD_MAX_BYTES // (n * 16))

        def power(job):
            """|FFT|^2 of the segments a..b into slot[1:]."""
            a, b, slot = job
            m = b - a
            data, spec = self._buffers(rows, n)
            np.multiply(segs[a:b], taper, out=data[:m])
            if spec is None:
                spec = np.fft.fft(data[:m], axis=1)
            else:
                spec = np.fft.fft(data[:m], axis=1, out=spec[:m])
            parts = spec.view(spec.real.dtype).reshape(m, n, 2)
            np.square(parts, out=parts)
            np.add(parts[:, :, 0], parts[:, :, 1], out=slot[1:m + 1], dtype=np.float64)

        acc = np.zeros(n, np.float64)
        for start in range(0, nseg, group):
            end = min(start + group, nseg)
            running = None
            cuts = list(range(start, end, block))
            for w in range(0, len(cuts), self.threads):
                jobs = [(a, min(a + block, end), slot)
                        for a, slot in zip(cuts[w:w + self.threads], slots)]
                if len(jobs) > 1:
                    list(self._executor().map(power, jobs))
                else:
                    power(jobs[0])
                # the rows are added one after the other, in the order of the
                # segments: the same sum whatever the blocks and the threads
                for a, b, slot in jobs:
                    first = 1
                    if running is not None:
                        slot[0] = running
                        first = 0
                    running = slot[first:b - a + 1].sum(axis=0)
            acc += running
        scale = 1. / (fs * float((win * win).sum()))
        return _psd.welch_freqs(n, fs), acc * (scale / nseg)


class Opt64Backend(_BlockBackend):
    """Double precision: the math of ``reference`` in the same order of the
    sums; bit for bit the same (tests/test_dsp_equivalence.py)."""
    name = 'opt64'
    cdtype, rdtype = np.complex128, np.float64


class F32Backend(_BlockBackend):
    """Samples, window and FFT in single precision, the sums in double (every
    bin within 0.01 dB of ``reference``). NumPy 2.0 or newer."""
    name = 'f32'
    cdtype, rdtype = np.complex64, np.float32
    sample_dtype = np.complex64

    def __init__(self, threads=1):
        if not NUMPY_2:
            raise UnknownBackend('The processing backend f32 needs NumPy 2.0 or newer (this is '
                                 '%s).' % np.__version__)
        _BlockBackend.__init__(self, threads)

    def iq_to_complex(self, iq):
        return np.asarray(iq, dtype=np.complex64)


BACKENDS = {c.name: c for c in (ReferenceBackend, Opt64Backend, F32Backend)}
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
