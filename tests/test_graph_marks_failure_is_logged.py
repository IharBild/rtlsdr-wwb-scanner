"""29.12.2026 (audit AUD-14 / ARCH-15): an error while the marks of the graph are updated was swallowed
without a word; the marks on the screen could stay those of another scan. It is logged, once per graph."""
import logging

from test_upstream_window_objects import app, graph, scan      # noqa: F401


def test_a_failure_of_the_marks_is_logged_once(app, monkeypatch, caplog):
    g = graph.SpectrumGraphData()
    g.spectrum = scan()

    def broken():
        raise RuntimeError('marks')

    monkeypatch.setattr(g, '_update_marks', broken)
    with caplog.at_level(logging.ERROR, logger=graph.__name__):
        g._update_data_from_spectrum()
        g._update_data_from_spectrum()
    records = [r for r in caplog.records if r.name == graph.__name__]
    assert len(records) == 1 and records[0].exc_info[0] is RuntimeError
