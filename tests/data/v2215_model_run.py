"""V22.15: runs in a subprocess of test_v2215_models.py - the real driver on a
USB model of one dongle: identification, a scan across 24 MHz and one in the
PMSE band, the calibration folder, the frequency the driver programs into the tuner.
Prints one JSON line."""
import ctypes
import json
import logging

from wwb_scanner import dongles
from wwb_scanner.scanner import main

warnings = []


class Keep(logging.Handler):
    def emit(self, record):
        if record.levelno >= logging.WARNING:
            warnings.append(record.getMessage())


logging.getLogger('wwb_scanner.status').addHandler(Keep())


def tuned_step_error(f1=474100000, f2=650300000):
    """Hz between the step of the tuner's oscillator, read from the register file of the model,
    and the step asked for (both frequencies go through the tuner on every dongle)."""
    lib = ctypes.CDLL('librtlsdr.so')            # the one the scans used
    regs = (ctypes.c_uint8 * 32).in_dll(lib, 'mock_tregs')
    dev = ctypes.c_void_p()
    assert lib.rtlsdr_open(ctypes.byref(dev), 0) == 0
    rtl_xtal, xtal = ctypes.c_uint32(), ctypes.c_uint32()    # tuner crystal: 16 MHz on a plain R828D
    assert lib.rtlsdr_get_xtal_freq(dev, ctypes.byref(rtl_xtal), ctypes.byref(xtal)) == 0

    def lo(f):
        assert lib.rtlsdr_set_center_freq(dev, ctypes.c_uint32(f)) == 0
        nint = 4 * (regs[0x14] & 0x3f) + (regs[0x14] >> 6) + 13
        sdm = (regs[0x16] << 8) | regs[0x15]
        return 2.0 * xtal.value * (nint + sdm / 65536.0) / (1 << (((regs[0x10] >> 5) & 7) + 1))
    try:
        return abs((lo(f2) - lo(f1)) - (f2 - f1))
    finally:
        lib.rtlsdr_close(dev)


out = {}
for name, rng in (('hf', [20., 30.]), ('pmse', [470., 480.])):
    del warnings[:]
    sc = main.Scanner(config={'scan_range': rng}, history=None)
    sc.run_scan()
    coll = sc.sample_collection
    info = sc.spectrum.cleanup_info or {}
    f = sc.spectrum.sample_data['frequency']
    out[name] = dict(tiles=len(coll.sample_sets), missing=len(coll.missing_tiles),
                     lo=float(f.min()), hi=float(f.max()),
                     model=info.get('dongle_model'), warnings=list(warnings))
out['tune_error_hz'] = tuned_step_error()
out['active_key'] = dongles.active_key()
out['active_model'] = dongles.active_model()
print('RESULT ' + json.dumps(out))
