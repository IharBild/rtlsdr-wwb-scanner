"""16.12.2026: an Airspy scan with 4 overloaded tiles got the verdict "Scan done, no remarks". A receiver
without a second reading named its clipped tiles in the status line only; nothing was stored with the scan,
and the verdict is made from what is stored. Simulator only, not an Airspy (TODO-HW)."""
import numpy as np
import pytest

import sim
from profile_scan import STRONG_HZ, home_fixture, make, scan
from wwb_scanner import scan_summary, service
from wwb_scanner.scan_objects.samplearray import SampleArray
from wwb_scanner.scan_objects.spectrum import Spectrum
from wwb_scanner.utils import dbstore

__all__ = ['home_fixture']


def overloaded(monkeypatch):
    sc, _ = scan(monkeypatch, make('airspy_mini'), sim.Air(noise=0.01).tone(STRONG_HZ, 1.5))
    assert 'kept as measured' in sc.sample_collection.overload_note
    return sc


@pytest.mark.usefixtures('home')
def test_a_scan_with_clipped_tiles_is_not_called_clean(monkeypatch):
    sc = overloaded(monkeypatch)
    out = scan_summary.summarize(sc.spectrum)
    assert out['state'] in ('remarks', 'gaps')
    found = [r for r in out['remarks'] if r['kind'] == 'overload']
    assert len(found) == 1 and found[0]['level'] == 'warning'
    spans = [(lo, hi) for lo, hi, _ in sc.sample_collection.overload]
    assert found[0]['spans'] == spans
    assert any(lo <= STRONG_HZ / 1e6 <= hi for lo, hi in spans)


@pytest.mark.usefixtures('home')
def test_a_quiet_scan_has_no_such_remark(monkeypatch):
    sc, _ = scan(monkeypatch, make('airspy_mini'), sim.Air(noise=0.01))
    assert not [r for r in scan_summary.summarize(sc.spectrum)['remarks'] if r['kind'] == 'overload']


def test_the_mark_is_kept_in_the_history_and_over_passes():
    one = Spectrum()
    one.overload_bands = [{'lo': 787.8, 'hi': 800.0, 'clip': 0.02}]
    marks = dbstore.scan_marks(one)
    assert marks['overload_bands'] == one.overload_bands
    assert Spectrum(marks=marks).overload_bands == one.overload_bands
    view = Spectrum()
    service.merge_marks(view, [one, Spectrum()])
    assert view.overload_bands == one.overload_bands


def test_unmeasured_clip_share_is_not_needed():
    sp = Spectrum()
    sp.sample_data = SampleArray.create(frequency=np.array([790.0]), dbFS=np.array([-90.]))
    sp.overload_bands = [{'lo': 787.8, 'hi': 800.0}]
    out = scan_summary.summarize(sp)
    assert [r['spans'] for r in out['remarks'] if r['kind'] == 'overload'] == [[(787.8, 800.0)]]
    assert out['state'] == 'remarks'
