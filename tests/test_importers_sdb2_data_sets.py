"""29.12.2026 (audit of 22.12, B-8): a WWB file with several <data_set> elements (several sweeps of one
grid) was read up to the first one only, so a carrier seen in a later sweep was missing. All sets are read,
the maximum of each point is kept (as for .sdb3); a point no set measured stays a gap."""
import numpy as np
import pytest

from wwb_scanner.file_handlers import BaseImporter

SDB2 = '''<?xml version="1.0" encoding="UTF-8"?>
<scan_data_source ver="0.0.0.1" name="two sweeps">
  <data_sets count="2" no_data_value="-140">
    <freq_set><f>500000</f><f>500025</f><f>500050</f></freq_set>
    <data_set freq_units="KHz"><v>-90</v><v>-140</v><v>-140</v></data_set>
    <data_set freq_units="KHz"><v>-60</v><v>-95</v><v>-140</v></data_set>
  </data_sets>
</scan_data_source>
'''

SDB = '''<?xml version="1.0" encoding="UTF-8"?>
<scan_data_source ver="0.0.0.1" name="two sweeps">
  <data_sets count="2" no_data_value="-140">
    <data_set freq_units="KHz" start_freq="500000" stop_freq="500025" step_freq="25"><v>-90</v><v>-140</v></data_set>
    <data_set freq_units="KHz" start_freq="500025" stop_freq="500050" step_freq="25"><v>-70</v><v>-140</v></data_set>
  </data_sets>
</scan_data_source>
'''


def read(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding='utf-8')
    data = BaseImporter.import_file(str(path)).sample_data.data
    return np.round(data['frequency'], 6).tolist(), np.round(data['dbFS'], 3).tolist()


def test_every_data_set_of_an_sdb2_file_counts(tmp_path):
    assert read(tmp_path, 'two.sdb2', SDB2) == ([500.0, 500.025], [-60.0, -95.0])


def test_data_sets_of_an_sdb_file_with_their_own_grids(tmp_path):
    assert read(tmp_path, 'two.sdb', SDB) == ([500.0, 500.025], [-90.0, -70.0])


def test_the_point_limit_counts_all_data_sets(tmp_path, monkeypatch):
    from wwb_scanner.file_handlers import importers
    monkeypatch.setattr(importers, 'MAX_IMPORT_POINTS', 5)
    with pytest.raises(ValueError):
        read(tmp_path, 'two.sdb2', SDB2)
