"""V23.2: the status and error lines that the window shows (scan, dongle, peak check, export)
were English in every language; they are translated now (list of 06.12.2026)."""
import pytest

from wwb_scanner.ui.pyside import i18n

SAMPLES = [
    ('Scan failed: No devices found', 'No devices found'),
    ('cropped in 0.3 s, saving...', '0.3'),
    ('saved, total 1.2 s', '1.2'),
    ('not saved, total 1.2 s', '1.2'),
    ('checking 4 peak(s) next to strong carriers with 12.5 dB less gain (7 tile(s))', '12.5'),
    ('peak check: 3 tile(s) clipped with less gain, read with 11.0 dB less', '11.0'),
    ('tuner I2C: 5 transfer(s) retried, 1 failed after retries', '5'),
    ('setting the gain 33.8 dB for 474000000 Hz failed', '474000000'),
    ('export done: spectrum.csv', 'spectrum.csv'),
]


@pytest.mark.parametrize('code', ['rus', 'pol', 'ukr', 'bel'])
@pytest.mark.parametrize('text,value', SAMPLES)
def test_the_line_is_translated_and_keeps_its_values(code, text, value):
    out = i18n.translate_message(text, code)
    assert out != text, text
    assert value in out and '%' not in out
