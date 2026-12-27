"""27.12.2026 (audit D6): the status line after a scan is in the language of the window as a whole. The messages are
those of the log of the owner's PC."""
import re

import pytest

from wwb_scanner.ui.pyside import i18n

HEADROOM = ('%d tile(s) with little headroom (over 1 %% of the samples above 70 %% of full scale, not clipped): strong '
            'signals there may make products; lower the gain a little if they are not wanted')
MESSAGES = [
    "Scan 30.0-1700.0 MHz done in 34 s; 70 line(s) on the receiver's own grid kept, see the marks; 4 tile(s) overloaded "
    'at 106.0-110.0, 928.9-940.7 MHz, kept as measured: lower the gain or move the antenna away; ' + HEADROOM % 3,
    'Scan 30.0-1766.0 MHz done in 176 s (gain per band: 30-88 36.4, 88-1766 25.4 dB; floor stitched to the scan gain '
    '(levels there read higher): 30-88 +6.0 dB; clean: 23 own spurs hidden, 13 line(s) of the 4.160 MHz comb of the own '
    'kit hidden, tile ripple, floor levelled); overload next to a strong signal: 420.9-420.9 MHz up to 6 dB less '
    'sensitive (signal 424.163), 423.1-423.1 MHz up to 9 dB less sensitive (signal 424.163), 4 more band(s); images of '
    'the strong signal removed at 426.562 MHz (not measurable there); 3 peak(s) seen by one tile only (marked, possible '
    'artefact of the dongle)',
    'Scan 30.0-1700.0 MHz done in 48 s; floor not levelled: no calibration for gain index 21 at Window Size 480 (Scan '
    'settings > Calibrate dongle); calibrated at Window Size 240; own lines of the receiver not hidden (no floor '
    'calibration); products of the dongle (not in the air) at 867.500, 868.100 and 3 more MHz (checked with 10 dB less '
    'gain; marked, not removed)',
    'Scan 2 ranges (558-602, 614-616 MHz) done in 1 s (clean: floor levelled, 3 own lines hidden)',
    'Calibration saved (gain index 16): floor -129.1 dB, 230 own lines remembered; wide bumps left out of the floor '
    'shape: 276-299, 420-426 MHz and 8 more - dongle 637862DC2E83B8D7',
    'Exported a.sdb2. Levels in the file are dBFS/Hz at the gain of the scan (relative, not dBm; WWB shows them as '
    'dBm). Level correction: +20 dB',
    'Stopping the scan...',
]
# names that stay as they are
KEPT = r'Window Size|dBFS/Hz|dBm|WWB|a\.sdb2|637862DC2E83B8D7|\b(MHz|dB|dongle)\b'


@pytest.mark.parametrize('code', ['rus', 'ukr', 'bel'])
@pytest.mark.parametrize('text', MESSAGES)
def test_no_english_is_left(code, text):
    got = re.sub(KEPT, '', i18n.translate_message(text, code))
    assert not re.search('[A-Za-z]{2,}', got), got


@pytest.mark.parametrize('text', MESSAGES)
def test_no_part_stays_as_it_was_in_polish(text):
    got = i18n.translate_message(text, 'pol')
    for word in ('own', 'floor', 'kept', 'the', 'signal', 'tile', 'more', 'gain', 'hidden', 'file', 'scan'):
        assert not re.search(r'\b%s\b' % word, got), (word, got)


@pytest.mark.parametrize('code', ['rus', 'pol', 'ukr', 'bel'])
@pytest.mark.parametrize('text', MESSAGES)
def test_every_number_is_still_there(code, text):
    numbers = lambda t: sorted(re.findall(r'\d+(?:\.\d+)?', t))
    assert numbers(i18n.translate_message(text, code)) == numbers(text)


def test_an_unknown_list_stays_english():
    text = 'one thing, another thing and 3 of them'
    assert i18n.translate_message(text, 'rus') == text


@pytest.mark.parametrize('text', [
    'a note (one, two)', 'a note (one; two)', 'a (b, c; d, e)', '(a, b)', ', ', '; ', '(, ', '), (', 'a, (b; c', 'x (, ) y; ',
    'Set to 25.4 dB (some, other) \u00b7 a (b, c)', '; ; ', ', , '])
def test_marks_inside_parentheses_end(text):
    """A text with its commas only inside parentheses was given to the translation again and again (RecursionError)."""
    for code in ('rus', 'pol', 'ukr', 'bel'):
        assert isinstance(i18n.translate_message(text, code), str)


def test_every_message_of_the_code_can_be_translated():
    """Every template with values that hold commas, semicolons and parentheses."""
    for template in i18n.messages('rus'):
        text = re.sub(r'%[-+# 0]*\d*(?:\.\d+)?([sdfrgi])', lambda m: 'x (a, b; c), y' if m.group(1) in 'sr' else '7', template)
        assert i18n.translate_message(text.replace('%%', '%'), 'rus') != '', template
