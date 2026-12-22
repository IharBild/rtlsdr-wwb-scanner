"""tools/qa_graph_bench.py (V23.6 item 4): the quick run measures the three ways of drawing and writes the report."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))


def test_quick_run_writes_a_report(tmp_path):
    import qa_graph_bench as g
    out = str(tmp_path / 'r.md')
    rows = g.main(['--quick', '--out', out])
    assert len(rows) == 1
    r = rows[0]
    for key in ('B_argb', 'B_pm', 'B_w1', 'C'):
        assert r[key][0] >= 0 and r[key][1] >= r[key][0]
    text = open(out, encoding='utf-8').read()
    assert 'QImage' in text and '| 640x360 | 300 |' in text
