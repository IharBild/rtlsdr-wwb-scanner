"""Below 24 MHz an R820T dongle (RTL-SDR V3 and the like) is read in direct sampling: the tuner and its gain are
not in the signal path. A second reading "with less gain" reads the same signal, and scaling it back by the gain
step raised the levels (simulator, tone at 5 MHz: up to 13 dB). Simulator only, not a V3 dongle (TODO-HW)."""
import logging
import os

import numpy as np
import pytest

import sim
from test_v2215_window import _child, _WINDOW
from wwb_scanner import models, scan_dll, scan_summary
from wwb_scanner.ui.pyside import i18n

GAIN = 33.8
DIRECT_HZ = 24e6


def identify_as(monkeypatch, tuner, maker, product):
    monkeypatch.setattr(scan_dll, 'identify', lambda sdr: models.classify(tuner, maker, product))


@pytest.fixture
def v3(monkeypatch):
    """A V3: named as one, and the gain of the simulator does nothing below 24 MHz."""
    identify_as(monkeypatch, models.TUNER_R820T, 'Realtek', 'RTL2838UHIDIR')
    reads = []                                  # (tile centre Hz, gain) of every reading
    signal = sim.FakeRtlSdr._signal

    def direct(self, fc, n):
        reads.append((fc, self.gain))
        keep = self.gain_affects
        self.gain_affects = keep and fc >= DIRECT_HZ
        try:
            return signal(self, fc, n)
        finally:
            self.gain_affects = keep
    monkeypatch.setattr(sim.FakeRtlSdr, '_signal', direct)
    return reads


def scan(monkeypatch, tmpdir, start, end, air, **cfg):
    sc, _, _ = sim.run_scan(monkeypatch, tmpdir, start, end,
                            sdr_kwargs={'air': air, 'gain_affects': True}, **cfg)
    return sc


def direct_gains(reads):
    return sorted({g for fc, g in reads if fc < DIRECT_HZ})


def level(sc, lo, hi, how=np.max):
    f, y = sim.spectrum_arrays(sc)
    return float(how(y[(f > lo) & (f < hi)]))


@pytest.mark.parametrize('amp', [1.1, 1.5])
def test_a_clipped_tile_keeps_the_levels_it_was_read_with(monkeypatch, tmpdir, v3, amp):
    def air():
        return sim.Air(noise=0.01).tone(5e6, amp)
    plain = scan(monkeypatch, tmpdir.mkdir('plain'), 3.0, 8.0, air())
    auto = scan(monkeypatch, tmpdir.mkdir('auto'), 3.0, 8.0, air(), auto_gain=True)
    assert level(auto, 4.97, 5.03) == pytest.approx(level(plain, 4.97, 5.03), abs=0.5)
    for lo, hi in ((3.8, 4.2), (7.0, 8.0)):
        assert level(auto, lo, hi, np.median) == pytest.approx(level(plain, lo, hi, np.median), abs=0.5)


def test_nothing_is_read_with_less_gain(monkeypatch, tmpdir, v3):
    scan(monkeypatch, tmpdir, 3.0, 8.0, sim.Air(noise=0.01).tone(5e6, 1.5), auto_gain=True)
    assert v3 and direct_gains(v3) == [GAIN]


def test_the_clipped_tiles_are_marked_without_advice_about_the_gain(monkeypatch, tmpdir, v3, caplog):
    caplog.set_level(logging.INFO)
    sc = scan(monkeypatch, tmpdir, 3.0, 8.0, sim.Air(noise=0.01).tone(5e6, 1.5), auto_gain=True)
    note = sc.sample_collection.overload_note
    assert 'direct sampling' in note
    assert sc.sample_collection.overload_warn
    said = note + ' '.join(r.getMessage() for r in caplog.records)
    for wrong in ('lower the gain', 'Unplug', 'NOT VALID', 'less gain'):
        assert wrong not in said, wrong
    marks = sc.spectrum.overload_bands
    assert any(m['lo'] <= 5.0 <= m['hi'] and m['direct'] for m in marks)
    remarks = scan_summary.summarize(sc.spectrum)['remarks']
    assert [r['level'] for r in remarks if r['kind'] == 'overload_direct'] == ['warning']
    assert not [r for r in remarks if r['kind'] in ('overload', 'unmeasurable')]


def test_the_status_line_is_translated(monkeypatch, tmpdir, v3):
    sc = scan(monkeypatch, tmpdir, 3.0, 8.0, sim.Air(noise=0.01).tone(5e6, 1.5), auto_gain=True)
    note = sc.sample_collection.overload_note
    for code in ('rus', 'pol', 'ukr', 'bel'):
        assert 'direct sampling' not in i18n.translate_message(note, code), code


def test_a_strong_carrier_above_24_mhz_lowers_no_gain_below(monkeypatch, tmpdir, v3):
    scan(monkeypatch, tmpdir, 22.0, 27.0, sim.Air(noise=0.01).tone(24.6e6, 1.5), auto_gain=True)
    assert direct_gains(v3) == [GAIN]
    assert [g for fc, g in v3 if fc >= DIRECT_HZ and g < GAIN]        # above 24 MHz the gain still works


def test_peaks_are_not_checked_with_less_gain(monkeypatch, tmpdir, v3):
    air = sim.Air(noise=0.01).tone(10.0e6, 0.3).tone(10.4e6, 0.3).tone(10.8e6, 0.02)
    scan(monkeypatch, tmpdir, 8.0, 13.0, air, verify_peaks=True)
    assert direct_gains(v3) == [GAIN]


def test_a_band_in_direct_sampling_gets_no_own_gain(monkeypatch, tmpdir, v3):
    scan(monkeypatch, tmpdir, 3.0, 8.0, sim.Air(noise=0.01), band_gain=True)
    assert direct_gains(v3) == [GAIN]


@pytest.mark.parametrize('tuner, maker, product', [(models.TUNER_R828D, 'RTLSDRBlog', 'Blog V4'),
                                                   (models.TUNER_R820T, 'RTLSDRBlog', 'Blog V4L')])
def test_a_v4_still_reads_a_clipped_tile_again(monkeypatch, tmpdir, tuner, maker, product):
    identify_as(monkeypatch, tuner, maker, product)
    _, sdr, _ = sim.run_scan(monkeypatch, tmpdir, 3.0, 8.0, auto_gain=True,
                             sdr_kwargs={'air': sim.Air(noise=0.01).tone(5e6, 1.5), 'gain_affects': True})
    assert min(sdr.read_gains) < GAIN


_CARD = _WINDOW + r'''
sys.path.insert(0, TESTS_DIR)
import sim
from test_v2215_window import _child, _WINDOW
from wwb_scanner import models, scan_dll
from wwb_scanner.scanner import sdrwrapper
from wwb_scanner.ui.pyside import scanner as ui
sdrwrapper.RtlSdr = lambda **kw: sim.FakeRtlSdr(air=sim.Air(noise=0.01).tone(5e6, 1.5), read_delay=0.01)
scan_dll._cache['lib'] = None    # the simulator's handle must not reach librtlsdr
scan_dll.identify = lambda sdr: models.classify(models.TUNER_R820T, 'Realtek', 'RTL2838UHIDIR')
ui.ScannerInterface.start_problem = lambda self: ''
controls = [o for o in win.findChildren(QtCore.QObject)
            if o.metaObject().indexOfProperty('rangeCount') >= 0
            and o.metaObject().indexOfSignal('openBands()') >= 0][0]
def ev(obj, code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(obj), obj, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value
def below(item):
    for child in item.childItems():
        yield child
        yield from below(child)
def drawn(name):
    return [i for i in below(win.contentItem()) if i.objectName() == name]
ev(controls, "config.scanRanges = ''; config.startFreq = 3.0; config.endFreq = 8.0")
pump(0.3)
ev(controls, 'toggleScan()')
for _ in range(900):
    pump(0.1)
    if drawn('remarkCard_overload_direct') and not js('hasRunningScan()'):
        break
pump(1.0)
card, = drawn('remarkCard_overload_direct')
texts = [i.property('text') for i in below(card) if i.property('text')]
assert any('direct sampling' in t and '%' not in t for t in texts), texts
assert not [b for b in drawn('remarkGain_overload_direct') if b.property('visible')]
assert not drawn('remarkCard_overload') and not drawn('remarkCard_unmeasurable')
if os.environ.get('SHOT'):
    win.grabWindow().save(os.environ['SHOT'])
print('child ok', flush=True)
'''.replace('TESTS_DIR', repr(os.path.dirname(os.path.abspath(__file__))))


def test_the_window_shows_the_card_without_a_gain_button(tmpdir):
    _child(_CARD, tmpdir)
