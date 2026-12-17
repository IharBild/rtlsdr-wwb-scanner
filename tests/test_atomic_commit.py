"""V23.4 (expert review ARCH-6): calibration files are flushed and renamed with retries."""
import os

import numpy as np
import pytest

from wwb_scanner.utils import atomic


def test_the_file_takes_its_place(tmpdir):
    tmp, dst = str(tmpdir.join('a.tmp')), str(tmpdir.join('a'))
    open(tmp, 'w').write('x')
    assert atomic.commit(tmp, dst) == dst
    assert open(dst).read() == 'x' and not os.path.exists(tmp)


def test_a_rename_that_windows_refuses_is_tried_again(tmpdir, monkeypatch):
    tmp, dst = str(tmpdir.join('a.tmp')), str(tmpdir.join('a'))
    open(tmp, 'w').write('x')
    real, calls = os.replace, []

    def flaky(a, b):
        calls.append(1)
        if len(calls) < 3:
            raise PermissionError('in use')
        return real(a, b)
    monkeypatch.setattr(os, 'replace', flaky)
    atomic.commit(tmp, dst, pause=0)
    assert len(calls) == 3 and open(dst).read() == 'x'


def test_a_file_that_stays_locked_raises_after_the_tries(tmpdir, monkeypatch):
    tmp, dst = str(tmpdir.join('a.tmp')), str(tmpdir.join('a'))
    open(tmp, 'w').write('x')
    monkeypatch.setattr(os, 'replace', lambda a, b: (_ for _ in ()).throw(PermissionError('in use')))
    with pytest.raises(PermissionError):
        atomic.commit(tmp, dst, tries=3, pause=0)


def test_the_data_is_flushed_before_the_rename(tmpdir, monkeypatch):
    tmp, dst = str(tmpdir.join('a.tmp')), str(tmpdir.join('a'))
    open(tmp, 'w').write('x')
    order = []
    real_fsync, real_replace = os.fsync, os.replace
    monkeypatch.setattr(os, 'fsync', lambda fd: order.append('fsync') or real_fsync(fd))
    monkeypatch.setattr(os, 'replace', lambda a, b: order.append('replace') or real_replace(a, b))
    atomic.commit(tmp, dst)
    assert order == ['fsync', 'replace']


@pytest.mark.parametrize('module,name', [('wwb_scanner.scanner.cleanup', 'save_profile'),
                                         ('wwb_scanner.scanner.gain_cal', 'save_table'),
                                         ('wwb_scanner.scanner.gain_profile', 'save_profile')])
def test_the_calibration_writers_use_it(module, name):
    import importlib
    import inspect
    src = inspect.getsource(getattr(importlib.import_module(module), name))
    assert 'atomic.commit(' in src and 'os.replace(' not in src
