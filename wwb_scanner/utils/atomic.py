"""A file that is written whole or not at all (V23.4, expert review ARCH-6).

The calibrations were written to ``name.tmp`` and renamed without a flush to disk, and a rename that Windows refused
(Defender or the indexer holds the file for a moment) lost the result of a three-minute calibration. ``commit``
flushes the temporary file to the disk and tries the rename again for a few seconds."""
import contextlib
import os
import time

REPLACE_TRIES = 20
REPLACE_PAUSE_S = 0.15


def commit(tmp, dst, tries=None, pause=None):
    """Puts the finished file ``tmp`` in the place of ``dst``."""
    try:
        fd = os.open(tmp, os.O_RDONLY | getattr(os, 'O_BINARY', 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass                          # a disk that can not flush: the rename is still better than nothing
    tries = REPLACE_TRIES if tries is None else tries
    pause = REPLACE_PAUSE_S if pause is None else pause
    for i in range(tries):
        try:
            os.replace(tmp, dst)
            return dst
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(pause)
    return dst


@contextlib.contextmanager
def writing(dst, mode='w', **kwargs):
    """Opens ``dst``.tmp to be written and puts it in the place of ``dst`` when the block ends. A block that fails
    (a full disk) leaves no temporary file behind. A rename that fails keeps it: it holds the whole result."""
    tmp = dst + '.tmp'
    try:
        with open(tmp, mode, **kwargs) as fh:
            yield fh
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    commit(tmp, dst)


def unused_path(path):
    """``path``, or with "-2", "-3"... before the extension when the file is already there."""
    stem, ext = os.path.splitext(path)
    n = 1
    while os.path.exists(path):
        n += 1
        path = '%s-%d%s' % (stem, n, ext)
    return path
