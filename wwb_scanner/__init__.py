# 21.12.2026: before anything imports numpy. The program never calls BLAS, but numpy's OpenBLAS starts a thread
# per logical CPU at import and reserves 32 MB for each (owner's PC, 12 CPUs: 370 MB of Private Bytes for a bare
# ``import numpy``, 16 MB with one thread). A value the user sets himself stays.
__import__('os').environ.setdefault('OPENBLAS_NUM_THREADS', '1')

# V21.3: on Windows with Python 3.8+ let pyrtlsdr find rtlsdr.dll in the
# Scripts folder of this Python (virtual environment); V23: on Linux and
# macOS our built librtlsdr, when installed; see dllpath.py
try:
    from wwb_scanner import dllpath as _dllpath
    _dllpath.prepare()
except Exception:      # never stop the program here
    pass


def __getattr__(name):
    """V22.9 (external audit P3-20): ``wwb_scanner.__version__``, the version
    of the installed package (setup.cfg), read when asked for."""
    if name == '__version__':
        try:
            from importlib import metadata
            return metadata.version('rtlsdr-wwb-scanner')
        except Exception:
            return 'unknown'
    raise AttributeError('module %r has no attribute %r' % (__name__, name))
