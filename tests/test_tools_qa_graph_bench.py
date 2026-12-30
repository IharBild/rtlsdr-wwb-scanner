"""tools/qa_graph_bench.py the quick run measures one curve and writes the report."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))


def test_quick_run_writes_a_report(tmp_path):
    import qa_graph_bench as g
    out = str(tmp_path / 'r.md')
    rows = g.main(['--quick', '--out', out])
    assert len(rows) == 1
    r = rows[0]
    assert 0 <= r['median'] <= r['worst']
    text = open(out, encoding='utf-8').read()
    assert '| 640x360 | 300 |' in text
