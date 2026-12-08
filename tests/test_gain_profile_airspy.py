"""V23: "Suggest gain" of the Airspy Mini, from the built-in profile made of the
gain surveys of 08.12.2026 (tools/airspy_gain_survey.py)."""
import numpy as np
import pytest

from wwb_scanner.scanner import gain_profile
from wwb_scanner.ui.pyside import i18n


def test_the_built_in_profile_is_complete():
    p = gain_profile.load_airspy_profile()
    assert p['gains'] == list(range(8, 22))
    assert p['bands'][0]['lo'] == 24 and p['bands'][-1]['hi'] == 1700
    for b in p['bands']:
        assert len(b['loss']) == len(b['clip']) == len(p['gains'])
        assert min(b['loss']) == 0. and all(0. <= c <= 1. for c in b['clip'])
        assert b['loss'][0] > 10.                       # index 8 loses a lot


def profile():
    flat = {'lo': 24, 'hi': 1700, 'gains': None}
    flat.update(loss=[20., 18., 16., 12., 10., 7., 5., 3., 1.5, .4, .1, 0., 0., 0.],
                clip=[0.] * 11 + [.02, .2, .3])
    return {'version': 1, 'gains': list(range(8, 22)), 'bands': [flat]}


def test_the_suggestion_is_an_index_near_the_best_sensitivity():
    g, text = gain_profile.suggest_airspy([(470., 694.)], profile())
    assert g == 18.                                     # within 0.3 dB the lower index
    assert text.startswith('index 18: 0.1 dB under the best sensitivity, 0 % of tiles clip')
    assert 'own transmitters off' in text


def test_a_clipping_index_is_not_suggested():
    p = profile()
    p['bands'][0]['clip'] = [0.] * 8 + [.1] * 6         # from index 16 on
    assert gain_profile.suggest_airspy([(470., 694.)], p)[0] == 15.


def test_the_built_in_one_gives_a_usable_gain_for_the_microphone_band():
    g, _ = gain_profile.suggest_airspy([(470., 694.)])
    assert 15. <= g <= 19.


@pytest.mark.parametrize('code', ['rus', 'pol', 'ukr', 'bel'])
def test_the_text_is_translated(code):
    _, text = gain_profile.suggest_airspy([(470., 694.)], profile())
    shown = i18n.translate_message(text, code)
    assert 'under the best' not in shown and 'built-in' not in shown
