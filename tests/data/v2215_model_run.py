"""V22.15: runs in a subprocess of test_v2215_models.py - the real driver on a
USB model of one dongle: identification, a scan across 24 MHz and one in the
PMSE band, the calibration folder. Prints one JSON line."""
import json
import logging
import sys

from wwb_scanner import dongles
from wwb_scanner.scanner import main

warnings = []


class Keep(logging.Handler):
    def emit(self, record):
        if record.levelno >= logging.WARNING:
            warnings.append(record.getMessage())


logging.getLogger('wwb_scanner.status').addHandler(Keep())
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
out['active_key'] = dongles.active_key()
out['active_model'] = dongles.active_model()
print('RESULT ' + json.dumps(out))
