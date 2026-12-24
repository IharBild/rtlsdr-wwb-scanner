"""The console script tools/cell_ppm.py on the dongle simulator."""
import importlib.util
import os

import numpy as np
import pytest

from test_cell_ppm_run import data_dir, two_cells, use          # noqa: F401  (fixture and helpers)
from wwb_scanner.scanner import cell_ppm

_spec = importlib.util.spec_from_file_location(
    'tool_cell_ppm', os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, 'tools', 'cell_ppm.py'))
tool_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool_module)

CARRIERS = ['--carrier', 'lte:796', '--carrier', 'lte:806']


def test_measure_dump_and_clear(data_dir, monkeypatch, tmp_path, capsys):      # noqa: F811
    use(monkeypatch, two_cells(5.0))
    dump = str(tmp_path / 'dump')
    assert tool_module.main(CARRIERS + ['--no-save', '--dump', dump]) == 0
    out = capsys.readouterr().out
    assert 'nothing was written' in out and 'PCI' in out
    assert cell_ppm.load() is None
    saved = np.load(os.path.join(dump, 'cell_captures.npz'))
    assert sorted(saved.files) == ['lte_796.000', 'lte_806.000']
    assert saved['lte_796.000'].dtype == np.uint8 and saved['lte_796.000'].shape[1] == 2

    assert tool_module.main(CARRIERS) == 0
    assert cell_ppm.load()['correction'] == 5
    assert tool_module.main(['--clear']) == 0
    assert cell_ppm.load() is None and 'removed' in capsys.readouterr().out


def test_a_wrong_carrier_is_refused():
    for bad in ('796', 'gsm:900', 'lte:abc', 'lte:2600'):
        with pytest.raises(SystemExit):
            tool_module.main(['--carrier', bad])
