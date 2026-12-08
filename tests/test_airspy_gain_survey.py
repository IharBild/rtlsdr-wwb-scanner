"""tools/airspy_gain_survey.py: every tile at every gain index, up and down.
The numbers it records feed the gain steps and the gain profile of the Airspy."""
import json
import os
import sys

import numpy as np

import sim
from fake_airspy import FakeAirspyLib

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
import airspy_gain_survey as S                                      # noqa: E402

from wwb_scanner.receivers.airspy import AirspyReceiver             # noqa: E402


def test_the_tiles_cover_the_range():
    t = S.tiles(24., 1700., 8.)
    assert t[0] == 26. and t[-1] <= 1698. and np.allclose(np.diff(t), 8.) and len(t) == 210


def test_a_survey_reads_every_index_up_and_down(tmp_path):
    lib = FakeAirspyLib(air=sim.Air(noise=0.002).tone(100.5e6, 0.05))
    rx = AirspyReceiver(lib=lib)
    out = S.survey(rx, 'antenna', str(tmp_path), lo=96., hi=112., step=8., samples=8192)
    rx.close()
    d = np.load(out)
    n = 2 * 2 * 22                                  # tiles x passes x indices
    for key in ('tile_mhz', 'gain', 'down', 'power_db', 'peak', 'clip_share'):
        assert d[key].shape == (n,), key
    assert d['psd_db'].shape[0] == n and d['psd_db'].shape[1] == d['offset_mhz'].size
    assert sorted(set(d['gain'].tolist())) == list(range(22))
    assert list(d['gain'][:22]) == list(range(22)) and list(d['gain'][22:44]) == list(range(21, -1, -1))
    assert np.all(np.abs(d['offset_mhz']) <= S.KEEP_MHZ)
    meta = json.loads(str(d['meta']))
    assert meta['mode'] == 'antenna' and meta['finished'] and meta['gain_mode'] == 'sensitivity'
    assert ('airspy_set_rf_bias', 1) not in lib.calls
