"""Own frequencies from the files of Shure Wireless Workbench and Sennheiser
WSM: a show (.shw), a coordination workspace (.cws), the CSV of a coordination
report, a WSM project (.wsm) and a plain list. No Qt.

Neither maker publishes these formats. What is read where follows
stoatworks-labs/wsm-wwb-bridge (WWB 7.8.2.63, WSM 4.9.0.13):

    Copyright (c) 2026 Stoatworks Labs - MIT License
    Permission is hereby granted, free of charge, to any person obtaining a
    copy of this software and associated documentation files (the "Software"),
    to deal in the Software without restriction, including without limitation
    the rights to use, copy, modify, merge, publish, distribute, sublicense,
    and/or sell copies of the Software, and to permit persons to whom the
    Software is furnished to do so, subject to the following conditions: The
    above copyright notice and this permission notice shall be included in all
    copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED
    "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT
    NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR
    PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT
    HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN
    ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN
    CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

Added here: <context_role> 7 is a coordinated frequency and 9 a backup one (on
the sample files of RFutils the numbers agree with the printed report), and the
spacings of the compatibility profiles. A list is never guessed into one: the
file is returned as groups, and the user chooses.
"""
import csv
import io
import math
import os
import re
import xml.etree.ElementTree as ET

from wwb_scanner import coordination

MAX_BYTES = 20 * 1024 * 1024
SPACING_KEYS = ('ch_ch', 'imd_2t3o', 'imd_2t5o', 'imd_2t7o', 'imd_2t9o', 'imd_3t3o')
_ROLES = {'7': 'coordinated', '9': 'backup'}
_MHZ_CELL = re.compile(r'^\s*([\d]+(?:[.,]\d+)?)\s*MHz\s*$', re.I)


class ShowImportError(Exception):
    """The file is not one of those read here; the text says why (English)."""


def _mhz(value, scale=1.):
    try:
        f = float(str(value).strip().replace(',', '.')) / scale
    except ValueError:
        return None
    return round(f, 4) if math.isfinite(f) and 0.5 <= f <= 6000. else None


def _name(text):
    return ' '.join(str(text or '').split())


def _text(node, tag):
    return _name(node.findtext(tag))


def _group(kind, items, zone='', checked=False):
    return dict(kind=kind, zone=zone, checked=checked, items=items)


def _pool(root):
    """The groups of the coordination data: by role, then by RF zone."""
    found = {}
    for box in root.iter('mic_channels'):
        for entry in box.findall('freq_entry'):
            mhz = _mhz(entry.findtext('value'), 1000.)
            if mhz is None:
                continue
            kind = _ROLES.get((entry.findtext('context_role') or '').strip(), 'other')
            zone = _name(entry.findtext('compat_key/zone'))
            found.setdefault((kind, zone), []).append((mhz, _text(entry, 'source_name')))
    order = {'coordinated': 0, 'backup': 1, 'other': 2}
    return [_group(kind, items, zone) for (kind, zone), items in
            sorted(found.items(), key=lambda kv: order[kv[0][0]])]


def _spacing(root):
    """The strictest of the spacings of the profiles in the file (kHz), or None."""
    best = None
    found, todo = [], [(root, False)]           # one walk: nested settings must not be read again and again (S-3)
    while todo:
        node, inside = todo.pop()
        inside = inside or node.tag == 'compatibility_profile_settings'
        if inside and node.tag == 'spacing':
            found.append(node)
        todo.extend((child, inside) for child in node)
    for s in found:
        unit = (s.get('freq_units') or 'KHz').lower()
        if unit != 'khz':
            continue
        for key in SPACING_KEYS:
            try:
                value = int(float(s.findtext(key)))
            except (TypeError, ValueError):
                continue
            best = best or dict.fromkeys(SPACING_KEYS, 0)
            best[key] = max(best[key], value)
    return best


def _inventory(root):
    items = []
    for device in root.iter('device'):
        for channel in device.findall('channel'):
            mhz = _mhz(channel.findtext('frequency'), 1000.)
            if mhz is not None:
                items.append((mhz, _text(channel, 'channel_name')))
    return items


def _xml(data):
    if b'<!ENTITY' in data:
        raise ShowImportError('The file defines XML entities: it is not read')
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise ShowImportError('The file is damaged or not XML: %s' % exc)


def _read_wwb(root):
    pool = _pool(root)
    devices = _inventory(root) if root.tag == 'show' else []
    # two channels of one show on one frequency would jam each other: the devices were not set
    not_set = len(set(f for f, _ in devices)) < len(devices)
    coordinated = [g for g in pool if g['kind'] == 'coordinated']
    groups = [_group('devices', devices, checked=not (not_set and coordinated))] if devices else []
    for g in pool:
        g['checked'] = g['kind'] == 'coordinated' and not (groups and groups[0]['checked'])
    if not groups and not coordinated and pool:
        pool[0]['checked'] = True
    return dict(groups=groups + pool, spacing=_spacing(root), devices_not_set=bool(devices) and not_set)


def _read_wsm(root):
    items = []
    for device in root.findall('FrequencyManager/Devices/Device'):
        mhz = _mhz(device.findtext('AllocatedFrequency'), 1000.)
        if mhz is not None:
            items.append((mhz, _text(device, 'Name')))
    return dict(groups=[_group('wsm', items, checked=True)] if items else [], spacing=None,
                devices_not_set=False)


def _decode(data):
    for encoding in ('utf-8-sig', 'cp1250'):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            pass
    return data.decode('latin-1')


def _read_report(text):
    zone, kind, found = '', None, {}
    for row in csv.reader(io.StringIO(text)):
        cells = [c.strip() for c in row]
        if not cells or not any(cells):
            continue
        first = cells[0]
        if first.startswith('Frequency coordination parameters'):
            break           # the lists of the coordinator's settings, not channels
        if first.startswith('RF zone:'):
            zone, kind = _name(first[len('RF zone:'):]), None
        elif first.startswith('Primary frequencies'):
            kind = 'coordinated'
        elif first.startswith('Backup frequencies'):
            kind = 'backup'
        elif kind and len(cells) >= 5:
            m = _MHZ_CELL.match(cells[4])
            mhz = _mhz(m.group(1)) if m else None
            if mhz is not None:
                found.setdefault((kind, zone), []).append((mhz, _name(cells[2])))
    groups = [_group(kind, items, zone, checked=kind == 'coordinated')
              for (kind, zone), items in found.items()]
    groups.sort(key=lambda g: g['kind'] != 'coordinated')
    return dict(groups=groups, spacing=None, devices_not_set=False)


def _read_list(text):
    items, bad = coordination.parse_frequencies(text)
    if bad or not items:
        raise ShowImportError('Not a file of frequencies: expected a WWB show, workspace or coordination '
                              'report, a WSM project, or one "MHz name" per line')
    return dict(groups=[_group('list', items, checked=True)], spacing=None, devices_not_set=False)


def read_show(path):
    """dict(groups=[dict(kind, zone, checked, items=[(MHz, name)])], spacing
    (dict in kHz or None), devices_not_set). ``kind``: devices, coordinated,
    backup, other, wsm, list. Raises ShowImportError."""
    try:
        if os.path.getsize(path) > MAX_BYTES:
            raise ShowImportError('The file is too large to be a show or a list')
        with open(path, 'rb') as f:
            data = f.read()
    except OSError as exc:
        raise ShowImportError('The file can not be read: %s' % (exc.strerror or exc))
    head = data[:200].lstrip(b'\xef\xbb\xbf').lstrip()
    if head.startswith(b'<'):
        root = _xml(data)
        if root.tag in ('show', 'coord_workspace_ex_root'):
            got = _read_wwb(root)
        elif root.tag == 'WSM':
            got = _read_wsm(root)
        else:
            raise ShowImportError('Not a WWB or WSM file')
    else:
        text = _decode(data)
        got = _read_report(text) if 'RF zone:' in text else _read_list(text)
    if not got['groups']:
        raise ShowImportError('No frequencies in this file')
    return got


def format_mhz(mhz):
    text = '%.4f' % mhz
    return text[:-1] if text.endswith('0') else text


def merge_into(text, items):
    """(new text of My frequencies, added, already there, no room). What the
    box already holds stays as it is."""
    have = [f for f, _ in coordination.parse_frequencies(text)[0]]
    lines, added, known, no_room = [], 0, 0, 0
    for mhz, name in items:
        if any(abs(mhz - f) < 0.0005 for f in have):
            known += 1
        elif len(have) >= coordination.MAX_OWN:
            no_room += 1
        else:
            have.append(mhz)
            added += 1
            lines.append(('%s %s' % (format_mhz(mhz), _name(name))).rstrip())
    out = str(text or '')
    if lines:
        if out and not out.endswith('\n'):
            out += '\n'
        out += '\n'.join(lines) + '\n'
    return out, added, known, no_room
