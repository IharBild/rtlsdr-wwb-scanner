"""Audit 06.12.2026 (A-1, A-2, A-3), V23.2.

A-1: ``wwb_date`` took the names of the day and the month from ``strftime``, so under
a ru_RU / de_DE LC_TIME the sdb2 got 'Вс дек 6 2026' instead of 'Sun Dec 6 2026'
(how WWB reads such a date is not checked).
A-2, A-3: on Windows ``time.mktime`` raises OSError / OverflowError for dates before
1970 and after 3000; the export (``_epoch_ms``) and the import (``local_timestamp``)
let that out. The contract is: a result or ValueError, nothing else.
The tests simulate the Windows ``mktime`` (the sandbox runs Linux)."""
import datetime
import time

import pytest

from wwb_scanner.file_handlers import exporters
from wwb_scanner.file_handlers.importers import BaseImporter, local_timestamp
from wwb_scanner.scan_objects.spectrum import Spectrum


class _LocalisedDate(datetime.datetime):
    """A date that, like a ru_RU / de_DE LC_TIME, gives other names from strftime."""

    def strftime(self, fmt):
        raise AssertionError('wwb_date must not ask strftime for names (LC_TIME)')


def test_wwb_date_does_not_depend_on_the_locale():
    dt = _LocalisedDate(2026, 12, 6, 14, 21, 22)
    assert exporters.wwb_date(dt) == 'Sun Dec 6 2026'


def test_wwb_date_names_for_every_day_of_a_year():
    days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
    months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    day = datetime.datetime(2026, 1, 1)
    for _ in range(365):
        want = '%s %s %d 2026' % (days[day.weekday()], months[day.month - 1], day.day)
        assert exporters.wwb_date(day) == want
        day += datetime.timedelta(days=1)


def _no_mktime(kind):
    def fake(_tuple):
        raise kind('mktime argument out of range')
    return fake


@pytest.mark.parametrize('kind', [OverflowError, OSError])
def test_epoch_ms_out_of_range_is_a_value_error(monkeypatch, kind):
    monkeypatch.setattr(time, 'mktime', _no_mktime(kind))
    with pytest.raises(ValueError):
        exporters._epoch_ms(datetime.datetime(9999, 12, 30))


@pytest.mark.parametrize('kind', [OverflowError, OSError])
@pytest.mark.parametrize('dt', [datetime.datetime(1969, 12, 31), datetime.datetime(1970, 1, 1),
                                datetime.datetime(1, 1, 2), datetime.datetime(9999, 12, 30)])
def test_local_timestamp_out_of_range_is_a_value_error(monkeypatch, kind, dt):
    monkeypatch.setattr(time, 'mktime', _no_mktime(kind))
    with pytest.raises(ValueError):
        local_timestamp(dt)


def test_local_timestamp_of_a_usual_date_is_unchanged():
    dt = datetime.datetime(2026, 12, 6, 14, 21, 22, 500000)
    assert local_timestamp(dt) == time.mktime(dt.timetuple()) + 0.5


def test_import_ignores_a_date_the_system_cannot_read(monkeypatch):
    """The scan is still opened; only its time is left out."""
    monkeypatch.setattr(time, 'mktime', _no_mktime(OverflowError))
    imp = BaseImporter(filename='x.sdb2')
    before = imp.spectrum.timestamp_utc
    imp.set_local_time(datetime.datetime(1969, 12, 31))
    assert imp.spectrum.timestamp_utc == before


def test_sdb2_export_of_a_date_the_system_cannot_write_is_a_value_error(monkeypatch, tmp_path):
    import numpy as np
    sp = Spectrum()
    f = 518. + np.arange(100) * 0.025
    sp.add_sample_set(frequency=f, dbFS=np.full(f.size, -85.), force_lower_freq=True)
    monkeypatch.setattr(time, 'mktime', _no_mktime(OSError))
    with pytest.raises(ValueError):
        exporters.BaseExporter.export_to_file(spectrum=sp, filename=str(tmp_path / 'x.sdb2'))
