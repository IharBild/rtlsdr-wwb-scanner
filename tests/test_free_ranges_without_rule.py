"""Window audit of 27.12.2026, D1 and D2: "free" counts what the country's rules allow. A range for which the
country has no rule is listed after those, under its own heading, and is not in the sum."""
from types import SimpleNamespace

import numpy as np

from wwb_scanner import bands, coordination as C

RULES = [dict(lo=500., hi=510., status='unknown', note=''),
         dict(lo=510., hi=514., status='free', note=''),
         dict(lo=514., hi=520., status='licence', note='')]


def _scan():
    f = np.round(np.arange(500., 520.0001, 0.025), 3)
    y = np.full(f.shape, -100.)
    y[(f > 515.) & (f < 516.)] = -40.           # a transmitter
    return f, y


def _lines(**kw):
    f, y = _scan()
    return C.report(f, y, -80., 0.2, **kw).split('\n')


def test_the_sum_counts_only_ranges_with_a_rule():
    lines = _lines(regions=RULES)
    # 510-514, 514-515 and 516-520 MHz; 500-510 has no rule
    assert lines[0] == 'Free and allowed: 9.0 MHz', lines


def test_allowed_ranges_come_first_and_those_without_a_rule_have_their_heading():
    lines = _lines(regions=RULES)
    allowed = lines.index('Below the threshold, 3 range(s), MHz:')
    no_rule = lines.index('Below the threshold, no rule for the country, 1 range(s), MHz:')
    assert allowed < no_rule
    assert lines[allowed + 1].startswith('510.000-'), lines
    assert lines[no_rule + 1].startswith('500.000-'), lines


def test_only_ranges_without_a_rule_is_not_reported_as_nothing_below_the_threshold():
    lines = _lines(regions=RULES[:1] + [dict(lo=510., hi=520.1, status='no', note='')])
    assert 'Free and allowed: 0.0 MHz' in lines
    assert 'No range of this width is below the threshold.' not in lines
    assert 'Below the threshold, no rule for the country, 1 range(s), MHz:' in lines


def test_without_a_country_the_report_is_as_before():
    lines = _lines()
    assert lines[0].startswith('Below the threshold, 2 range(s)'), lines
    assert not any(line.startswith('Free and allowed') for line in lines)


def test_the_graph_gets_allowed_ranges_and_those_without_a_rule_apart(monkeypatch):
    import pytest
    pytest.importorskip('wwb_scanner.ui.pyside.qt')
    from wwb_scanner.ui.pyside import aids as aids_mod
    f, y = _scan()
    monkeypatch.setattr(aids_mod, '_scan', lambda s: SimpleNamespace(name='x'))
    monkeypatch.setattr(aids_mod, '_points', lambda s: (f, y))
    monkeypatch.setattr(aids_mod.coordination, 'sensitivity_marks', lambda s: ((), ()))
    monkeypatch.setattr(aids_mod.bands, 'regions', lambda code: RULES)
    a = aids_mod.ScanAids()
    allowed = a.freeSpans(object(), -80., 200., 'XX')
    other = a.noRuleSpans(object(), -80., 200., 'XX')
    assert len(allowed) == 3 and min(s[0] for s in allowed) >= 510.
    assert len(other) == 1 and other[0][1] <= 510.001
    assert a.noRuleSpans(object(), -80., 200., '') == []


def test_the_status_says_that_the_rule_is_not_known():
    """"No data" read as "not measured" (D2)."""
    assert bands.STATUS['unknown'][0] == 'Rule unknown'
    import importlib
    from wwb_scanner.ui.pyside import i18n
    for code in ('rus', 'pol', 'ukr', 'bel'):
        words = importlib.import_module('wwb_scanner.ui.pyside.translations.%s' % code)
        assert any(isinstance(v, dict) and 'Rule unknown' in v for v in vars(words).values()), code
        for message in ('Free and allowed: 9.0 MHz',
                        'Below the threshold, no rule for the country, 1 range(s), MHz:'):
            assert i18n.translate_message(message, code) != message, (code, message)
