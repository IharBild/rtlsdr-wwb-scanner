# -*- coding: utf-8 -*-
"""The scanner window with another number of USB buffers thrown away after a
retune of the Airspy Mini, for comparing scans on the hardware.

    python airspy_settle_run.py 9       9 buffers instead of the 3 of the program

Nothing is written or installed: the number is changed in this process only.
Start the program the usual way and it is 3 again. The RTL-SDR is not touched.
"""
import sys

BUFFER = 65536          # IQ samples in one buffer of libairspy
MAX_BUFFERS = 64


def main(argv=None, run=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        buffers = int(argv[0]) if len(argv) == 1 else 0
    except ValueError:
        buffers = 0
    if not 1 <= buffers <= MAX_BUFFERS:
        sys.exit('usage: airspy_settle_run.py N   (N = buffers to throw away, 1..%d)' % MAX_BUFFERS)
    from wwb_scanner.receivers.profile import AIRSPY_MINI
    object.__setattr__(AIRSPY_MINI, 'settle_samples', buffers * BUFFER)
    print('Airspy Mini: %d buffer(s) = %d samples are thrown away after a retune '
          '(the program: 3)' % (buffers, buffers * BUFFER), flush=True)
    if run is None:
        from wwb_scanner.ui.launch import run
    sys.argv = sys.argv[:1]
    return run()


if __name__ == '__main__':
    sys.exit(main())
