"""Deep test of 27.12.2026, W-1: "Narrow check" said "Nothing to check" for a scan made in the window - the graph
of such a scan did not have the function the dialog calls."""
import io
import os
import re

from wwb_scanner.ui.pyside import __file__ as ui

QML = os.path.join(os.path.dirname(ui), 'qml')


def functions(name):
    with io.open(os.path.join(QML, name), encoding='utf-8') as f:
        return set(re.findall(r'^\s*function (\w+)', f.read(), re.M))


def test_the_graph_of_a_window_scan_answers_what_the_graph_of_a_file_does():
    only_for_files = {'load_from_file', 'load_from_history', 'load_from_loader'}
    assert functions('SpectrumGraph.qml') - functions('LiveSpectrumGraph.qml') == only_for_files
