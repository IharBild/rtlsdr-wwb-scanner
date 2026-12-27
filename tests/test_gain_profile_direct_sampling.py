"""An R820T dongle (RTL-SDR V3 and the like) reads below 24 MHz in direct sampling: the gain has no effect there,
so "Suggest gain" must not choose a step for that part. Profile and simulator only, not a V3 dongle (TODO-HW)."""
import pytest

from wwb_scanner import dongles, models
from wwb_scanner.scanner import gain_profile
from wwb_scanner.ui.pyside import i18n


def use(monkeypatch, key):
    monkeypatch.setattr(dongles, 'active_model', lambda: key)


def test_no_step_for_a_range_in_direct_sampling(monkeypatch):
    use(monkeypatch, models.R820T)
    gain, text = gain_profile.suggest([(3.0, 8.0), (10.0, 20.0)], True)
    assert gain is None
    assert 'direct sampling' in text


def test_only_the_part_through_the_tuner_counts(monkeypatch):
    use(monkeypatch, models.R820T)
    mixed, text = gain_profile.suggest([(3.0, 8.0), (10.0, 100.0), (500.0, 600.0)], False)
    alone, plain = gain_profile.suggest([(24.0, 100.0), (500.0, 600.0)], False)
    assert mixed == alone
    assert 'direct sampling' in text and 'direct sampling' not in plain


@pytest.mark.parametrize('key', [models.V4, models.V4L, None])
def test_other_dongles_get_a_step_as_before(monkeypatch, key):
    use(monkeypatch, key)
    gain, text = gain_profile.suggest([(3.0, 8.0)], True)
    assert gain is not None
    assert 'direct sampling' not in text


@pytest.mark.parametrize('ranges', [[(3.0, 8.0)], [(10.0, 100.0)]])
def test_the_note_is_translated(monkeypatch, ranges):
    use(monkeypatch, models.R820T)
    text = gain_profile.suggest(ranges, True)[1]
    for code in ('rus', 'pol', 'ukr', 'bel'):
        assert 'direct sampling' not in i18n.translate_message(text, code), code


@pytest.mark.parametrize('code', ['rus', 'pol', 'ukr', 'bel'])
def test_the_note_of_a_scan_below_24_mhz_stays_translated(code):
    # the new message of "Suggest gain" must not replace the older note of a finished scan
    note = models.result_note(models.Model(models.R820T, models.NAMES[models.R820T], '', ''), [(10.0, 30.0)])
    assert note.startswith('; below 24 MHz NOT RELIABLE')
    assert 'NOT RELIABLE' not in i18n.translate_message(note, code)
