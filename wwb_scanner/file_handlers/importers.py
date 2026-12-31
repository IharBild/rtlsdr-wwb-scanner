# Copyright (c) 2015-2023 Matthew Reid. Changed since 2026-11-01 by IharBild and contributors, see CHANGELOG.md.
# SPDX-License-Identifier: GPL-2.0-only
import os
import os.path
import json
import logging
import datetime
import re
import struct
import xml.etree.ElementTree as ET

import numpy as np

from wwb_scanner.scan_objects import Spectrum

logger = logging.getLogger(__name__)

# V22.9 (external audit P3-04): points one imported file may have (CSV: lines;
# sdb3: sweeps x points). A full 0.5-1766 MHz scan has ~70 000 points, ~750 000
# at the finest window. V22.14 (SEC-01 / SEC-02 / AUD23-08): 4 million instead
# of 20 - a larger file held the window for half a minute and gigabytes.
MAX_IMPORT_POINTS = 4000000
# V22.11 (external audit P2-CSV1): the largest file that is read at all. A
# full scan is ~2 MB as CSV, ~0.3 MB as sdb3. Anything bigger is refused
# before it is read into memory. V22.14: 128 MB (was 512).
MAX_IMPORT_BYTES = 128 * 1024 * 1024
# V22.14 (SEC-01): sweeps of one sdb3 file (each is a step of a Python loop)
MAX_IMPORT_SWEEPS = 100000
# V22.14: lines of a CSV that are not "frequency,level": after this many, and
# more of them than good ones, the file is not a scan (60 MB of them took 3.6 GB)
MAX_BAD_LINES = 1000
MAX_LINE_CHARS = 1024
# Levels outside this range are not levels (below: "no data")
MIN_LEVEL_DB = -1000.
MAX_LEVEL_DB = 300.
# No receiver scans above this (1 THz). 17.12.2026: one damaged number in a file (1e20) was taken as a
# frequency; the plot then ran to 1e14 MHz, and in a CSV it also changed the unit of all the others
MAX_FREQUENCY_MHZ = 1e6
# Time of a scan, epoch seconds: 1970 .. 2200
MAX_TIMESTAMP = 7.3e9


def valid_timestamp(ts, filename):
    """``ts`` (epoch seconds) when it is a usable time, else None (with a
    warning). 1e30 in a file raised OverflowError (audit AUD23-10)."""
    try:
        ts = float(ts)
    except (TypeError, ValueError, OverflowError):
        ts = float('nan')
    if np.isfinite(ts) and 0 < ts < MAX_TIMESTAMP:
        return ts
    logger.warning('%s: the time of the scan in the file is not usable, ignored',
                   os.path.basename(str(filename)))
    return None


def too_many_points(filename, count=None):
    what = '%d, at most %d' % (count, MAX_IMPORT_POINTS) if count else 'more than %d' % MAX_IMPORT_POINTS
    return ValueError('%s: too many points (%s)' % (os.path.basename(str(filename)), what))


def check_file_size(filename):
    try:
        size = os.path.getsize(filename)
    except OSError as exc:
        raise ValueError('%s: the file can not be read (%s)' % (os.path.basename(str(filename)), exc))
    if size > MAX_IMPORT_BYTES:
        raise ValueError('%s: the file is too large for a scan (%d MB, at most %d MB)'
                         % (os.path.basename(str(filename)), size // (1 << 20), MAX_IMPORT_BYTES >> 20))
    return size


def code_page():
    """The code page of the system (cp1251, cp1250... on Windows), for files that are not UTF-8.

    Python 3.15 starts in UTF-8 mode (PEP 686), where getpreferredencoding() says utf-8 on every
    Windows; getencoding() (3.11+) still names the code page."""
    import locale
    name = locale.getpreferredencoding(False)
    if (name or '').lower().replace('-', '') == 'utf8' and hasattr(locale, 'getencoding'):
        name = locale.getencoding()
    return name or 'latin-1'


def decode_text(raw):
    """V20.8: the text of a scan file whatever program wrote it. UTF-8 first
    (with or without the byte order mark), then the code page of this
    computer (files of older versions of this program, WSM files with
    umlauts), then Latin-1, which reads any byte. Before this a file was read
    in the code page of Windows only: a UTF-8 file failed or was not
    recognised. Line ends become '\n' as in text mode."""
    text = None
    if raw[:2] in (b'\xff\xfe', b'\xfe\xff'):       # V22.14 (AUD23-10): UTF-16
        try:
            return raw.decode('utf-16').replace('\r\n', '\n').replace('\r', '\n')
        except UnicodeDecodeError:
            pass
    for enc in ('utf-8-sig', code_page()):
        try:
            text = raw.decode(enc)
            break
        except (UnicodeDecodeError, LookupError):
            continue
    if text is None:
        text = raw.decode('latin-1')
    return text.replace('\r\n', '\n').replace('\r', '\n')


def text_encoding(head):
    """The encoding of a text file from its first bytes (as decode_text)."""
    import codecs
    if head[:2] in (b'\xff\xfe', b'\xfe\xff'):
        return 'utf-16'
    for enc in ('utf-8-sig', code_page()):
        try:
            codecs.getincrementaldecoder(enc)().decode(head, final=False)
            return enc
        except (UnicodeDecodeError, LookupError):
            continue
    return 'latin-1'


def local_timestamp(dt):
    """Naive local time (as WWB, WSM and our exports write it) -> epoch
    seconds for Spectrum.timestamp_utc."""
    import time as _time
    # V23.2 (audit 06.12.2026, A-3): on Windows mktime raises OSError / OverflowError for dates
    # before 1970 and far in the future (1969-12-31, 0001-01-02, 9999-12-30); a result or ValueError
    try:
        seconds = _time.mktime(dt.timetuple())
    except (OverflowError, OSError) as exc:
        raise ValueError('the date %s cannot be read as a time: %s' % (dt, exc))
    return seconds + dt.microsecond / 1e6


def parse_wsm_time(text):
    """'08-11-2026 02-44-57 PM' (exporters.wsm_time) -> local time, or None."""
    text = (text or '').strip()
    for fmt in ('%d-%m-%Y %I-%M-%S %p', '%d-%m-%Y %H-%M-%S'):
        try:
            if fmt.endswith('%p'):
                parts = text.rsplit(' ', 1)
                if len(parts) != 2 or parts[1].upper() not in ('AM', 'PM'):
                    continue
                d = datetime.datetime.strptime(parts[0], '%d-%m-%Y %I-%M-%S')
                h = d.hour % 12 + (12 if parts[1].upper() == 'PM' else 0)
                return d.replace(hour=h)
            return datetime.datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def parse_sdb3_time(date, time_):
    """sdb3 header 'StartDate' '11/04/2026' and 'StartTime' '14:21:22'
    (local, as exporters.sdb3_bytes and WWB write them) -> local time, or None."""
    try:
        d = datetime.datetime.strptime('%s %s' % (str(date).strip(), str(time_).strip().split('.')[0]),
                                       '%m/%d/%Y %H:%M:%S')
    except (ValueError, TypeError):
        return None
    return d


class BaseImporter(object):
    def __init__(self, **kwargs):
        self.spectrum = Spectrum()
        self.filename = kwargs.get('filename')
    @classmethod
    def import_file(cls, filename):
        if not filename:
            raise ValueError('Open: no file name given')
        ext = os.path.splitext(str(filename))[1].strip('.').lower()
        def find_importer(_cls):
            if getattr(_cls, '_extension', None) == ext:
                return _cls
            for _subcls in _cls.__subclasses__():
                r = find_importer(_subcls)
                if r is not None:
                    return r
            return None
        found = find_importer(BaseImporter)
        if found is None:                                            # V18.1 (audit 3.2)
            raise ValueError('Open: format ".%s" is not supported - use .csv, .sdb2, .sdb3 or .npz' % ext)
        fh = found(filename=filename)
        return fh()
    def __call__(self):
        name = os.path.basename(str(self.filename))
        try:
            self.file_data = self.load_file()
            self.parse_file_data()
            self.check_frequencies()
        except (LookupError, TypeError, AttributeError, ZeroDivisionError,
                OverflowError, MemoryError, RecursionError) as exc:
            # V18.1 (audit 3.3): a damaged file gives one clear message
            # (LookupError: KeyError, IndexError, and an unknown encoding named in an XML file)
            raise self.damaged(name, exc)
        except ValueError as exc:
            # V22.14 (audit FMT-01): also a bare "could not convert string"
            if str(exc).startswith(name):
                raise
            raise self.damaged(name, exc)
        return self.spectrum
    def check_frequencies(self):
        data = getattr(self.spectrum, 'sample_data', None)
        if data is None or not len(data):
            return
        top = float(np.max(data['frequency']))
        if not 0 <= top <= MAX_FREQUENCY_MHZ:
            raise ValueError('a frequency of %g MHz' % top)
    @staticmethod
    def damaged(name, exc):
        return ValueError('%s: the file is damaged or not a supported scan file (%s: %s)'
                          % (name, type(exc).__name__, str(exc)[:200]))
    def load_file(self):
        check_file_size(self.filename)
        with open(self.filename, 'rb') as f:
            raw = f.read()
        return decode_text(raw)
    def parse_file_data(self):
        raise NotImplementedError('Method must be implemented by subclasses')
    def set_local_time(self, dt):
        """The time of the scan from a local date in the file."""
        try:
            ts = local_timestamp(dt)
        except (OverflowError, ValueError, OSError):
            ts = None
        ts = valid_timestamp(ts, self.filename)
        if ts is not None:
            self.spectrum.timestamp_utc = ts

class NumpyImporter(BaseImporter):
    """V22.9 (external audit P3-05, P3-12): the size in the file is checked
    before it is read, no Python objects, and every problem is one clear
    ValueError with the file name (a missing key gave a bare KeyError).
    V22.11 (P2-NPZ1): the values as measured (``raw_dbFS``) and the passes
    of the scan come in too when the file has them (history files, our
    own .npz export); before only the points were read."""
    _extension = 'npz'
    KEYS = ('sample_data', 'raw_dbFS', 'pass_freqs', 'pass_levels', 'pass_times', 'timestamp_utc',
            'counts', 'peak_dbFS', 'device_key', 'sample_rate', 'bits', 'gain', 'marks')
    @staticmethod
    def _marks(stored, name):
        """{key: [mark, ...]} of the ``marks`` entry of the file. A damaged one refuses the file:
        read without them, an overloaded place would look free."""
        if stored is None:
            return {}
        from wwb_scanner.utils.dbstore import MARK_KEYS
        damaged = ValueError('%s: the file is damaged (the marks of the scan)' % name)

        def number(v):
            return isinstance(v, (int, float)) and np.isfinite(v)

        try:
            marks = json.loads(str(np.ravel(stored)[0]))
            if not isinstance(marks, dict):
                raise damaged
            out = {}
            for key in MARK_KEYS:
                value = marks.get(key)
                if value is None:
                    continue
                if not isinstance(value, list) or not all(isinstance(m, dict) for m in value):
                    raise damaged
                if key.endswith('_bands') and not all(number(m.get('lo')) and number(m.get('hi')) for m in value):
                    raise damaged
                out[key] = value
        except (IndexError, ValueError, RecursionError):
            raise damaged
        return out

    def __call__(self):
        from wwb_scanner.utils.numpyjson import load_npz_members
        from wwb_scanner.scan_objects.passes import ScanPasses
        name = os.path.basename(str(self.filename))
        check_file_size(self.filename)                  # V22.14 (SEC-03)
        try:
            arrays = load_npz_members(self.filename, self.KEYS, name, required=('sample_data',))
        except ValueError as exc:
            raise ValueError('%s - the file is damaged or not a scan of this program' % (exc,))
        data = arrays['sample_data']
        if data.dtype.names is None or not {'frequency', 'dbFS'} <= set(data.dtype.names):
            raise ValueError('%s: the file is damaged or not a scan of this program (no frequency/'
                             'dbFS points)' % name)
        if data.ndim != 1 or data.size > MAX_IMPORT_POINTS:
            raise too_many_points(self.filename, data.size)
        counts, raw = arrays.get('counts'), arrays.get('raw_dbFS')
        peak = arrays.get('peak_dbFS')
        try:
            f = np.asarray(data['frequency'], dtype=np.float64)
            y = np.asarray(data['dbFS'], dtype=np.float64)
        except (TypeError, ValueError):
            raise ValueError('%s: the file is damaged or not a scan of this program (frequency/'
                             'dbFS are not numbers)' % name)
        # V22.14 (AUD23-10): inf / nan are not points
        good = np.isfinite(f) & (f >= 0) & (f <= MAX_FREQUENCY_MHZ) & np.isfinite(y) & (y < MAX_LEVEL_DB)
        if not good.all():
            if not good.any():
                raise ValueError('%s: no measured point in the file' % name)
            logger.warning('%s: %d points without a usable frequency or level, left out',
                           name, int((~good).sum()))
            data = data[good]
            if counts is not None and np.shape(counts) == good.shape:
                counts = counts[good]
            if raw is not None and np.shape(raw) == good.shape:
                raw = raw[good]
            if peak is not None and np.shape(peak) == good.shape:
                peak = peak[good]
        marks = self._marks(arrays.get('marks'), name)
        spectrum = self.spectrum
        spectrum.name = name
        for key, value in marks.items():
            setattr(spectrum, key, value)
        spectrum.add_sample_set(data=data)
        # V22.13: the time of the scan and the weights of the points
        ts = arrays.get('timestamp_utc')
        if ts is not None and np.size(ts) == 1:
            ts = valid_timestamp(np.ravel(ts)[0], self.filename)
            if ts is not None:
                spectrum.timestamp_utc = ts
        if counts is not None:
            spectrum.sample_data.set_counts(counts)
        if peak is not None:
            spectrum.sample_data.set_peak_dbFS(peak)      # V23.5 (DSP-2); ignored when the size differs
        from wwb_scanner.scan_objects import receiver_info
        spectrum.receiver_info = receiver_info.from_arrays(arrays)      # V23
        if raw is not None:
            raw = np.asarray(raw, dtype=np.float64)
            if raw.ndim == 1 and raw.shape == (spectrum.sample_data.size,):
                spectrum.raw_dbFS = raw
            else:
                logger.warning('%s: raw_dbFS of %s values for %d points, not used',
                               name, raw.shape, spectrum.sample_data.size)
        if {'pass_freqs', 'pass_levels', 'pass_times'} <= set(arrays):
            try:
                pf = np.asarray(arrays['pass_freqs'], dtype=np.float64)
                pl = np.asarray(arrays['pass_levels'], dtype=np.float64)
                pt = np.asarray(arrays['pass_times'], dtype=np.float64)
                if pl.ndim != 2 or pf.ndim != 1 or pl.shape[1] != pf.size or pt.shape != (pl.shape[0],):
                    raise ValueError('shapes %s %s %s' % (pf.shape, pl.shape, pt.shape))
                spectrum.passes = ScanPasses.from_arrays(
                    {'pass_freqs': pf, 'pass_levels': pl, 'pass_times': pt})
            except (ValueError, TypeError) as exc:
                logger.warning('%s: the passes of the scan are damaged, not used (%s)', name, exc)
        return spectrum


def mhz_divisor(freqs):
    """What turns the frequencies of a CSV into MHz. WWB files hold kHz
    (470000), our older files MHz (470.0), some programs Hz. The TOP value
    decides (the lowest can be 0): no scan goes above 3 GHz here, so a top
    of 3000 or more is kHz (V22.14, FMT-06: was 10000, a kHz file below
    10 MHz was read as 5-9 GHz), and 10 million or more is Hz (AUD23-10)."""
    top = float(np.max(freqs)) if np.size(freqs) else 0.
    if top >= 1e7:
        return 1e6
    return 1000. if top >= 3000. else 1.


class CSVImporter(BaseImporter):
    """V22.14: read line by line (a large file of other lines no longer fills
    the memory). Also ``;`` between the columns (then ``,`` may be the
    decimal sign), UTF-16, and frequencies in Hz, kHz or MHz."""
    delimiter_char = ','
    _extension = 'csv'
    def load_file(self):
        check_file_size(self.filename)
        with open(self.filename, 'rb') as f:
            return text_encoding(f.read(1 << 16))
    def lines(self):
        """(line number, stripped text) of the non-empty lines; a line longer
        than MAX_LINE_CHARS is cut (it is not a scan line)."""
        count = 0
        with open(self.filename, 'r', encoding=self.file_data, errors='replace') as fh:
            n = 0
            while True:
                line = fh.readline(MAX_LINE_CHARS)
                if not line:
                    return
                n += 1
                while len(line) == MAX_LINE_CHARS and not line.endswith('\n'):
                    more = fh.readline(MAX_LINE_CHARS)
                    if not more:
                        break
                    if more.endswith('\n'):
                        line = line[:40] + '\n'
                        break
                text = line.strip().lstrip('\ufeff')
                if text:
                    # V22.11 (P2-CSV1), V22.14: a limit on all lines, good or not
                    count += 1
                    if count > MAX_IMPORT_POINTS + 100:
                        raise too_many_points(self.filename)
                    yield n, text
                else:
                    yield n, ''
    def parse_file_data(self):
        spectrum = self.spectrum
        spectrum.name = os.path.basename(self.filename)
        name = os.path.basename(self.filename)
        for _, text in self.lines():
            if text:
                if text.startswith('Receiver;'):
                    return self.parse_wsm()
                break
        bad = [0, None]            # how many, the first one
        good = [0]
        def iter_values():
            for n, line in self.lines():
                if not line:
                    continue
                try:
                    # V23.4 (expert review ARCH-17): also a tab between the columns, and quotes round the numbers
                    if '"' in line:
                        line = line.replace('"', '')
                    if ';' in line or '\t' in line:
                        parts = [x.strip().replace(',', '.') for x in line.split(';' if ';' in line else '\t')]
                        if len(parts) == 3 and not parts[2]:
                            parts = parts[:2]
                    else:
                        parts = line.split(',')
                    if len(parts) != 2:
                        raise ValueError(line)
                    f, v = float(parts[0]), float(parts[1])
                    # V22.9 (external audit P3-07): nan / inf are not levels;
                    # V22.14: nor are negative frequencies or absurd levels
                    if not (np.isfinite(f) and f >= 0 and MIN_LEVEL_DB <= v <= MAX_LEVEL_DB):
                        raise ValueError(line)
                except ValueError:
                    bad[0] += 1
                    if bad[1] is None:
                        bad[1] = (n, line[:40])
                    if bad[0] > MAX_BAD_LINES and bad[0] > good[0]:
                        raise ValueError('%s: no scan data found: most lines are not "frequency,'
                                         'level" (first: line %d %r)' % ((name,) + bad[1]))
                    continue
                if good[0] >= MAX_IMPORT_POINTS:
                    raise too_many_points(self.filename)
                good[0] += 1
                yield f
                yield v
        a = np.fromiter(iter_values(), dtype=np.float64)
        if bad[0]:
            logger.warning('%s: %d lines skipped (first: line %d %r)',
                           self.filename, bad[0], bad[1][0], bad[1][1])
        if a.size < 4:
            raise ValueError('%s: no scan data found (expected lines like "470000,-95.5")'
                             % (name,))
        freqs = a[::2]
        dB = a[1::2]
        # V23.1.1: -140 is the no-data value our Shure CSV (and WWB) writes in a gap
        from wwb_scanner.file_handlers.exporters import NO_DATA_DB
        measured = dB > NO_DATA_DB
        if not measured.all():
            freqs, dB = freqs[measured], dB[measured]
            if freqs.size < 2:
                raise ValueError('%s: no scan data found (only no-data values)' % (name,))
        spectrum.add_sample_set(frequency=freqs / mhz_divisor(freqs), dbFS=dB)

    # V19: Sennheiser WSM scan (receiver scans, or ours). WSM levels are dB
    # above the receiver's noise floor; they are shown on our dBFS axis as
    # WSM_FLOOR_DBFS + level / scale, so a WSM scan lies over an RTL-SDR scan
    # of the same band (the shape is what can be compared, not the absolute level).
    WSM_FLOOR_DBFS = -100.
    def parse_wsm(self):
        from wwb_scanner.file_handlers.exporters import WSM_LEVEL_SCALE
        name = os.path.basename(self.filename)
        header, cols, li = [], None, None
        freqs, levels = [], []
        for _, l in self.lines():
            if cols is None:
                if l.startswith('Frequency;'):
                    cols = l.split(';')
                    if 'RF level' not in cols:
                        raise ValueError('%s: WSM file without an "RF level" column' % name)
                    li = cols.index('RF level')
                elif len(header) < 200:
                    header.append(l)
                continue
            if not l:
                break                       # the data block ends at the first empty line
            parts = l.split(';')
            try:
                f, v = float(parts[0]), float(parts[li])
            except (ValueError, IndexError):
                continue
            if not (np.isfinite(f) and f >= 0 and MIN_LEVEL_DB <= v <= MAX_LEVEL_DB):
                continue
            freqs.append(f)
            levels.append(v)
            if len(freqs) > MAX_IMPORT_POINTS:
                raise too_many_points(self.filename)
        if cols is None:
            raise ValueError('%s: WSM file without the "Frequency;..." line' % name)
        if len(freqs) < 2:
            raise ValueError('%s: no scan data in the WSM file' % name)
        # V22.11: the time of the scan from the "Date/Time;" line (WSM writes
        # '08-11-2026 02-44-57 PM'); before, an imported scan got the time
        # of the import
        for l in header:
            if l.startswith('Date/Time;'):
                dt = parse_wsm_time(l.split(';', 1)[1])
                if dt is not None:
                    self.set_local_time(dt)
                else:
                    logger.warning('%s: date %r not understood', self.filename, l)
                break
        first = header[0] if header else ''
        receiver = first.split(';', 1)[1].strip()[:60] if ';' in first else ''
        self.spectrum.name = '%s (WSM%s)' % (os.path.basename(self.filename), ', ' + receiver if receiver else '')
        dbFS = self.WSM_FLOOR_DBFS + np.asarray(levels, dtype=np.float64) / WSM_LEVEL_SCALE
        self.spectrum.add_sample_set(frequency=np.asarray(freqs, dtype=np.float64) / 1000., dbFS=dbFS)


class BaseWWBImporter(BaseImporter):
    def load_file(self):
        # V17.1 (security): WWB files never carry a DTD. A DTD with entities
        # can blow a few KB up to gigabytes ("XML bomb") on the expat of
        # Python 3.7 and hang the program, so such files are refused.
        check_file_size(self.filename)
        with open(self.filename, 'rb') as f:
            data = f.read()
        refuse = ValueError('%s: XML with a DTD / entity declarations is not a WWB file and is not '
                            'accepted (security)' % os.path.basename(self.filename))
        if re.search(br'<!\s*(DOCTYPE|ENTITY)', data, re.IGNORECASE):
            raise refuse
        # V22.9 (external audit P3-06): the bytes of a UTF-16 file do not show
        # "<!DOCTYPE"; expat reads the file in its own encoding and stops at
        # the first declaration, before any entity is expanded
        from xml.parsers import expat
        pre = expat.ParserCreate()

        def no_dtd(*args):
            raise refuse
        pre.StartDoctypeDeclHandler = no_dtd
        pre.EntityDeclHandler = no_dtd
        try:
            pre.Parse(data, True)
        except expat.ExpatError as exc:
            raise ValueError('%s: not a WWB file (XML error: %s)' % (os.path.basename(self.filename), exc))
        return ET.ElementTree(ET.fromstring(data))

class WWBImporter(BaseWWBImporter):
    _extension = 'sdb2'
    grid_in_data_set = False
    def parse_file_data(self):
        spectrum = self.spectrum
        root = self.file_data.getroot()
        color = root.get('color')
        if color is not None:
            spectrum.color = spectrum.color.from_hex(color)
        name = root.get('name')
        if name is not None:
            spectrum.name = name
        freq_set = root.find('*/freq_set')
        # every <data_set> is one sweep of the file (audit 22.12.2026, B-8: only the first was read)
        data_sets = root.findall('*/data_set')
        data_set = data_sets[0] if data_sets else None
        if data_set is None or (freq_set is None and not self.grid_in_data_set):
            raise ValueError('%s: the file is damaged or not a supported scan file (no frequency '
                             'or data set)' % os.path.basename(self.filename))
        if freq_set is not None and len(freq_set) > MAX_IMPORT_POINTS:
            raise too_many_points(self.filename, len(freq_set))
        ts = data_set.get('date_time')
        if ts is not None:
            try:
                ts = valid_timestamp(float(ts) / 1000., self.filename)
            except ValueError:
                ts = valid_timestamp(ts, self.filename)
            if ts is not None:
                spectrum.timestamp_utc = ts
        elif root.get('date') and root.get('time'):
            # WWB 7.9 writes 'Wed Nov 4 2026' and '14:21:22.182'
            dt_str = ' '.join([root.get('date'), root.get('time').split('.')[0]])
            try:
                # V22.11: the date and time are local (as WWB writes them), not UTC
                self.set_local_time(datetime.datetime.strptime(dt_str, '%a %b %d %Y %H:%M:%S'))
            except ValueError:
                logger.warning('%s: date %r not understood', self.filename, dt_str)
        else:
            logger.warning('%s: the file has no date of the scan', self.filename)
        # V22.9 (external audit P3-18): a point without data (no_data_value,
        # -140 in the files of WWB and of this program) is a gap, not a level
        nodata = root.find('data_sets')
        nodata = nodata.get('no_data_value') if nodata is not None else None
        parts, total = [], 0
        for one in data_sets:
            total += len(one)         # all <v> of all sets, before any array is built
            if total > MAX_IMPORT_POINTS:
                raise too_many_points(self.filename, total)
            parts.append(self._one_data_set(freq_set, one, nodata))
        freqs = np.concatenate([f for f, _ in parts])
        dB = np.concatenate([v for _, v in parts])
        if not freqs.size:
            raise ValueError('%s: no measured point in the file' % os.path.basename(self.filename))
        if len(parts) > 1:
            # peak hold, as for the sweeps of a .sdb3: the maximum of each frequency (compared in whole Hz)
            keys, index = np.unique(np.round(freqs * 1e6).astype(np.int64), return_inverse=True)
            peak = np.full(keys.size, -np.inf)
            np.maximum.at(peak, index, dB)
            first = np.zeros(keys.size)
            first[index[::-1]] = freqs[::-1]
            freqs, dB = first, peak
        spectrum.add_sample_set(frequency=freqs, dbFS=dB)

    def _one_data_set(self, freq_set, data_set, nodata):
        """(MHz, level) of the measured points of one <data_set>."""
        # V22.14 (FMT-02): the unit of the frequencies the file names
        unit = str(data_set.get('freq_units') or 'KHz').strip().lower()
        div = {'khz': 1000., 'mhz': 1., 'hz': 1e6}.get(unit)
        if div is None:
            raise ValueError('%s: frequency unit %r is not supported'
                             % (os.path.basename(self.filename), unit[:20]))
        if freq_set is not None:
            freqs = np.fromiter((float(t.text) for t in freq_set), dtype=np.float64) / div
        else:
            freqs = self.grid_from_data_set(data_set, div)
        dB = np.fromiter((float(t.text) for t in data_set), dtype=np.float64)
        n = min(freqs.size, dB.size)
        freqs, dB = freqs[:n], dB[:n]
        keep = np.isfinite(freqs) & (freqs >= 0) & (dB >= MIN_LEVEL_DB) & (dB <= MAX_LEVEL_DB)
        if nodata is not None:
            try:
                keep &= dB > float(nodata) + 0.05
            except ValueError:
                pass
        return freqs[keep], dB[keep]


class WWBLegacyImporter(WWBImporter):
    """V23.1.1: .sdb, the XML scan file of WWB 7 without <freq_set>: the grid
    is start_freq / stop_freq / step_freq of the <data_set>, the file holds
    only the <v> levels (a gap is no_data_value, -140)."""
    _extension = 'sdb'
    grid_in_data_set = True
    def grid_from_data_set(self, data_set, div):
        name = os.path.basename(self.filename)
        try:
            lo, hi, step = (float(data_set.get(k)) for k in ('start_freq', 'stop_freq', 'step_freq'))
        except (TypeError, ValueError):
            raise ValueError('%s: the data set has no start_freq / stop_freq / step_freq' % name)
        if not (np.isfinite(lo) and np.isfinite(hi) and np.isfinite(step)) or step <= 0 or hi < lo:
            raise ValueError('%s: frequency range %r - %r is not valid' % (name, lo, hi))
        count = int(round((hi - lo) / step)) + 1
        if count > MAX_IMPORT_POINTS:
            raise too_many_points(self.filename, count)
        return (lo + step * np.arange(count)) / div


class WWB3Importer(BaseImporter):
    """Shure WWB 7 scan file (.sdb3): JSON header, binary sweeps (big-endian),
    see exporters.sdb3_bytes. Several sweeps -> peak hold (maximum per point),
    like WWB shows a scan made with a Shure receiver."""
    _extension = 'sdb3'
    def load_file(self):
        check_file_size(self.filename)
        with open(self.filename, 'rb') as f:
            return f.read()
    def parse_file_data(self):
        import json
        from wwb_scanner.file_handlers.exporters import _crc16_arc_np
        b = self.file_data
        if not b.startswith(b'//@ShureScan'):
            raise ValueError('%s: not a WWB sdb3 file' % os.path.basename(self.filename))
        name = os.path.basename(self.filename)
        i = b.find(b'@Binary:')
        if i < 0:
            raise ValueError('%s: the sdb3 file has no data part (@Binary:)' % name)
        # V22.13: a damaged header names the file (was a bare JSON error)
        try:
            header = json.loads(b[len(b'//@ShureScan'):i].decode('utf-8'))
        except (ValueError, UnicodeDecodeError) as exc:
            raise ValueError('%s: the header of the sdb3 file is damaged (%s)' % (name, exc))
        if not isinstance(header, dict):
            raise ValueError('%s: the header of the sdb3 file is damaged' % name)
        j = b.rfind(b'@Extended:')
        body = memoryview(b)[i + len(b'@Binary:'):j if j > i else len(b)]     # no copy
        width = int(header.get('BitWidth', 16)) // 8
        if width not in (1, 2, 4):                                    # V18.1 (audit 3.3)
            raise ValueError('%s: BitWidth %r is not supported'
                             % (os.path.basename(self.filename), header.get('BitWidth')))
        dtype = {1: '>i1', 2: '>i2', 4: '>i4'}[width]
        scale = float(header.get('Scale Factor', 1))
        if scale == 0:
            scale = 1.
        if not (np.isfinite(scale) and scale > 0):                 # V22.14 (AUD23-10)
            raise ValueError('%s: Scale Factor %r is not valid' % (name, header.get('Scale Factor')))
        nodata = header.get('NoDataValue')
        if nodata is not None:
            nodata = float(nodata)
        layout, freqs = [], []
        total = 0
        for item in header['BinarySchema']:
            if 'Curve' in item:
                n = 0
                for r in item['Curve']['FreqRanges']:
                    # V22.9 (external audit P3-04): the number of points is
                    # checked before the grid is made
                    lo, hi, step = float(r['StartFreq']), float(r['EndFreq']), float(r['StepFreq'])
                    if not (np.isfinite(lo) and np.isfinite(hi) and np.isfinite(step)) or \
                            step <= 0 or hi < lo:
                        raise ValueError('%s: frequency range %r is not valid'
                                         % (os.path.basename(self.filename), r))
                    count = int((hi - lo) / step) + 1
                    total += count
                    if total > MAX_IMPORT_POINTS:
                        raise too_many_points(self.filename, total)
                    f = np.arange(lo, hi + step / 2., step)
                    freqs.append(f)
                    n += f.size
                layout.append(('curve', n * width))
            else:
                size = int(item['Bytes'])
                if not 0 <= size <= 1 << 20:
                    raise ValueError('%s: a sweep field of %d bytes is not valid'
                                     % (os.path.basename(self.filename), size))
                layout.append((item.get('DataValue'), size))
        rec = sum(size for _, size in layout)
        if rec <= 0:
            raise ValueError('%s: empty sweep layout' % os.path.basename(self.filename))
        if len(body) % rec:
            logger.warning('%s: %d bytes at the end do not make a whole sweep, ignored',
                           os.path.basename(self.filename), len(body) % rec)
        nsweeps = len(body) // rec
        if nsweeps < 1:
            raise ValueError('%s: no sweeps' % os.path.basename(self.filename))
        curve_bytes = sum(size for what, size in layout if what == 'curve')
        if curve_bytes == 0:
            raise ValueError('%s: the sdb3 file has no curve' % name)
        # V22.14 (SEC-01): sweeps x points is checked BEFORE the sweeps are
        # read (8 MB of 1-point sweeps took 1.5 GB)
        if nsweeps * max(total, 1) > MAX_IMPORT_POINTS:
            raise too_many_points(self.filename, nsweeps * max(total, 1))
        if nsweeps > MAX_IMPORT_SWEEPS:
            raise ValueError('%s: too many sweeps (%d, at most %d)' % (name, nsweeps, MAX_IMPORT_SWEEPS))
        bad_crc = 0
        crc_at = mark_at = None
        off = 0
        for what, size in layout:
            if what == 'crc16' and size == 2:
                crc_at = off
            if what == 'start-of-sweep' and size == 4:
                mark_at = off
            off += size
        # V22.14 (fmt-06): with a damaged "@Extended:" its text was read as
        # sweeps; a sweep starts with "@Swp" when the first one does
        marked = mark_at is not None and bytes(body[mark_at:mark_at + 4]) == b'@Swp'
        peak, read = None, 0
        for k in range(nsweeps):
            pos = k * rec
            if marked and bytes(body[pos + mark_at:pos + mark_at + 4]) != b'@Swp':
                logger.warning('%s: the data after sweep %d is not a sweep, ignored', name, k)
                break
            # V22.11 (external audit P3-11): CRC-16/ARC of each sweep (from
            # "@Swp" to the last value), the same sum WWB 7.9 writes
            # (tests/reference/wwb79_sdb3_from_our_sdb2.sdb3). A wrong sum is
            # reported, the sweep is still read: WWB 7.9 itself does not check it.
            if crc_at is not None:
                want = struct.unpack('>H', body[pos + crc_at:pos + crc_at + 2])[0]
                if _crc16_arc_np(bytes(body[pos:pos + crc_at])) != want:
                    bad_crc += 1
            parts = []
            for what, size in layout:
                if what == 'curve':
                    parts.append(np.frombuffer(body[pos:pos + size], dtype=dtype).astype(np.float64))
                pos += size
            sweep = np.concatenate(parts)
            if nodata is not None:
                # V22.14 (FMT-05): also a NoDataValue that is not a whole number
                sweep[np.abs(sweep - nodata) <= 0.5001] = np.nan
            # maximum over the sweeps as they are read (not all of them in memory)
            peak = sweep if peak is None else np.fmax(peak, sweep)
            read += 1
        if peak is None:
            raise ValueError('%s: no sweeps' % name)
        nsweeps = read
        if bad_crc:
            logging.getLogger('wwb_scanner.status').warning(
                '%s: check sum wrong in %d of %d sweeps - the file may be damaged',
                name, bad_crc, nsweeps)
        self.bad_crc = bad_crc
        # V22.9 (external audit P3-18): a point without data in every sweep
        # is a gap (before: -140 dB, a level that was never measured)
        with np.errstate(over='ignore', invalid='ignore'):
            dB = peak / scale
        dB[~((dB >= MIN_LEVEL_DB) & (dB <= MAX_LEVEL_DB))] = np.nan
        # V23.1.1: WWB re-saves a gap as the raw value -140 although the header
        # says NoDataValue -1400 (checked on WWB's own re-save, 04.12.2026).
        # -140 dB (or less) is the "no data" level of every WWB format.
        from wwb_scanner.file_handlers.exporters import NO_DATA_DB
        with np.errstate(invalid='ignore'):
            dB[dB <= NO_DATA_DB + 0.05] = np.nan
        has = np.isfinite(dB)
        f_khz = np.concatenate(freqs)
        if f_khz.size != dB.size:
            raise ValueError('%s: the sweep does not fit the frequency ranges'
                             % os.path.basename(self.filename))
        if not has.any():
            raise ValueError('%s: no measured point in the file' % os.path.basename(self.filename))
        f_khz, dB = f_khz[has], dB[has]
        unit = str(header.get('FreqUnits', 'KHz')).lower()
        f_mhz = f_khz / {'khz': 1000., 'mhz': 1., 'hz': 1e6}.get(unit, 1000.)
        spectrum = self.spectrum
        spectrum.name = str(header.get('Title') or os.path.basename(self.filename))[:200]
        if header.get('StartDate') and header.get('StartTime'):
            dt = parse_sdb3_time(header.get('StartDate'), header.get('StartTime'))
            if dt is not None:
                self.set_local_time(dt)
            else:
                logger.warning('%s: date %r %r not understood', self.filename,
                               header.get('StartDate'), header.get('StartTime'))
        if nsweeps > 1:
            logger.info('%s: %d sweeps, peak hold used', self.filename, nsweeps)
        spectrum.add_sample_set(frequency=f_mhz, dbFS=dB)
