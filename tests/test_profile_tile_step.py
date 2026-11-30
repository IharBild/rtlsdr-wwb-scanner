"""V23 stage 8b, item 7: the tile step is a value of the receiver profile."""
import dataclasses

import pytest

import sim
from wwb_scanner.receivers import profile as profiles
from wwb_scanner.scanner import config


def test_the_rtl_step_is_the_one_of_the_tested_settings():
    assert profiles.RTL_SDR.tile_step_ratio == 0.325
    assert 2 * profiles.RTL_SDR.tile_step_ratio == config.TESTED['sweep_overlap_ratio'] == 0.65
    assert config.ScanConfig().sampling.sweep_overlap_ratio == 0.65
    assert config.ScanConfig.for_profile('rtlsdr').sampling.sweep_overlap_ratio == 0.65


def test_the_airspy_step_is_that_of_the_rtl_until_measured():
    assert profiles.AIRSPY_MINI.tile_step_ratio == profiles.RTL_SDR.tile_step_ratio
    assert config.ScanConfig.for_profile('airspy_mini').sampling.sweep_overlap_ratio == 0.65


def test_new_settings_take_the_step_of_the_profile(monkeypatch):
    other = dataclasses.replace(profiles.AIRSPY_MINI, tile_step_ratio=0.35)
    monkeypatch.setitem(profiles.PROFILES, 'airspy_mini', other)
    assert config.ScanConfig.for_profile('airspy_mini').sampling.sweep_overlap_ratio == 0.7


@pytest.mark.parametrize('p', profiles.PROFILES.values(), ids=lambda p: p.key)
def test_the_step_leaves_no_holes(p):
    """The step stays inside the kept half of a tile, without its centre gap."""
    half = p.usable_bandwidth_ratio / 2 * p.default_sample_rate
    assert 0 < p.tile_step_ratio * p.default_sample_rate <= half - 30000.


def test_a_scan_has_the_step_of_the_profile(monkeypatch, tmpdir):
    scanner, _, _ = sim.run_scan(monkeypatch, tmpdir, 470, 480)
    assert abs(scanner.step_size - 0.775) < 1e-9
