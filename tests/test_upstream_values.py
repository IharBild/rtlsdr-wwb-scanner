"""Small value rules of the original core that no test held (mutation testing, 22.12.2026):
time of a scan, colours, dB maths, nearest gain, FFT bin width, size of a tile step."""
import calendar
import datetime

import numpy as np
import pytest

from wwb_scanner.scan_objects.samplearray import SampleArray
from wwb_scanner.scan_objects.spectrum import Spectrum
from wwb_scanner.scanner import main
from wwb_scanner.utils import dbmath
from wwb_scanner.utils.color import Color


def test_the_time_of_a_scan_given_as_a_date_is_the_same_utc_instant():
    """datetime_utc is naive UTC: the epoch seconds must not depend on the time zone of the computer."""
    dt = datetime.datetime(2026, 7, 1, 12, 30, 15, 250000)
    sp = Spectrum(datetime_utc=dt)
    assert sp.timestamp_utc == calendar.timegm(dt.timetuple()) + 0.25
    assert sp.datetime_utc == dt


def test_setting_the_time_moves_the_date_with_it():
    sp = Spectrum(timestamp_utc=0)
    sp.timestamp_utc = 86400.5                      # one day and half a second after the epoch
    assert sp.datetime_utc == datetime.datetime(1970, 1, 2, 0, 0, 0, 500000)
    sp.datetime_utc = datetime.datetime(1970, 1, 3)
    assert sp.timestamp_utc == 2 * 86400


@pytest.mark.parametrize('other, equal', [
    ([1., 0., 0.], False),                  # three values say nothing of the alpha 0.5
    ([1., 0., 0., 0.5], True),
    ((1., 0., 0., 0.5), True),              # QColor.getRgbF() gives a tuple
    ([1., 0., 0., 1.], False),
    ([1., 0.], False),
    ({'r': 1., 'g': 0., 'b': 0., 'a': 0.5}, True),
], ids=['rgb', 'rgba', 'tuple', 'other alpha', 'too short', 'dict'])
def test_comparing_a_half_transparent_red(other, equal):
    red = Color({'r': 1., 'g': 0., 'b': 0., 'a': 0.5})
    assert (red == other) is equal
    assert (red != other) is (not equal)


def test_three_values_are_an_opaque_colour():
    assert Color({'r': 1., 'g': 0., 'b': 0.}) == [1., 0., 0.]
    assert not Color({'r': 1., 'g': 0., 'b': 0.}) == [0., 1., 0.]


def test_hex_colour_keeps_the_order_of_the_channels():
    c = Color.from_hex('#0a80ff')
    assert [round(v * 255) for v in c.to_list()] == [0x0a, 0x80, 0xff, 255]
    assert c.to_hex() == '#0a80ff'          # two digits for a value below 16
    assert c.to_hex(include_alpha=True) == '#0a80ffff'


def test_power_and_amplitude_in_db():
    """Definition of the decibel: a factor of 10 in power is 10 dB, in amplitude 20 dB."""
    assert dbmath.to_dB(np.array([1., 10., 0.001])).tolist() == pytest.approx([0., 10., -30.])
    assert dbmath.from_dB(np.array([0., 20.])).tolist() == pytest.approx([1., 100.])
    assert dbmath.amplitude_to_dB(np.array([10.]))[0] == pytest.approx(20.)
    assert dbmath.dB_to_amplitude(np.array([-20.]))[0] == pytest.approx(0.1)


@pytest.mark.parametrize('wanted, gain', [
    (-3., 0.), (0., 0.), (7.1, 0.), (7.3, 14.4), (14.3, 14.4), (49.6, 49.6), (99., 49.6)],
    ids=['below the table', 'first', 'just below the middle', 'just above the middle', 'almost exact',
         'last', 'above the table'])
def test_nearest_gain_of_the_table(wanted, gain):
    sc = main.Scanner(config={}, history=None)
    sc._gains = [0., 14.4, 49.6]            # no dongle is opened for a table already read
    sc.gain = wanted                        # the middle of 0 and 14.4 is 7.2
    assert sc.gain == gain


def test_width_of_an_fft_bin():
    assert main.get_freq_resolution(96, 2.4e6) == 25000.
    assert main.get_freq_resolution(1024, 2.048e6) == 2000.


@pytest.mark.parametrize('overlap, step_mhz', [
    (0.65, 0.775),          # 1.2 MHz x 0.65 = 780 kHz, down to a whole bin of 25 kHz
    (0.5, 0.600),           # a whole number of bins already
    (0.01, 0.025),          # 12 kHz is below one bin: one bin
], ids=['factory', 'whole', 'below one bin'])
def test_tile_step_is_a_whole_number_of_bins(overlap, step_mhz):
    step, equal = main.tile_step(2400000, overlap, 96, (0.4, 30e3))
    assert step == pytest.approx(step_mhz, abs=1e-12) and equal


def test_tile_step_never_leaves_the_middle_of_a_tile_unread():
    """A tile keeps +-0.4 x 2.4 MHz = +-960 kHz without +-30 kHz in the middle: the next centre may be
    at most 930 kHz away, in whole bins 925 kHz."""
    step, equal = main.tile_step(2400000, 1.0, 96, (0.4, 30e3))
    assert step == pytest.approx(0.925, abs=1e-12) and equal


def test_one_point_given_as_numbers():
    a = SampleArray.create(frequency=470.025, magnitude=0.001)
    assert a.size == 1 and a['frequency'][0] == 470.025
    assert a['dbFS'][0] == pytest.approx(-30.)
