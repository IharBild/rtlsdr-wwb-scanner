"""The translated "Suggest gain" note shows one percent sign (owner's PC, 25.12: "2 %%")."""
import pytest

from wwb_scanner.ui.pyside import i18n


@pytest.mark.parametrize('code', ['rus', 'pol', 'ukr', 'bel'])
@pytest.mark.parametrize('message', [
    'index 18: 0.4 dB under the best sensitivity, 2 % of tiles clip',
    '33.8 dB: 0.4 dB under the best sensitivity, 2 % of tiles clip',
])
def test_one_percent_sign(code, message):
    text = i18n.translate_message(message, code)
    assert text != message
    assert '%%' not in text and '2 %' in text, text
