"""Audit 04.12.2026, item 4.8: ``Scanner._band_gain_wanted`` had ``except Exception: return False``,
so any bug in it silently switched "own gain per band" off. Now only a missing or odd setting
(AttributeError, KeyError, TypeError) gives False, and it is logged; anything else is raised."""
import logging
from types import SimpleNamespace

import pytest

from wwb_scanner.scanner import main


class _Cfg(object):
    def __init__(self, band_gain=True, calibration=False):
        self._v = {'band_gain': band_gain, 'gain_calibration': calibration}

    def get(self, key, default=None):
        return self._v.get(key, default)


def _scanner(sampling=None, config=None):
    return SimpleNamespace(sampling_config=sampling if sampling is not None else _Cfg(),
                           config=config if config is not None else _Cfg())


def test_wanted_when_the_setting_is_on():
    assert main.Scanner._band_gain_wanted(_scanner()) is True


def test_not_wanted_when_the_setting_is_off_or_a_calibration_runs():
    assert main.Scanner._band_gain_wanted(_scanner(sampling=_Cfg(band_gain=False))) is False
    assert main.Scanner._band_gain_wanted(_scanner(config=_Cfg(calibration=True))) is False


def test_a_missing_setting_object_gives_false_and_is_logged(caplog):
    s = SimpleNamespace(sampling_config=None, config=_Cfg())
    with caplog.at_level(logging.WARNING, logger=main.logger.name):
        assert main.Scanner._band_gain_wanted(s) is False
    assert any('band' in r.getMessage().lower() for r in caplog.records)


def test_an_unexpected_error_is_not_swallowed(monkeypatch):
    from wwb_scanner.scanner import sample_processing

    def boom(scanner):
        raise RuntimeError('a bug in can_remeasure')
    monkeypatch.setattr(sample_processing, 'can_remeasure', boom)
    with pytest.raises(RuntimeError):
        main.Scanner._band_gain_wanted(_scanner())
