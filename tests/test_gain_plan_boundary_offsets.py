"""K-4 stage 2 (21.12.2026): per-band corrections of the level shift from steps measured at the borders
of neighbouring bands (``gain_plan.boundary_offsets``).

Bands of the plan that touch each other (hi of one = lo of the next) and have different gains form a chain.
At each border the step B - A of the same signal was measured; the table says ``table_diff`` (shift of B minus
shift of A at the border). A border whose measurement differs from the table by THRESHOLD_DB or more is
corrected; the band whose gain is nearest to the scan gain keeps its table shift, the others follow along
the chain. A border without a measurement (NaN) or with a small difference changes nothing.
"""
import numpy as np
import pytest

from wwb_scanner.scanner import gain_plan as gp

NAN = float('nan')


def _b(lo, hi, gain):
    return (lo, hi, gain)


def test_no_measurement_no_offset():
    bands = [_b(470, 500, 40.2), _b(500, 530, 29.7)]
    off, notes = gp.boundary_offsets(bands, 33.8, {}, {0: 3.0})
    assert off == [0., 0.]


def test_small_difference_is_not_corrected():
    bands = [_b(470, 500, 40.2), _b(500, 530, 29.7)]
    off, notes = gp.boundary_offsets(bands, 33.8, {0: (-10.4, 12)}, {0: -10.5})
    assert off == [0., 0.]
    assert notes[0]['corrected'] is False


def test_large_difference_moves_the_band_far_from_the_scan_gain():
    # A 40.2 dB (6.4 over the scan gain), B 29.7 dB (4.1 under it): B is nearer to g0 and stays
    bands = [_b(470, 500, 40.2), _b(500, 530, 29.7)]
    # table: shift B - shift A = -10.5 ; measured step B - A = -6.3 (the real step is 4.2 dB smaller)
    off, notes = gp.boundary_offsets(bands, 33.8, {0: (-6.3, 12)}, {0: -10.5})
    assert off[1] == pytest.approx(0.)
    # shift_B' - shift_A' must equal the measured step
    assert (-10.5 + off[1] - off[0]) == pytest.approx(-6.3)
    assert notes[0]['corrected'] is True and notes[0]['bins'] == 12


def test_anchor_is_the_band_nearest_to_the_scan_gain_and_the_chain_goes_both_ways():
    bands = [_b(400, 430, 45.0), _b(430, 460, 33.8), _b(460, 490, 25.0)]
    meas = {0: (6.0, 10), 1: (-5.0, 10)}          # A->B and B->C steps
    table = {0: 11.2, 1: -8.8}                      # difference of the shifts at the borders
    off, _ = gp.boundary_offsets(bands, 33.8, meas, table)
    assert off[1] == 0.
    # after the correction the shift differences are the measured steps
    assert off[1] - off[0] == pytest.approx(6.0 - 11.2)
    assert off[2] - off[1] == pytest.approx(-5.0 - -8.8)


def test_bands_with_a_gap_are_separate_chains():
    bands = [_b(400, 430, 40.2), _b(440, 470, 29.7)]
    off, notes = gp.boundary_offsets(bands, 33.8, {0: (-6.0, 10)}, {0: -10.5})
    assert off == [0., 0.] and notes == []


def test_same_gain_neighbours_are_not_a_border():
    bands = [_b(400, 430, 33.8), _b(430, 460, 33.8)]
    off, notes = gp.boundary_offsets(bands, 33.8, {0: (0., 10)}, {0: 0.})
    assert off == [0., 0.] and notes == []


def test_nan_step_is_not_used():
    bands = [_b(470, 500, 40.2), _b(500, 530, 29.7)]
    off, notes = gp.boundary_offsets(bands, 33.8, {0: (NAN, 3)}, {0: -10.5})
    assert off == [0., 0.]
    assert notes[0]['corrected'] is False


def test_offsets_by_frequency():
    bands = [_b(470, 500, 40.2), _b(500, 530, 29.7)]
    f = np.array([470., 499.9, 500.1, 529.])
    got = gp.offsets_at(f, bands, [0., -4.2])
    assert list(got) == [0., 0., -4.2, -4.2]
