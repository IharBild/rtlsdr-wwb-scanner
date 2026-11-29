"""Time measurement of a scan (plan step V1).

Records, for every tile, when the stages started and finished, and writes a
short report to ``wwb_scan_timing.txt`` in the data folder (V22.0; was the
home folder) at the end of the scan. It never
raises: a problem with the measurement must not break a scan.
"""
import time
import threading

import logging
logger = logging.getLogger(__name__)

STAGES = ('start', 'tuned', 'got_data', 'processed', 'inserted', 'returned')
REPORT_FILENAME = 'wwb_scan_timing.txt'


class ScanTiming(object):
    def __init__(self):
        self.lock = threading.Lock()
        self.tiles = {}
    def tick(self, key, stage):
        try:
            with self.lock:
                self.tiles.setdefault(key, {})[stage] = time.perf_counter()
        except Exception:
            pass
    def _durations(self):
        """V22.9 (external audit AUD-19): in the order of time (sorted by the
        key - the frequency - the tiles read again after the scan gave a
        negative wall time and negative shares)."""
        rows = []
        with self.lock:
            tiles = list(self.tiles.items())
        for key, t in tiles:
            if not all(s in t for s in STAGES):
                continue
            # V23: a tile processed beside the reading has its own start of
            # the processing; the reading thread is free again at 'returned'
            beside = 'process_start' in t
            rows.append(dict(
                key=key,
                tune=t['tuned'] - t['start'],
                read=t['got_data'] - t['tuned'],
                process=t['processed'] - t['process_start' if beside else 'got_data'],
                insert=t['inserted'] - t['processed'],
                stop=t['returned'] - t['got_data' if beside else 'inserted'],
                start=t['start'], free=t['returned'],
                end=max(t['returned'], t['inserted']),
                beside=beside,
            ))
        rows.sort(key=lambda r: r['start'])
        return rows
    def build_report(self):
        rows = self._durations()
        if not rows:
            return 'no complete tiles measured'
        n = len(rows)
        total = max(r['end'] for r in rows) - rows[0]['start']
        lines = ['Scan timing (seconds)', 'tiles measured: %d' % n,
                 'wall time first tile start -> last tile end: %.1f' % total,
                 'average per tile: %.3f' % (total / n), '',
                 'stage                    mean      max     share of wall time']
        names = (('tune', 'set_center_freq'), ('read', 'waiting for samples'),
                 ('process', 'welch + crop'), ('insert', 'merge into spectrum'),
                 ('stop', 'stop reading, return'))
        for field, label in names:
            vals = [r[field] for r in rows]
            share = sum(vals) / total * 100. if total else 0.
            lines.append('%-24s %.3f    %.3f    %.0f %%' % (label, sum(vals) / n, max(vals), share))
        gaps = [max(0., rows[i + 1]['start'] - rows[i]['free']) for i in range(n - 1)]
        if gaps:
            share = sum(gaps) / total * 100. if total else 0.
            lines.append('%-24s %.3f    %.3f    %.0f %%' % ('between tiles', sum(gaps) / len(gaps), max(gaps), share))
        # does it get slower during the scan?
        k = max(1, n // 5)
        first = sum(r['free'] - r['start'] for r in rows[:k]) / k
        last = sum(r['free'] - r['start'] for r in rows[-k:]) / k
        lines += ['', 'average tile time, first 20%%: %.3f, last 20%%: %.3f' % (first, last)]
        beside = sum(r['beside'] for r in rows)
        if beside:
            lines += ['', '%d tile(s): processing runs beside the reading of the next tile, so the '
                      'shares can add up to more than 100 %%; "stop reading, return" is the hand-over, '
                      'with the wait for a free place' % beside]
        return '\n'.join(lines)
    def write_report(self, path=None):
        try:
            report = self.build_report()
            logger.info(report)
            if path is None:
                from wwb_scanner import paths
                path = paths.timing_report_file(create_dir=True)
            with open(path, 'w', encoding='utf-8') as f:
                f.write(report + '\n')
            return path
        except Exception as exc:
            # V22.8: a report for diagnosis only - its failure (a folder
            # without write access) is no error of the scan, no dialog
            logger.info('could not write the timing report: %s', exc)
            return None
