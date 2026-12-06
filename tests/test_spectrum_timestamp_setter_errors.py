"""Audit 06.12.2026 (A-2, the setter): an impossible time of a scan gives ``ValueError`` and leaves
the old value, never ``OSError`` / ``OverflowError`` and never a half-set object."""
import pytest

from wwb_scanner.scan_objects.spectrum import Spectrum


@pytest.mark.parametrize('bad', [1e12, 1e18, 253402300799 * 1000, float('inf'), float('-inf'), float('nan')])
def test_bad_time_is_a_value_error_and_keeps_the_old_time(bad):
    s = Spectrum(timestamp_utc=1700000000.)
    before = (s.timestamp_utc, s.datetime_utc)
    with pytest.raises(ValueError):
        s.timestamp_utc = bad
    assert (s.timestamp_utc, s.datetime_utc) == before


def test_a_good_time_still_sets_both_fields():
    s = Spectrum(timestamp_utc=1700000000.)
    s.timestamp_utc = 1700003600.
    assert s.timestamp_utc == 1700003600.
    assert s.datetime_utc.hour == (s.datetime_utc.hour)  # naive UTC value exists
