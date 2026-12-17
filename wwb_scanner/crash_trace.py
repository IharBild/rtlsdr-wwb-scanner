"""A trace of a crash that Python can not report (17.12.2026, expert review ARCH-2).

A crash inside rtlsdr.dll, libusb, libairspy or Qt (an access violation, a failed assert, 0xC0000409) ends the
process at once: no ``except``, no log line. Two small things make it visible afterwards:

* ``faulthandler`` writes the stacks of all Python threads into ``logs/crash.txt`` when the process is killed by
  such a fault (the line of Python that was waiting in the DLL says which call it was);
* a flag file ``logs/running.flag`` exists while the program runs and is removed when the window is told to quit.
  When it is found at the next start, the last run did not end normally (a crash, a kill, a power cut), and the
  log says so and where to look.

The crash file starts each run with one header line (time, process, version) and is rotated at 200 kB.
A crash after the window was told to quit (while Qt tears down) leaves its stack in crash.txt, but the flag is
already gone.
"""
import faulthandler
import logging
import os
import time

logger = logging.getLogger('wwb_scanner.crash_trace')

CRASH_FILE = 'crash.txt'
RUNNING_FLAG = 'running.flag'
MAX_BYTES = 200000

_state = {'fh': None, 'flag': None}


def enable(folder=None, version=None, install=True):
    """Starts the trace in ``folder`` (the logs folder of the data folder by default). Returns
    ``{'path': crash file or None, 'previous_crashed': bool}``. It never raises: a trace that can not
    be written must not stop the program. ``install=False`` does everything but the fault handler."""
    info = {'path': None, 'previous_crashed': False}
    try:
        if folder is None:
            from wwb_scanner import paths
            folder = paths.logs_dir(create=True)
        os.makedirs(folder, exist_ok=True)
        flag = os.path.join(folder, RUNNING_FLAG)
        info['previous_crashed'] = os.path.exists(flag)
        path = os.path.join(folder, CRASH_FILE)
        if os.path.exists(path) and os.path.getsize(path) > MAX_BYTES:
            os.replace(path, path + '.1')
        now = time.strftime('%Y-%m-%d %H:%M:%S')
        if _state['fh'] is not None:
            _close()
        fh = open(path, 'a', encoding='utf-8')          # a real file: faulthandler writes to its descriptor
        fh.write('--- run %s, process %d, version %s ---\n' % (now, os.getpid(), version or 'unknown'))
        fh.flush()
        with open(flag, 'w', encoding='utf-8') as ff:
            ff.write('%s process %d version %s\n' % (now, os.getpid(), version or 'unknown'))
        if install:
            faulthandler.enable(file=fh, all_threads=True)
        _state['fh'], _state['flag'] = fh, flag
        info['path'] = path
    except (OSError, ValueError, RuntimeError) as exc:
        logger.info('no crash trace: %s', exc)
        return {'path': None, 'previous_crashed': info['previous_crashed']}
    if info['previous_crashed']:
        logger.warning('The last run of the program did not end normally (a crash, the power, or the process was '
                       'killed). If it crashed, the stacks of its threads are at the end of %s', path)
    return info


def mark_clean_exit():
    """The window was told to quit: the next start will not report a crash."""
    flag = _state['flag']
    _state['flag'] = None
    if flag:
        try:
            os.remove(flag)
        except OSError:
            pass


def _close():
    fh = _state['fh']
    _state['fh'] = None
    if fh is not None:
        try:
            fh.close()
        except OSError:
            pass
