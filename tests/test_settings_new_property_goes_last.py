"""Deep test of 27.12.2026, F-3: after an update Max hold, the spur marks and the TV plan were reset on the second
start. Qt writes a Settings block while it is still reading it, so a key the INI does not have yet returns every
property declared after it to its default. The properties of a released block therefore keep their order and a new
one goes last. The lists below are the blocks as released; add a new property at the end of the list."""
import io
import os
import re

import pytest

from wwb_scanner.ui.pyside import __file__ as ui

QML = os.path.join(os.path.dirname(ui), 'qml')

RELEASED = {
    # as in V23.3
    ('main.qml', 'User Interface'): [
        'darkWindow', 'showLossBands', 'showImageMarks', 'showProductMarks', 'passes', 'showHiddenSpurMarks',
        'highlightSelected'],
    ('main.qml', 'Bands'): ['country', 'selected', 'showRegulation', 'own', 'tvSynced'],
    # as in V23.0
    ('ScanConfig.qml', 'Scan Config'): [
        'startFreq', 'endFreq', 'samplesPerSweep', 'sweepsPerScan', 'sweepOverlapRatio', 'windowType', 'windowSize',
        'cleanRipple', 'cleanSpurs', 'cleanImages', 'cleanFloor', 'autoGain', 'verifyPeaks', 'bandGain', 'scanRanges'],
}


def properties(name, category):
    with io.open(os.path.join(QML, name), encoding='utf-8') as f:
        text = f.read()
    for match in re.finditer(r'Settings\s*\{', text):
        depth, i = 1, match.end()
        while depth and i < len(text):
            depth += {'{': 1, '}': -1}.get(text[i], 0)
            i += 1
        body = text[match.end():i]
        if re.search(r"category:\s*'%s'" % re.escape(category), body):
            return re.findall(r'^\s*property\s+\w+\s+(\w+)', body, re.M)
    raise AssertionError('no Settings block %r in %s' % (category, name))


@pytest.mark.parametrize('name, category', sorted(RELEASED))
def test_the_released_properties_keep_their_order_and_new_ones_follow(name, category):
    released = RELEASED[name, category]
    assert properties(name, category)[:len(released)] == released
