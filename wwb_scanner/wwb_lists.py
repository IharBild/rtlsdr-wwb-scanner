"""Lists of frequency ranges for Shure Wireless Workbench: an inclusion list (.ils)
and exclusions (.fxl). The layouts follow files saved by WWB 7.9 (25.12.2026).
No Qt."""
import math
import time
import uuid
from xml.sax.saxutils import quoteattr

from wwb_scanner.coordination import OWN_HALF_WIDTH_MHZ


def allowed_khz(ranges, half_width=OWN_HALF_WIDTH_MHZ):
    """[(lo, hi)] kHz where the centre of a channel (+-``half_width``) may be:
    the free ranges of coordination.free_ranges, narrowed by the half width."""
    out = []
    for r in ranges['free']:
        lo = int(math.ceil((r['lo'] + half_width) * 1000. - 1e-3))
        hi = int(math.floor((r['hi'] - half_width) * 1000. + 1e-3))
        if hi > lo:
            out.append((lo, hi))
    return sorted(out)


def excluded_khz(allowed, scan_lo, scan_hi):
    """[(lo, hi, note)]: all of the scanned range (kHz) outside ``allowed``,
    gaps of the scan included (not measured is never free). Nothing outside the
    scan is written: an exclusion there would block systems of other bands."""
    out = []
    at = scan_lo
    for lo, hi in allowed:
        if lo > at:
            out.append((at, lo, 'Occupied or not measured'))
        at = max(at, hi)
    if scan_hi > at:
        out.append((at, scan_hi, 'Occupied or not measured'))
    return out


def _stamp():
    now = time.localtime()
    days = 'Mon Tue Wed Thu Fri Sat Sun'.split()
    months = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
    date = '%s %s %d %d' % (days[now.tm_wday], months[now.tm_mon - 1], now.tm_mday, now.tm_year)
    return date, time.strftime('%H:%M:%S', now)


def ils_text(allowed, name):
    date, clock = _stamp()
    lines = [
        '<band_plan_list date="%s" uuid="%s" auto-generated-list="0" active="true" machine="" '
        'version="1.0" time="%s" user="" name=%s>' % (date, uuid.uuid4(), clock, quoteattr(name)),
        '    <inclusion_group uuid="%s" color="#585858" version="1.0" name=%s auto-generated-group="0">'
        % (uuid.uuid4(), quoteattr(name)),
        '        <freqs count="0" units="KHz"/>',
        '        <freq_ranges count="%d" units="KHz">' % len(allowed)]
    for lo, hi in allowed:
        lines += ['            <fr>', '                <f>%d</f>' % lo,
                  '                <f>%d</f>' % hi, '            </fr>']
    lines += ['        </freq_ranges>', '    </inclusion_group>', '</band_plan_list>']
    return '\n'.join(lines) + '\n'


def fxl_text(excluded):
    date, clock = _stamp()
    lines = ['<global_exclusions date="%s" time="%s" source="WWB Scanner" version="1.1" appl_version="7.9.0.104">'
             % (date, clock), '    <freq_range_exclusions>']
    for lo, hi, note in excluded:
        lines += ['        <range>', '            <frequency units="kHz">',
                  '                <start>%d</start>' % lo, '                <end>%d</end>' % hi,
                  '            </frequency>', '            <source>User defined</source>',
                  '            <notes>%s</notes>' % note, '            <exclude>1</exclude>',
                  '        </range>']
    lines += ['    </freq_range_exclusions>', '</global_exclusions>']
    return '\n'.join(lines) + '\n'
