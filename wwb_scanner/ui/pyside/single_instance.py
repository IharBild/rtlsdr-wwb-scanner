"""Only one copy of the program at a time (V23.4, expert review ARCH-9).

Two copies share the settings file, rotate the same log and fight for the dongle ("busy"). A lock file in the data
folder (QLockFile) tells the second one; a lock of a process that died is taken over by the next start."""
import logging
import os

from wwb_scanner.ui.pyside.qt import QtCore

logger = logging.getLogger(__name__)

LOCK_NAME = 'wwb_scanner.lock'


def acquire(folder):
    """The lock (keep it), None when another copy runs, or 'unlocked' when the folder can not be used: a lock
    that can not be made must not stop the program."""
    try:
        os.makedirs(folder, exist_ok=True)
        lock = QtCore.QLockFile(os.path.join(folder, LOCK_NAME))
        lock.setStaleLockTime(0)          # a lock whose process is gone is stale at once
        if lock.tryLock(100):
            return lock
        if lock.error() == QtCore.QLockFile.LockError.LockFailedError:
            return None
        logger.info('no lock file: %s', lock.error())
        return 'unlocked'
    except OSError as exc:
        logger.info('no lock file: %s', exc)
        return 'unlocked'


def release(lock):
    if lock is not None and lock != 'unlocked':
        lock.unlock()
