"""V23, stage 2: DeviceProfile - what a receiver can do, in one place.

The RTL-SDR values are the constants the program already uses (no second
copy of them); the Airspy Mini values are from airspy.com and from reading
libairspy, those nobody measured are marked TODO-HW in profile.py.
"""
import dataclasses
import subprocess
import sys

import pytest

from wwb_scanner import limits
from wwb_scanner.receivers import Receiver, as_receiver
from wwb_scanner.receivers import profile as prof
from wwb_scanner.receivers import rtlsdr
from wwb_scanner.scanner import config as cfgmod
from wwb_scanner.scanner import sample_processing as sp

import sim

FIELDS = ('key', 'name', 'bits', 'sample_rates', 'default_sample_rate', 'freq_min_hz',
          'freq_max_hz', 'settle_samples', 'clip_level', 'usable_bandwidth_ratio',
          'if_bw_max_hz', 'default_gain', 'gain_model', 'supports_gain_remeasure',
          'has_ppm', 'has_bias_tee', 'has_hf_lines', 'has_rtl_artifacts')


def test_fields_of_the_task():
    names = [f.name for f in dataclasses.fields(prof.DeviceProfile)]
    assert [n for n in FIELDS if n not in names] == []


def test_rtl_values_are_the_constants_of_the_program():
    p = prof.RTL_SDR
    assert (p.key, p.bits, p.gain_model, p.gain_unit) == ('rtlsdr', 8, 'db_steps', 'dB')
    assert p.default_sample_rate == cfgmod.TESTED['sample_rate'] == 2400000
    assert p.default_gain == cfgmod.TESTED['gain'] == 33.8
    assert p.settle_samples == sp.NUM_SAMPLES_DISCARDED == 16384
    assert p.clip_level == sp.CLIP_LEVEL == 0.995
    assert p.if_bw_max_hz == rtlsdr.IF_BW_MAX_HZ == 2400000
    assert p.usable_bandwidth_ratio == 2 * sp.DEFAULT_TILE_KEEP_RATIO == 0.78
    assert (p.freq_min_hz, p.freq_max_hz) == (limits.MIN_FREQ_MHZ * 1e6,
                                              limits.MAX_FREQ_MHZ * 1e6)
    assert (p.gain_min, p.gain_max) == (cfgmod.MIN_GAIN_DB, cfgmod.MAX_GAIN_DB) == (0., 49.6)
    assert p.sample_rate_ranges is cfgmod.SAMPLE_RATE_RANGES_HZ
    assert p.sample_rates == ()          # any rate inside sample_rate_ranges
    assert p.supports_gain_remeasure and p.has_ppm and p.has_hf_lines and p.has_rtl_artifacts
    assert p.has_bias_tee is False       # the program does not switch it


def test_airspy_mini_values():
    p = prof.AIRSPY_MINI
    assert (p.key, p.bits, p.gain_model, p.gain_unit) == ('airspy_mini', 12, 'airspy_index', 'index')
    assert p.sample_rates == (3000000, 6000000) and p.sample_rate_ranges == ()
    assert p.default_sample_rate == 6000000
    assert (p.freq_min_hz, p.freq_max_hz) == (24000000, 1700000000)
    assert p.settle_samples == 9 * 65536 == 589824
    assert (p.clip_level, p.usable_bandwidth_ratio) == (0.25, 0.68)
    assert p.if_bw_max_hz is None
    assert (p.default_gain, p.gain_min, p.gain_max) == (15, 0, 21)
    assert not p.supports_gain_remeasure and not p.has_ppm
    assert p.has_bias_tee and not p.has_hf_lines and not p.has_rtl_artifacts


def test_unmeasured_airspy_values_are_marked():
    src = open(prof.__file__, encoding='utf-8').read()
    block = src[src.index('AIRSPY_MINI = DeviceProfile('):]
    block = block[:block.index('\n)\n')]
    for name in ('usable_bandwidth_ratio', 'clip_level', 'settle_samples', 'default_gain'):
        line = [l for l in block.splitlines() if l.strip().startswith(name + '=')]
        assert len(line) == 1 and 'TODO-HW' in line[0], name


def test_profile_is_frozen():
    with pytest.raises(dataclasses.FrozenInstanceError):
        prof.RTL_SDR.settle_samples = 4096
    assert hash(prof.RTL_SDR) != hash(prof.AIRSPY_MINI)


def test_registry():
    assert prof.get_profile('rtlsdr') is prof.RTL_SDR
    assert prof.get_profile('airspy_mini') is prof.AIRSPY_MINI
    assert prof.get_profile(None) is prof.RTL_SDR     # settings without a profile: RTL
    with pytest.raises(prof.UnknownProfile) as e:
        prof.get_profile('hackrf')
    assert isinstance(e.value, ValueError)
    for word in ("'hackrf'", 'rtlsdr', 'airspy_mini'):
        assert word in str(e.value)


@pytest.mark.parametrize('bad', ['', 0, [], 'RTLSDR'])
def test_registry_refuses_other_keys(bad):
    with pytest.raises(prof.UnknownProfile):
        prof.get_profile(bad)


def test_receivers_have_a_profile():
    assert Receiver().profile is None
    rx = as_receiver(sim.FakeRtlSdr())
    assert isinstance(rx, rtlsdr.RtlSdrReceiver) and rx.profile is prof.RTL_SDR
    assert rtlsdr.RtlSdrReceiver.name == prof.RTL_SDR.key


@pytest.mark.parametrize('module', [
    'wwb_scanner.receivers.profile', 'wwb_scanner.scanner.config',
    'wwb_scanner.scanner.sample_processing', 'wwb_scanner.receivers.rtlsdr'])
def test_no_import_cycle(module):
    code = ('import %s\n'
            'from wwb_scanner.scanner.config import ScanConfig\n'
            'assert ScanConfig().check() is None, ScanConfig().check()\n' % module)
    p = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr


# --- settings of a profile ---------------------------------------------------

def airspy(**sampling):
    conf = cfgmod.ScanConfig.for_profile('airspy_mini')
    conf.scan_range = [470., 536.]
    conf.sampling.update(sampling)
    return conf


def test_rtl_settings_are_stored_as_before():
    conf = cfgmod.ScanConfig()
    assert 'profile' not in conf.device._serialize()
    assert conf.profile() is prof.RTL_SDR
    assert cfgmod.ScanConfig.for_profile('rtlsdr')._serialize() == conf._serialize()


def test_settings_of_each_profile_start_with_its_own_values():
    conf = cfgmod.ScanConfig.for_profile('airspy_mini')
    assert conf.device.profile == 'airspy_mini' and conf.profile() is prof.AIRSPY_MINI
    assert (conf.device.gain, conf.sampling.sample_rate) == (15, 6000000)
    again = cfgmod.ScanConfig(conf._serialize())
    assert again.profile() is prof.AIRSPY_MINI and again.device.gain == 15
    assert again.device.unknown_keys == []
    rtl = cfgmod.ScanConfig()
    assert (rtl.device.gain, rtl.sampling.sample_rate) == (33.8, 2.4e6)


def test_old_settings_read_unchanged():
    old = {'device': {'gain': 20.7, 'freq_correction': 3},
           'sampling': {'sample_rate': 2.048e6}}
    conf = cfgmod.ScanConfig(old)
    assert conf.profile() is prof.RTL_SDR
    assert (conf.device.gain, conf.device.freq_correction, conf.sampling.sample_rate) == (20.7, 3, 2.048e6)
    assert conf.check() is None


def test_airspy_settings_pass():
    conf = airspy(window_size=240, window_follows_rate=False)
    assert conf.check() is None
    assert conf.warnings() == []       # the RTL2832U warnings are for the RTL


@pytest.mark.parametrize('gain', [-1, 22, 33.8, 10.5, True, float('nan'), 'x'])
def test_airspy_gain_is_an_index(gain):
    conf = airspy()
    conf.device.gain = gain
    why = conf.device_problem()
    assert why and 'index' in why and '0' in why and '21' in why


@pytest.mark.parametrize('gain', [0, 10, 21, 10.0])
def test_airspy_gain_accepted(gain):
    conf = airspy()
    conf.device.gain = gain
    assert conf.device_problem() is None


@pytest.mark.parametrize('rate', [2.4e6, 10e6, 3000001])
def test_airspy_sample_rate_is_one_of_the_list(rate):
    why = airspy(sample_rate=rate).device_problem()
    assert why and '3000' in why and '6000' in why


def test_airspy_frequency_range():
    conf = airspy()
    for segment, ok in (([24., 1700.], True), ([0.5, 100.], False), ([1600., 1766.], False)):
        conf.scan_range = segment
        why = conf.out_of_range()
        assert (why is None) == ok, (segment, why)
        if why:
            assert '24-1700 MHz' in why


def test_airspy_ignores_a_frequency_correction():
    conf = airspy()
    conf.device.freq_correction = 100000
    assert conf.device_problem() is None


def test_rtl_texts_are_unchanged():
    conf = cfgmod.ScanConfig()
    conf.device.gain = 60
    assert conf.device_problem() == 'The gain must be 0-49.6 dB (it is 60).'
    conf = cfgmod.ScanConfig()
    conf.scan_range = [1700., 1800.]
    assert conf.out_of_range() == ('The dongle scans 0.5-1766 MHz: 1700-1800 MHz is outside '
                                   'that range.')


def test_unknown_profile_in_settings_is_a_text():
    conf = cfgmod.ScanConfig({'device': {'profile': 'hackrf'}})
    why = conf.check()
    assert why and "'hackrf'" in why
    assert conf.device_problem() == why
    assert conf.warnings() == []
