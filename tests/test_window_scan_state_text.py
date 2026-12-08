"""V23.1: the window stood at "0:01 left" for a minute after the last tile
(the program was working) and the time had no units. Now a phase text takes
its place and the time says min / s."""
import sim                                  # noqa: F401  (the tests dir on the path)
from wwb_scanner.scanner.main import Scanner
from wwb_scanner.ui.pyside import i18n


def test_the_scanner_reports_the_phase_and_clears_it():
    sc = Scanner(history=None)
    seen = []
    sc.on_phase = seen.append
    sc.set_phase('Processing the scan...')
    sc.set_phase('Processing the scan...')          # no repeat
    sc.set_phase('')
    assert seen == ['Processing the scan...', ''] and sc.phase == ''


def test_a_phase_is_a_sign_of_life_for_the_watchdog():
    from wwb_scanner.scanner import watchdog
    sc = Scanner(history=None)
    watchdog._last[0] -= 100.
    assert watchdog.idle_seconds() > 90
    sc.set_phase('Processing the scan...')
    assert watchdog.idle_seconds() < 5


def test_the_phase_texts_are_translated():
    for text, part in (('Reading tiles next to strong signals again: 12 of 282', '12 из 282'),
                       ('Checking peaks next to strong signals: 3 of 90 readings', '3 из 90'),
                       ('Processing the scan...', 'Обработка'), ('Cleaning the scan...', 'Очистка')):
        assert part in i18n.translate_message(text, 'rus'), text
    assert 'Koniec' in i18n.catalog('pol')['End Freq'] and i18n.catalog('rus')['Start Freq'] == 'Начало'
    for code in ('rus', 'pol', 'ukr', 'bel'):
        for key in ('~%1 min %2 s left', '~%1 s left', 'Finishing...'):
            assert i18n.catalog(code)[key] != key


from tests.test_v2215_window import _WINDOW, _child

_LABEL = _WINDOW + r'''
label = named('scanStateLabel')[0]
controls = label.parent()
while controls is not None and controls.property('scanRunning') is None:
    controls = controls.parent()
assert controls is not None
controls.setProperty('scanRunning', True)
controls.setProperty('progress', 0.5)
controls.setProperty('timeLeft', '~1 min 20 s left')
pump(0.3)
assert label.property('text') == '~1 min 20 s left', label.property('text')
assert not label.property('visible')            # the text is on the bar of the scan, once
bars = [o for o in named('scanProgressText')]
assert bars and '~1 min 20 s left' in bars[0].property('text'), [b.property('text') for b in bars]
controls.setProperty('phase', 'Checking peaks next to strong signals: 3 of 90 readings')
pump(0.3)
assert label.property('text').startswith('Checking peaks'), label.property('text')
controls.setProperty('phase', '')
controls.setProperty('progress', 1.0)
pump(0.3)
assert label.property('text') == 'Finishing...', label.property('text')
print('child ok', flush=True)
'''


def test_the_window_shows_the_phase_after_the_last_tile(tmpdir):
    _child(_LABEL, tmpdir)
