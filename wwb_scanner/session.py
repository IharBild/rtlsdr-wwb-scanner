"""V23.1: a measurement session in one file.

A session is several scans of the history with the name of the venue and
notes, in one file that can be copied to another computer and opened there.
The file (``.wwbsession``) is a plain zip:

- ``session.json``: the card (format, venue, notes, date, and for every scan
  its name, time, step, colour, clean-scan info, marks, scan settings, the
  range and the number of points; the name of its points file);
- ``scans/<file>.npz``: the points file of every scan as the history keeps it
  (points, values as measured, passes, receiver), so nothing is lost.

``save`` writes the file whole or not at all. ``load`` adds the scans to the
history as NEW scans (new numbers; what is in the history is never changed or
replaced) and does it all or nothing as far as the file can be checked: every
scan is read and checked before the first one is added. The file comes from
outside, so names are plain file names, sizes are checked before reading and
arrays are read the way the history reads them (utils/dbstore.read_points).

No Qt here: the window only calls these functions.
"""
import datetime
import logging
import os
import shutil
import tempfile
import zipfile
import zlib

from wwb_scanner.utils import dbstore, numpyjson

logger = logging.getLogger(__name__)

FORMAT = 1
CARD = 'session.json'
MAX_CARD_BYTES = 4 * 1024 * 1024
MAX_SCANS = 200
MAX_POINTS_BYTES = numpyjson.MAX_NPZ_TOTAL_BYTES      # one points file
MAX_TOTAL_BYTES = 2 * 1024 * 1024 * 1024
MAX_TEXT = 100000                                      # venue / notes, characters

# the fields of a history record that go into the card (the number of the scan, the number of
# its settings in this computer's history and the name of its points file do not)
RECORD_KEYS = ('name', 'color', 'timestamp_utc', 'step_size', 'pass_view', 'cleanup', 'marks')


def _store(store):
    return store or dbstore.db_store


def _text(value, what):
    if not isinstance(value, str):
        raise ValueError('%s must be text' % what)
    if len(value) > MAX_TEXT:
        raise ValueError('%s is too long (%d characters at most)' % (what, MAX_TEXT))
    return value


def _range(sample_data):
    f = sample_data.data['frequency']
    if not f.size:
        return None, None, 0
    return float(f.min()), float(f.max()), int(f.size)


def save(path, eids, venue='', notes='', store=None):
    """Write the scans ``eids`` of the history into the session file ``path``
    (the file is replaced whole; on any error no file is left). Returns the path."""
    store = _store(store)
    venue = _text(venue, 'venue')
    notes = _text(notes, 'notes')
    eids = list(eids or [])
    if not eids:
        raise ValueError('a session has no scans: choose at least one')
    if len(eids) > MAX_SCANS:
        raise ValueError('too many scans for one session (%d at most)' % MAX_SCANS)
    if len(set(eids)) != len(eids):
        raise ValueError('a scan is named twice')
    records = store.get_all_scans()
    scans, files = [], []
    for n, eid in enumerate(eids, 1):
        rec = records.get(eid)
        if rec is None:
            raise ValueError('scan %s is not in the history' % (eid,))
        name = rec.get('sample_data_file')
        if not store._safe_name(name):
            raise ValueError('scan %s can not be saved: it has no points file' % (eid,))
        src = os.path.join(store.scans_dir, name)
        try:
            points = store.read_points(src, 'scan %s, points file %s' % (eid, name), eid)
        except dbstore.PointsError as exc:
            raise ValueError('scan %s can not be saved: %s' % (eid, exc))
        lo, hi, count = _range(points['sample_data'])
        card = {k: rec[k] for k in RECORD_KEYS if rec.get(k) is not None}
        cfg = store.get_scan_config(eid=rec['scan_config_eid']) if rec.get('scan_config_eid') else None
        if cfg is not None:
            cfg = dict(cfg)
            cfg.pop('eid', None)
            card['scan_config'] = cfg
        member = 'scan_%03d.npz' % n
        card.update(file=member, start_mhz=lo, end_mhz=hi, points=count)
        scans.append(card)
        files.append((member, src))
    card = {'format': FORMAT, 'venue': venue, 'notes': notes, 'scans': scans,
            'created_utc': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'program': _program()}
    text = numpyjson.dumps(card, indent=1)
    folder = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=os.path.basename(path) + '.', suffix='.tmp')
    try:
        with os.fdopen(fd, 'wb') as fh:
            with zipfile.ZipFile(fh, 'w') as z:
                z.writestr(CARD, text.encode('utf-8'), compress_type=zipfile.ZIP_DEFLATED)
                for member, src in files:
                    # the points files are compressed already
                    z.write(src, 'scans/' + member, compress_type=zipfile.ZIP_STORED)
            fh.flush()
            os.fsync(fh.fileno())
        dbstore._replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    logger.info('session saved: %s (%d scans, venue %r)', path, len(scans), venue)
    return path


def _program():
    try:
        import wwb_scanner
        return 'wwb_scanner %s' % wwb_scanner.__version__
    except Exception:
        return 'wwb_scanner'


# what zipfile and zlib raise for a damaged archive while a member is found and read (17.12.2026:
# only an archive that did not open at all gave the promised ValueError)
_DAMAGED = (zipfile.BadZipFile, zipfile.LargeZipFile, zlib.error, EOFError, OSError,
            NotImplementedError, RuntimeError)


def _damaged(path, exc):
    return ValueError('%s: the session file is damaged (%s)' % (os.path.basename(str(path)), exc))


def _open(path):
    try:
        return zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError, NotImplementedError) as exc:
        raise ValueError('%s is not a session file of this program (%s)'
                         % (os.path.basename(str(path)), exc))


def _read_card(z, path):
    try:
        item = z.getinfo(CARD)
    except KeyError:
        raise ValueError('%s is not a session file: there is no %s inside' % (os.path.basename(str(path)), CARD))
    if item.file_size > MAX_CARD_BYTES:
        raise ValueError('the card of the session is too big (not a session of this program)')
    raw = z.read(CARD)
    if len(raw) > MAX_CARD_BYTES:
        raise ValueError('the card of the session is too big (not a session of this program)')
    try:
        card = numpyjson.loads(raw.decode('utf-8'))
    except (ValueError, TypeError, UnicodeDecodeError) as exc:
        raise ValueError('the card of the session can not be read: %s' % exc)
    if not isinstance(card, dict) or not isinstance(card.get('scans'), list):
        raise ValueError('the card of the session is not a session card')
    fmt = card.get('format')
    if not isinstance(fmt, int) or isinstance(fmt, bool) or fmt < 1:
        raise ValueError('the card of the session has no format number')
    if fmt > FORMAT:
        raise ValueError('this session was saved by a newer version of the program (format %s, '
                         'this one reads up to %s): update the program' % (fmt, FORMAT))
    if len(card['scans']) > MAX_SCANS:
        raise ValueError('too many scans in the session (%d at most)' % MAX_SCANS)
    for key in ('venue', 'notes'):
        card[key] = _text(card.get(key, ''), key)
    return card


def info(path):
    """The card of the session file ``path`` without opening its scans:
    venue, notes, created_utc and the list of scans (name, timestamp_utc,
    start_mhz, end_mhz, points)."""
    with _open(path) as z:
        try:
            card = _read_card(z, path)
        except _DAMAGED as exc:
            raise _damaged(path, exc)
    scans = []
    for s in card['scans']:
        if not isinstance(s, dict):
            raise ValueError('the card of the session is not a session card')
        scans.append({k: s.get(k) for k in ('name', 'timestamp_utc', 'start_mhz', 'end_mhz', 'points')})
    return {'venue': card['venue'], 'notes': card['notes'], 'created_utc': card.get('created_utc'),
            'scans': scans}


def _extract(z, member, dst, budget):
    """Copy one member to ``dst``; the size is checked from the header and
    again while copying (a header can lie). ``budget``: bytes left in total."""
    item = z.getinfo(member)
    limit = min(MAX_POINTS_BYTES, budget)
    if item.file_size > limit:
        raise ValueError('%s is too big (not a scan of this program)' % member)
    n = 0
    with z.open(item) as src, open(dst, 'wb') as out:
        while True:
            chunk = src.read(1 << 20)
            if not chunk:
                break
            n += len(chunk)
            if n > limit:
                raise ValueError('%s is too big (not a scan of this program)' % member)
            out.write(chunk)
    return n


def _forget(store, eids):
    """Takes scans that this call added out of the history again (best effort)."""
    try:
        table = store.scan_db.table('scans_performed')
        files = []
        for eid in eids:
            rec = table.get(doc_id=eid) if hasattr(table, 'get') else None
            if rec and rec.get('sample_data_file'):
                files.append(rec['sample_data_file'])
        dbstore.remove_ids(table, list(eids))
        for name in files:
            try:
                os.remove(os.path.join(store.scans_dir, name))
            except OSError:
                pass
    except Exception:
        logger.exception('could not take the scans of a failed session open out of the history')


def load(path, store=None):
    """Add the scans of the session file ``path`` to the history as new scans.
    Returns {'venue', 'notes', 'created_utc', 'eids'} (the new numbers, in the order of the
    file). A damaged file or scan: ValueError, nothing is added."""
    from wwb_scanner.scan_objects.spectrum import Spectrum
    store = _store(store)
    tmpdir = tempfile.mkdtemp(prefix='wwbsession-')
    try:
        try:
            with _open(path) as z:
                card = _read_card(z, path)
                names = set(z.namelist())
                budget = MAX_TOTAL_BYTES
                spectra = []
                for n, rec in enumerate(card['scans'], 1):
                    label = 'scan %d (%s)' % (n, rec.get('name') if isinstance(rec, dict) else '?')
                    if not isinstance(rec, dict):
                        raise ValueError('the card of the session is not a session card')
                    file = rec.get('file')
                    if not store._safe_name(file) or not str(file).endswith('.npz'):
                        raise ValueError('%s: the points file name %r is not a plain file name' % (label, file))
                    member = 'scans/' + file
                    if member not in names:
                        raise ValueError('%s: %s is not in the file' % (label, member))
                    local = os.path.join(tmpdir, file)
                    budget -= _extract(z, member, local, budget)
                    try:
                        points = store.read_points(local, '%s, %s' % (label, file))
                    except dbstore.PointsError as exc:
                        raise ValueError('%s can not be opened: %s' % (label, exc))
                    spectra.append(_spectrum(Spectrum, rec, points, label))
        except _DAMAGED as exc:
            raise _damaged(path, exc)
        eids = []
        try:
            for sp in spectra:
                eids.append(sp.save_to_dbstore(store))
        except Exception:
            # 17.12.2026 (expert review ARCH-10): all or nothing; the scans added so far go out of the history again
            _forget(store, eids)
            raise
        logger.info('session opened: %s (%d scans)', path, len(eids))
        return {'venue': card['venue'], 'notes': card['notes'],
                'created_utc': card.get('created_utc'), 'eids': eids}
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def _spectrum(Spectrum, rec, points, label):
    """The Spectrum of a card entry and the fields read from its points file."""
    data = {k: rec[k] for k in RECORD_KEYS if rec.get(k) is not None}
    if not isinstance(data.get('name', ''), str):
        raise ValueError('%s: the name is not text' % label)
    ts = data.get('timestamp_utc')
    if ts is not None and (isinstance(ts, bool) or not isinstance(ts, (int, float))):
        raise ValueError('%s: the time of the scan is not a number' % label)
    data.update(points)
    color = data.get('color')
    if isinstance(color, dict):     # F-8: a wrong value here broke the export of the scan later
        if not all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in color.values()):
            raise ValueError('%s: the colour is not a colour' % label)
    cfg = rec.get('scan_config')
    try:
        if isinstance(cfg, dict):
            from wwb_scanner.scanner.config import ScanConfig
            cfg = dict(cfg)
            cfg.pop('eid', None)
            data['scan_config'] = ScanConfig(cfg)
        sp = Spectrum.from_json(data)
    except Exception as exc:
        raise ValueError('%s can not be opened: %s' % (label, exc))
    sp.eid = None                            # a new scan of this history
    return sp
