"""V23.1: "Reset to tested values" in Scan settings.

Owner's request (02.12.2026): a button that puts Samples Per Sweep, Sweeps Per
Scan, Sweep Overlap Ratio, the window type and Window Size back to the values
the program was tested with (scanner/config.py TESTED), so a user who has tried
other values can always come back. The button changes the fields of the dialog;
OK keeps them, Cancel drops them (like every other field)."""
from tests.test_v2215_window import _WINDOW, _child

_RESET = _WINDOW + r'''
from wwb_scanner.scanner import config as cfgmod
T = cfgmod.TESTED
dlg = named('scanControlsDialog')[0]

def d(code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(dlg), dlg, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value.toVariant() if hasattr(value, 'toVariant') else value

d('open()')
pump(0.5)
d('samplesPerSweep = 4096; sweepsPerScan = 7; sweepOverlapRatio = 0.5; windowSize = 192; windowType = "flattop"')
pump(0.2)
assert d('sweepsPerScan') == 7 and d('windowSize') == 192 and d('windowType') == 'flattop'
# the sample rate and the gain are Device Settings: the button does not touch them
rate_before = d('scanner.sampleRate')
d('resetToTested()')
pump(0.2)
assert d('samplesPerSweep') == T['samples_per_sweep']
assert d('sweepsPerScan') == T['sweeps_per_scan']
assert abs(d('sweepOverlapRatio') - T['sweep_overlap_ratio']) < 1e-9
assert d('windowSize') == T['window_size']
assert d('windowType') == T['window_type']
assert d('scanner.sampleRate') == rate_before
# the button is in the dialog
assert named('resetButton')[0].property('text').startswith('Reset')
print('child ok', flush=True)
'''


def test_reset_puts_the_window_and_sweep_settings_back_to_the_tested_values(tmpdir):
    _child(_RESET, tmpdir)
