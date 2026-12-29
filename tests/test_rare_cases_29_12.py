"""29.12.2026, rare cases left from the audit of 22.12.2026 (B-3, B-9, group C) and found while checking them:
a scan exported to .npz lost its marks (an overloaded place looked free after the import)."""
import numpy as np
import pytest

from wwb_scanner.file_handlers import BaseExporter, BaseImporter
from wwb_scanner.scan_objects.spectrum import Spectrum
from wwb_scanner.scanner.config import ScanConfig
from wwb_scanner.utils import dbstore


def scan(name='hall'):
    sp = Spectrum(name=name)
    sp.add_sample_set(frequency=np.array([500., 500.025, 500.05]), dbFS=np.array([-90., -80., -95.]))
    return sp


def test_the_npz_file_keeps_the_marks(tmp_path):
    sp = scan()
    sp.unmeasurable_bands = [{'lo': 500.0, 'hi': 500.025, 'clip': 0.2}]
    sp.overload_bands = [{'lo': 500.025, 'hi': 500.05, 'clip': 0.1, 'direct': True}]
    path = str(tmp_path / 'a.npz')
    BaseExporter.export_to_file(spectrum=sp, filename=path)
    back = BaseImporter.import_file(path)
    assert back.unmeasurable_bands == sp.unmeasurable_bands
    assert back.overload_bands == sp.overload_bands


@pytest.mark.parametrize('text', ['{bad', '[1, 2]', '{"overload_bands": 5, "name": 1}'])
def test_damaged_marks_of_an_npz_file_are_refused(tmp_path, text):
    path = str(tmp_path / 'bad.npz')
    data = scan().sample_data.data
    np.savez(path, sample_data=data, marks=np.array([text]))
    with pytest.raises(ValueError, match='marks'):
        BaseImporter.import_file(path)


def test_a_lost_settings_database_does_not_give_old_scans_new_settings(tmp_db_store, monkeypatch):
    store = dbstore.db_store
    monkeypatch.setattr(store, '_db', None)
    monkeypatch.setattr(store, '_scan_db', None)
    first = scan('first')
    store.add_scan(first, ScanConfig())
    tmp_db_store['db_path'].remove()
    monkeypatch.setattr(store, '_db', None)
    second = scan('second')
    store.add_scan(second, ScanConfig())
    assert second.scan_config_eid > first.scan_config_eid


def test_the_default_range_is_not_shared_between_configs():
    one = ScanConfig()
    one.scan_range[0] = 1.0
    assert ScanConfig().scan_range == [470., 536.]


@pytest.mark.parametrize('ext', ['sdb', 'sdb2', 'sdb3', 'csv'])
def test_an_export_builds_the_file_once(tmp_path, monkeypatch, ext):
    from wwb_scanner.file_handlers import exporters
    found = []
    for cls in vars(exporters).values():
        if isinstance(cls, type) and issubclass(cls, exporters.BaseExporter) and 'build_data' in cls.__dict__:
            real = cls.__dict__['build_data']

            def counted(self, *a, _real=real, _cls=cls, **kw):
                if type(self).build_data.__qualname__.endswith('counted') and _cls is _first(type(self)):
                    found.append(1)
                return _real(self, *a, **kw)

            monkeypatch.setattr(cls, 'build_data', counted)

    def _first(kind):
        return next(c for c in kind.__mro__ if 'build_data' in c.__dict__)

    BaseExporter.export_to_file(spectrum=scan(), filename=str(tmp_path / ('a.' + ext)))
    assert len(found) == 1, found


def test_two_dongles_with_one_serial_number_are_not_swapped_by_a_reopen(tmpdir, monkeypatch):
    from sim import FakeRtlSdr
    from wwb_scanner import dongles
    from wwb_scanner.scanner import sdrwrapper

    class Device(object):
        serial_number = '00000001'

        def get(self, key, default=None):
            return {'device_index': 1}.get(key, default)

    class Window(object):
        device_config = Device()

    listed = ['00000001', '00000001']

    def factory(serial_number=None, device_index=None):
        return FakeRtlSdr(serial_number=serial_number)

    factory.get_device_serial_addresses = lambda: list(listed)
    monkeypatch.setattr(sdrwrapper, 'RtlSdr', factory)
    monkeypatch.setattr(dongles, 'use', lambda *a, **kw: None)
    monkeypatch.setattr(dongles, 'leave_other', lambda: None)
    wrapper = sdrwrapper.SdrWrapper(scanner=Window(), enable_scanner_updates=False)
    assert wrapper._open_sdr_now() is not None
    # the dongle of the scan drops out: its twin must not take its place
    del listed[1]
    assert wrapper._open_sdr_now() is None
    listed.append('00000001')
    assert wrapper._open_sdr_now() is not None
