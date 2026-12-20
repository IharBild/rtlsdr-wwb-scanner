"""V23.5 (expert review DSP-2): where the averaged scan hides a signal that one tile saw louder.

Tiles that cover the same frequency are averaged as power: a signal that was in one of two tiles reads 3 dB
lower, a burst of an eighth of the time in a tile 9 dB lower. The peak row (``SampleArray.peak_dbFS``) keeps
the highest reading. This module only reports; nothing in the scan is changed."""
import numpy as np


def intermittent(spectrum, min_db=3.0):
    """[(frequency MHz, dB the peak is above the averaged level)] of the points where the peak per tile is at
    least ``min_db`` above the scan. Empty for a scan without overlap or without points."""
    sd = getattr(spectrum, 'sample_data', None)
    if sd is None or sd.size == 0:
        return []
    gap = sd.peak_dbFS() - np.asarray(sd['dbFS'], dtype=np.float64)
    ix = np.flatnonzero(gap >= float(min_db) - 1e-9)
    f = np.asarray(sd['frequency'], dtype=np.float64)
    return [(float(f[i]), float(gap[i])) for i in ix]


def intermittent_note(spectrum, min_db=6.0):
    """A line for the log when some points read ``min_db`` or more louder in one tile than in the average of
    the tiles (a burst or a signal that came and went), else ''."""
    found = intermittent(spectrum, min_db)
    if not found:
        return ''
    top = max(found, key=lambda x: x[1])
    return ('%d point(s) read %.0f dB or more louder in one tile than in the average of the tiles '
            '(intermittent signal?); the largest difference is %.1f dB at %.3f MHz. The peak per tile is '
            'saved with the scan.' % (len(found), min_db, top[1], top[0]))
