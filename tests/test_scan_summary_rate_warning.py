"""PC check, 22.12.2026 (V4 at 2.56 MS/s): the warnings about the sample rate went to the status line only and the
next message of the same scan replaced them, so nobody could read them. They are a card of "To check" now, made
from the settings stored with the scan (a scan from the history gets the same card)."""
import os

import pytest

from test_scan_summary_remarks import grid, make
from test_v2215_window import _child, _WINDOW
from wwb_scanner import scan_summary
from wwb_scanner.scanner.config import ScanConfig
from wwb_scanner.ui.pyside import i18n


def summary_at(rate, **config):
    sp = make(grid(470, 480))
    sp.scan_config = ScanConfig(scan_range=[470., 480.], sampling=dict(sample_rate=rate), **config)
    return scan_summary.summarize(sp)


def rate_cards(summary):
    return [r for r in summary['remarks'] if r['kind'] == 'rate']


def test_a_rate_off_the_tested_one_is_a_card_with_both_reasons():
    out = summary_at(2.56e6)
    card, = rate_cards(out)
    assert card['level'] == 'warning' and out['state'] == 'remarks'
    lines = card['text'].split('\n')
    assert len(lines) == 2
    assert '1.4 dB lower' in lines[0]
    assert '25.098 kHz apart' in lines[1] and '2.55 MS/s' in lines[1]


@pytest.mark.parametrize('rate', [2.4e6, 2.05e6])
def test_a_rate_without_a_warning_has_no_card(rate):
    out = summary_at(rate)
    assert not rate_cards(out) and out['state'] == 'clean'


def test_the_card_is_about_the_rtl_sdr_only():
    assert not rate_cards(summary_at(3e6, device=dict(profile='airspy_mini')))


@pytest.mark.parametrize('code', ['rus', 'pol', 'ukr', 'bel'])
@pytest.mark.parametrize('rate', [2.56e6, 3.2e6])
def test_every_line_of_the_card_is_translated(code, rate):
    card, = rate_cards(summary_at(rate))
    for line in card['text'].split('\n'):
        got = i18n.translate_message(line, code)
        assert got != line and '%' not in got.replace('% ', ''), (line, got)


_CARD = _WINDOW + r'''
sys.path.insert(0, TESTS_DIR)
import sim
from wwb_scanner.scanner import sdrwrapper
from wwb_scanner.ui.pyside import scanner as ui
sdrwrapper.RtlSdr = lambda **kw: sim.FakeRtlSdr(air=sim.Air(noise=0.01), read_delay=0.01)
from wwb_scanner import scan_dll
scan_dll._cache['lib'] = None    # the simulator's handle must not reach librtlsdr
ui.ScannerInterface.start_problem = lambda self: ''
controls = [o for o in win.findChildren(QtCore.QObject)
            if o.metaObject().indexOfProperty('rangeCount') >= 0
            and o.metaObject().indexOfSignal('openBands()') >= 0][0]
def ev(obj, code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(obj), obj, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value
def drawn(name):
    # items of a Repeater are children of the drawn tree, not of the objects
    return [i for i in below(win.contentItem()) if i.objectName() == name]
ev(controls, "device_config.sampleRate = 2560")
ev(controls, "config.scanRanges = ''; config.startFreq = 600.0; config.endFreq = 606.0")
pump(0.3)
ev(controls, 'toggleScan()')
for _ in range(600):
    pump(0.1)
    if drawn('remarkCard_rate') and not js('hasRunningScan()'):
        break
pump(1.0)
card, = drawn('remarkCard_rate')
texts = [i.property('text') for i in below(card) if i.property('text')]
assert 'Sample rate' in texts, texts
assert any('25.098 kHz apart' in t for t in texts), texts
button, = drawn('remarkDevice_rate')
assert button.property('visible')
print('child ok', flush=True)
'''.replace('TESTS_DIR', repr(os.path.dirname(os.path.abspath(__file__))))


def test_the_card_is_shown_after_a_scan(tmpdir):
    _child(_CARD, tmpdir)
