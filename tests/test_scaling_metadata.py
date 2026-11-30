"""V23 stage 8c, items 1 and 2: metadata for receivers to come; no
calculation changes."""
import dataclasses

import numpy as np
import pytest

from wwb_scanner.receivers import profile as profiles
from wwb_scanner.scanner import level_cal


def test_sample_formats_of_the_known_receivers():
    assert profiles.RTL_SDR.sample_format == 'u8'
    assert profiles.AIRSPY_MINI.sample_format == 'f32'
    fields = {f.name: f for f in dataclasses.fields(profiles.DeviceProfile)}
    assert fields['sample_format'].default == ''            # nothing is made up
    assert fields['capabilities'].default == frozenset()


def test_capabilities_are_empty_and_from_the_known_list():
    assert profiles.CAPABILITIES == frozenset({'hw_sweep', 'timestamps', 'onboard_psd'})
    for p in profiles.PROFILES.values():
        assert p.capabilities == frozenset() and isinstance(p.capabilities, frozenset)


def test_identity_keeps_the_levels():
    cal = level_cal.Identity()
    assert isinstance(cal, level_cal.LevelCalibration)
    y = np.array([-110.5, -42., np.nan])
    out = cal.to_db(y, np.array([470e6, 470.025e6, 470.05e6]), 33.8)
    assert out is y
    assert cal.to_db(-80.25, 5e8, 10) == -80.25


def test_the_interface_alone_calculates_nothing():
    with pytest.raises(TypeError):
        level_cal.LevelCalibration()


def test_nothing_uses_the_calibration_yet():
    """Not connected to the export or the window (decision of the owner)."""
    import os
    root = os.path.dirname(os.path.abspath(level_cal.__file__))
    root = os.path.dirname(root)
    users = []
    for d, _, files in os.walk(root):
        for f in files:
            if f.endswith('.py') and f != 'level_cal.py':
                with open(os.path.join(d, f), encoding='utf-8') as fh:
                    if 'level_cal' in fh.read():
                        users.append(f)
    assert users == []
