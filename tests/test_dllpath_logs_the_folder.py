"""V23.4 (expert review ARCH-12): the log says which folder the dongle library is taken from."""
import logging
import os
import sys

from wwb_scanner import dllpath


def test_the_folder_of_the_library_is_in_the_log(tmpdir, monkeypatch, caplog):
    monkeypatch.setattr(sys, 'platform', 'win32')
    monkeypatch.setattr(os, 'add_dll_directory', lambda d: object(), raising=False)
    monkeypatch.setattr(dllpath, 'find_dll_dir', lambda: str(tmpdir))
    monkeypatch.setattr(dllpath, '_added', [])
    with caplog.at_level(logging.INFO, logger=dllpath.logger.name):
        assert dllpath.prepare() == str(tmpdir)
    assert any('dongle library folder' in r.getMessage() and str(tmpdir) in r.getMessage() for r in caplog.records)
