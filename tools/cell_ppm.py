"""Frequency error of the receiver (RTL-SDR or Airspy Mini), measured on 4G LTE and 5G NR cells.

    python tools/cell_ppm.py                     measure and save the correction
    python tools/cell_ppm.py --no-save           measure only
    python tools/cell_ppm.py --check             measure with the saved correction on (about 0 expected)
    python tools/cell_ppm.py --carrier lte:796 --carrier nr:773.05
    python tools/cell_ppm.py --dump DIR          keep the samples of every carrier (about 50 MB)
    python tools/cell_ppm.py --clear             forget the saved correction
    python tools/cell_ppm.py --airspy            the same for an Airspy Mini (also with --clear)

Close the scanner program first. The antenna stays connected; near a window helps.
A full run takes under a minute (estimate). See wwb_scanner/scanner/cell_ppm.py.
"""
import argparse
import logging
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def carrier(text):
    """'lte:796' or 'nr:773.05' (MHz of the carrier centre / SS block) -> Candidate."""
    from wwb_scanner.scanner import cell_ppm
    try:
        rat, mhz = text.lower().split(':')
        hz = float(mhz) * 1e6
        if rat not in ('lte', 'nr') or not 24e6 <= hz <= 1766e6:
            raise ValueError
    except ValueError:
        raise argparse.ArgumentTypeError('expected lte:MHz or nr:MHz within 24-1766 MHz, got %r' % text)
    extra = 200e3 if rat == 'lte' else 100e3
    return cell_ppm.Candidate(rat, hz, cell_ppm.MAX_PPM * 1e-6 * hz + extra)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--carrier', action='append', type=carrier, help='measure only these carriers')
    ap.add_argument('--gain', type=float, help='gain: dB, with --airspy the index 0-21 (default: the tested one)')
    ap.add_argument('--airspy', action='store_true', help='the Airspy Mini instead of the RTL-SDR')
    ap.add_argument('--serial', help='serial number of the dongle')
    ap.add_argument('--no-save', action='store_true')
    ap.add_argument('--check', action='store_true',
                    help='measure with the saved correction on: about 0 ppm expected, nothing saved')
    ap.add_argument('--clear', action='store_true', help='forget the saved correction of the receiver')
    ap.add_argument('--dump', metavar='DIR', help='write the samples of every carrier to DIR/cell_captures.npz')
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format='%(message)s')
    logging.getLogger('wwb_scanner.scanner.cell_ppm').setLevel(logging.INFO)

    from wwb_scanner.scanner import cell_ppm, config
    from wwb_scanner.scanner.main import Scanner

    conf = config.ScanConfig.for_profile(cell_ppm.AIRSPY) if args.airspy else config.ScanConfig()
    conf.device.serial_number = args.serial
    if args.gain is not None:
        conf.device.gain = args.gain
    if args.clear:
        # the folder of the dongle is known once it has been opened (serial number and model)
        wrapper = Scanner(config=conf, history=None).sdr_wrapper
        try:
            if wrapper.open_sdr() is None:
                print('No dongle: nothing was removed.')
                return 1
            print('Saved correction removed.' if cell_ppm.clear() else 'There is no saved correction.')
        finally:
            wrapper.close_sdr()
        return 0

    captures = {}

    def keep(cand, iq):
        both = np.stack((iq.real, iq.imag), axis=1)
        if args.airspy:     # 12 bit converter: int16, full scale 32767
            both = np.clip(np.round(both * 32767), -32768, 32767).astype(np.int16)
        else:               # 8 bit I/Q, what the dongle delivers
            both = np.clip(np.round((both + 1) * 127.5), 0, 255).astype(np.uint8)
        captures['%s_%.3f' % (cand.rat, cand.tune_hz / 1e6)] = both

    result = cell_ppm.run(conf, candidates=tuple(args.carrier or cell_ppm.CANDIDATES),
                          store=not args.no_save, on_progress=print, on_capture=keep if args.dump else None,
                          check=args.check)
    print()
    for c in result.cells:
        print('  %-3s %8.3f MHz  PCI %4d  %+8.3f ppm (+-%.3f)  SSS %.2f  PSS z %.0f'
              % (c.rat.upper(), c.mhz, c.pci, c.ppm, c.stderr_ppm, c.sss_score, c.pss_z))
    if result.status == 'ok' and args.no_save and not args.check:
        print('Frequency error %+.2f ppm from %d cells, correction %+.2f ppm. --no-save: nothing was written.'
              % (result.ppm, len(result.cells), result.correction))
    else:
        print(result.text)
        if result.status == 'ok' and not args.check:
            print('File: %s' % cell_ppm.file_path())
    if args.dump and captures:
        os.makedirs(args.dump, exist_ok=True)
        path = os.path.join(args.dump, 'cell_captures.npz')
        np.savez(path, **captures)
        print('Samples: %s' % path)
    if args.check:
        return 0 if result.status in ('ok', 'one') and abs(result.ppm) <= cell_ppm.MAX_SPREAD_PPM else 1
    return 0 if result.status in ('ok', 'one') else 1


if __name__ == '__main__':
    sys.exit(main())
