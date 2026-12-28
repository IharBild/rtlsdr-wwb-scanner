"""Deep test of 27.12.2026, C-7: the portable program stopped scanning when its USB stick was full - the console
is a file on that stick and print() raised."""
import errno
import io
import sys

from wwb_scanner import paths, portable


class Full(io.StringIO):
    def write(self, text):
        raise OSError(errno.ENOSPC, 'No space left on device')

    def flush(self):
        raise OSError(errno.ENOSPC, 'No space left on device')


def test_printing_to_a_full_stick_raises_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, 'logs_dir', lambda create=False: str(tmp_path))
    monkeypatch.setattr(portable.io, 'open', lambda *a, **k: Full())
    with monkeypatch.context() as m:
        m.setattr(sys, 'stdout', None)
        m.setattr(sys, 'stderr', None)
        portable._console_to_file()
        print('tile 1 of 100', flush=True)
        sys.stderr.write('warning\n')
        sys.stdout.flush()
