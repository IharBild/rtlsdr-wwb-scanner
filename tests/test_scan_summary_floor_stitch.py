"""V23.2: the summary of a scan names the bands whose floor was stitched to the
scan gain (their levels read higher) and warns when it could not be done."""
import numpy as np

from wwb_scanner import scan_summary
from wwb_scanner.scan_objects.samplearray import SampleArray
from wwb_scanner.scan_objects.spectrum import Spectrum
from wwb_scanner.scanner.config import ScanConfig


def _scan(bands):
    sp = Spectrum()
    f = np.arange(470 * 40, 490 * 40 + 1) / 40.
    sp.sample_data = SampleArray.create(frequency=f, dbFS=np.full(f.size, -100.))
    sp.scan_config = ScanConfig(scan_range=[470., 490.])
    sp.cleanup_info = {'bands': bands}
    return sp


def test_a_stitched_band_is_named_with_its_shift():
    s = scan_summary.summarize(_scan([
        {'ranges': [[470., 480.]], 'gain': 33.8, 'floor_stitch_db': [0., 0.]},
        {'ranges': [[480., 490.]], 'gain': 42.1, 'floor_stitch_db': [5.8, 6.2]}]))
    st = [r for r in s['remarks'] if r['kind'] == 'stitched']
    assert len(st) == 1 and st[0]['level'] == 'info'
    assert st[0]['spans'] == [(480., 490.)] and st[0]['db'] == 6.2
    assert s['state'] == 'clean'                    # information, not a fault


def test_a_band_that_could_not_be_stitched_is_a_warning():
    why = 'no floor calibration for gain 33.8 dB (no calibration for gain 33.8)'
    s = scan_summary.summarize(_scan([
        {'ranges': [[480., 490.]], 'gain': 42.1, 'floor_stitch_db': None, 'floor_not_stitched': why}]))
    ns = [r for r in s['remarks'] if r['kind'] == 'not_stitched']
    assert len(ns) == 1 and ns[0]['level'] == 'warning'
    assert ns[0]['spans'] == [(480., 490.)] and ns[0]['text'] == why
    assert s['state'] == 'remarks'
