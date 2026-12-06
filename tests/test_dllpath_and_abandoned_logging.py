"""Audit 04.12.2026: ``dllpath.prepare`` says in the log when the DLL folder can not be
used (Windows), and the log tells how many dongles stay open for good (``_ABANDONED``)."""
import logging
import os

from wwb_scanner import dllpath
from wwb_scanner.scanner import sdrwrapper


def _win(monkeypatch):
    monkeypatch.setattr(dllpath.sys, 'platform', 'win32')
    monkeypatch.setattr(dllpath, '_added', [])


def test_prepare_logs_when_add_dll_directory_fails(monkeypatch, caplog, tmp_path):
    _win(monkeypatch)
    monkeypatch.setattr(dllpath, 'find_dll_dir', lambda prefix=None: str(tmp_path))

    def refuse(path):
        raise OSError('no access')
    monkeypatch.setattr(dllpath.os, 'add_dll_directory', refuse, raising=False)
    with caplog.at_level(logging.WARNING, logger=dllpath.logger.name):
        assert dllpath.prepare() is None
    assert any('add_dll_directory' in r.getMessage() or 'DLL' in r.getMessage() for r in caplog.records)


def test_prepare_logs_when_no_dll_folder_is_found(monkeypatch, caplog):
    _win(monkeypatch)
    monkeypatch.setattr(dllpath.os, 'add_dll_directory', lambda p: None, raising=False)
    monkeypatch.setattr(dllpath, 'find_dll_dir', lambda prefix=None: None)
    with caplog.at_level(logging.INFO, logger=dllpath.logger.name):
        assert dllpath.prepare() is None
    assert any('rtlsdr.dll' in r.getMessage() for r in caplog.records)


def test_abandoned_dongle_log_names_the_count(monkeypatch, caplog):
    class Dev(object):
        device_opened = True
    w = sdrwrapper.SdrWrapper.__new__(sdrwrapper.SdrWrapper)
    sdr = Dev()
    w.sdr = sdr
    w._rx = (None, None)
    import threading
    w.device_open = threading.Event()
    monkeypatch.setattr(sdrwrapper, '_ABANDONED', [object()])
    monkeypatch.setattr(sdrwrapper, '_usb_stuck', lambda s: True)
    with caplog.at_level(logging.ERROR, logger=sdrwrapper.logger.name):
        w._drop_sdr()
    assert any('2 ' in r.getMessage() for r in caplog.records)


def test_unix_loader_warns_when_pyrtlsdrlib_is_already_imported(monkeypatch, caplog, tmp_path):
    import sys
    import types
    name = dllpath.UNIX_LIBRARY_NAMES.get('linux')
    folder = tmp_path / dllpath.UNIX_LIBRARY_DIR
    folder.mkdir(parents=True)
    (folder / name).write_bytes(b'')
    monkeypatch.setattr(dllpath.sys, 'platform', 'linux')
    monkeypatch.setattr(dllpath.sys, 'prefix', str(tmp_path))
    monkeypatch.delitem(sys.modules, 'rtlsdr.librtlsdr', raising=False)
    monkeypatch.setitem(sys.modules, 'pyrtlsdrlib', types.ModuleType('pyrtlsdrlib'))
    with caplog.at_level(logging.WARNING, logger=dllpath.logger.name):
        assert dllpath._offer_unix_library() == str(folder)
    assert any('already imported' in r.getMessage() for r in caplog.records)
