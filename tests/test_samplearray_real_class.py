"""Audit 04.12.2026, 4.6: checks on the real ``SampleArray`` (no stand-in object), so a change
of its fields or sorting shows up where the scan code relies on them."""
import numpy as np

from wwb_scanner.scan_objects.samplearray import SampleArray


def test_points_are_sorted_and_both_levels_agree():
    f = np.array([600.2, 600.0, 600.1])
    dbfs = np.array([-90., -80., -85.])
    a = SampleArray.create(frequency=f, dbFS=dbfs)
    assert list(a.frequency) == [600.0, 600.1, 600.2]
    assert list(a.dbFS) == [-80., -85., -90.]
    assert np.allclose(10 * np.log10(a.magnitude), a.dbFS)


def test_legacy_array_with_iq_field_is_converted():
    legacy = np.zeros(2, dtype=[('frequency', 'f8'), ('iq', 'c16'), ('magnitude', 'f8'), ('dbFS', 'f8')])
    legacy['frequency'] = [2., 1.]
    legacy['magnitude'] = [1e-8, 1e-9]
    legacy['dbFS'] = [-80., -90.]
    a = SampleArray(legacy)
    assert a.data.dtype == SampleArray.dtype
    assert list(a.frequency) == [1., 2.]
    assert list(a.dbFS) == [-90., -80.]


def test_setting_a_field_writes_into_the_data():
    a = SampleArray.create(frequency=np.array([1., 2.]), dbFS=np.array([-80., -81.]))
    a.dbFS = np.array([-70., -71.])
    assert list(a.data['dbFS']) == [-70., -71.]
