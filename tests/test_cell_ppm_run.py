"""Measuring the frequency correction with the receiver (wwb_scanner/scanner/cell_ppm.py) on the
dongle simulator: what is saved, and that a later opening of the dongle uses it."""
import json

import numpy as np
import pytest

import sim
from test_cell_dsp_offset import cell_signal
from wwb_scanner import paths
from wwb_scanner.scanner import cell_dsp, cell_ppm, config, sdrwrapper
from wwb_scanner.scanner.main import Scanner

LTE = [cell_ppm._lte(mhz) for mhz in (796.0, 806.0)]
NR = [cell_ppm._nr(644)]          # tuned to 772.95 MHz


class CellAir(object):
    """Cells at ``carriers`` {Hz: (rat, pci group)} as a dongle with a crystal ``ppm`` fast and the
    correction it has been given records them."""
    def __init__(self, carriers, ppm, level=0.08):
        self.carriers, self.ppm, self.level = carriers, ppm, level
        self.dongle = None
        self._made = {}

    def iq(self, fc, fs, n, seed):
        rng = np.random.RandomState(seed % (2 ** 31))
        x = (rng.randn(n) + 1j * rng.randn(n)) * 0.01
        if fs != cell_dsp.FS:
            return x
        error = self.ppm - (self.dongle.freq_correction or 0)
        for hz, (rat, nid1) in self.carriers.items():
            offset = hz - fc * (1 + error * 1e-6)
            if abs(offset) > 260e3:
                continue
            if hz not in self._made:
                self._made[hz] = cell_signal(rat, 0.27, nid1=nid1, nid2=1)
            sig = self._made[hz][500:500 + n]
            sig = np.pad(sig, (0, n - sig.size)) * (self.level / np.sqrt(np.mean(np.abs(sig) ** 2)))
            x = x + sig * np.exp(2j * np.pi * offset / fs * np.arange(n))
        return x


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv(paths.ENV_VAR, str(tmp_path))
    return tmp_path


def use(monkeypatch, air):
    made = []

    def make(serial_number=None, device_index=None):
        air.dongle = sim.FakeRtlSdr(air=air)
        made.append(air.dongle)
        return air.dongle
    monkeypatch.setattr(sdrwrapper, 'RtlSdr', make)
    return made


def two_cells(ppm):
    return CellAir({796e6: ('lte', 11), 806e6: ('lte', 90)}, ppm)


def test_two_cells_give_the_correction_and_it_is_saved(data_dir, monkeypatch):
    made = use(monkeypatch, two_cells(12.3))
    texts = []
    result = cell_ppm.run(config.ScanConfig(), candidates=LTE, on_progress=texts.append)
    assert result.status == 'ok', result.text
    assert abs(result.ppm - 12.3) < 0.1 and result.correction == 12
    assert sorted(c.pci for c in result.cells) == [34, 271]
    assert cell_ppm.load()['correction'] == 12
    assert len(texts) == 2 and '796' in texts[0]
    assert not made[-1].device_opened


def test_the_saved_correction_is_used_and_a_new_measurement_adds_it(data_dir, monkeypatch):
    made = use(monkeypatch, two_cells(12.3))
    cell_ppm.run(config.ScanConfig(), candidates=LTE)
    scanner = Scanner(config=config.ScanConfig(), history=None)
    scanner.sdr_wrapper.open_sdr()
    assert made[-1].freq_correction == 12 and scanner.freq_correction == 12
    scanner.sdr_wrapper.close_sdr()
    again = cell_ppm.run(config.ScanConfig(), candidates=LTE)
    assert again.status == 'ok' and abs(again.ppm - 12.3) < 0.1     # not 0.3


def test_without_a_measurement_the_dongle_is_left_as_it_is(data_dir, monkeypatch):
    made = use(monkeypatch, two_cells(0.))
    scanner = Scanner(config=config.ScanConfig(), history=None)
    scanner.sdr_wrapper.open_sdr()
    assert made[-1].freq_correction == 0 and scanner.freq_correction == 0
    scanner.sdr_wrapper.close_sdr()


def test_a_correction_of_the_settings_is_not_replaced(data_dir, monkeypatch):
    made = use(monkeypatch, two_cells(0.))
    conf = config.ScanConfig()
    cell_ppm.save(7.0, [])
    conf.device.freq_correction = -3
    scanner = Scanner(config=conf, history=None)
    scanner.sdr_wrapper.open_sdr()
    assert made[-1].freq_correction == -3
    scanner.sdr_wrapper.close_sdr()


def test_lte_and_5g_count_together(data_dir, monkeypatch):
    use(monkeypatch, CellAir({796e6: ('lte', 11), 773.05e6: ('nr', 40)}, -0.7))
    result = cell_ppm.run(config.ScanConfig(), candidates=LTE + NR)
    assert result.status == 'ok', result.text
    assert sorted(c.rat for c in result.cells) == ['lte', 'nr']
    assert abs(result.ppm + 0.7) < 0.1 and result.correction == -1


def test_one_cell_is_not_saved(data_dir, monkeypatch):
    use(monkeypatch, CellAir({806e6: ('lte', 5)}, 3.0))
    result = cell_ppm.run(config.ScanConfig(), candidates=LTE)
    assert result.status == 'one' and abs(result.ppm - 3.0) < 0.1 and result.correction is None
    assert cell_ppm.load() is None


def test_no_cell(data_dir, monkeypatch):
    use(monkeypatch, CellAir({}, 0.))
    result = cell_ppm.run(config.ScanConfig(), candidates=LTE + NR)
    assert result.status == 'none' and 'no 4G/5G cell' in result.text
    assert cell_ppm.load() is None


def test_stop_and_errors_do_not_raise(data_dir, monkeypatch):
    use(monkeypatch, two_cells(0.))
    assert cell_ppm.run(config.ScanConfig(), candidates=LTE, should_stop=lambda: True).status == 'stopped'

    def broken(serial_number=None, device_index=None):
        return sim.FakeRtlSdr(faults=[sim.Fault('read_samples', 'raise', lambda n, f: True)])
    monkeypatch.setattr(sdrwrapper, 'RtlSdr', broken)
    result = cell_ppm.run(config.ScanConfig(), candidates=LTE)
    assert result.status == 'error' and result.text.startswith('Frequency error not measured: ')


def test_the_airspy_is_not_measured(data_dir):
    conf = config.ScanConfig()
    conf.device.profile = 'airspy_mini'
    assert cell_ppm.run(conf).status == 'unsupported'


def found(*ppm):
    return [cell_ppm.Found('lte', 800. + i, p, 0.01, i, 0.5, 100.) for i, p in enumerate(ppm)]


def test_combine():
    assert cell_ppm.combine([])[0] == 'none'
    assert cell_ppm.combine(found(1.0))[0] == 'one'
    status, ppm, cells = cell_ppm.combine(found(1.0, 1.1, 30.0))
    assert status == 'ok' and ppm == pytest.approx(1.05) and len(cells) == 2
    assert cell_ppm.combine(found(1.0, 5.0))[0] == 'disagree'
    assert cell_ppm.combine(found(1.0, 1.1, 30.0, 30.1))[0] == 'disagree'


def test_the_saved_file_is_checked_when_read(data_dir):
    assert cell_ppm.load() is None and not cell_ppm.clear()
    cell_ppm.save(0.62, found(0.6, 0.64))
    assert cell_ppm.load()['correction'] == 1
    for bad in ('{', '[]', '{"ppm": "x"}', json.dumps({'ppm': 900}), '{"ppm": NaN}'):
        open(cell_ppm.file_path(), 'w').write(bad)
        assert cell_ppm.load() is None, bad
    assert cell_ppm.clear()


def test_every_candidate_is_within_the_dongle():
    lo, hi = min(c.tune_hz for c in cell_ppm.CANDIDATES), max(c.tune_hz for c in cell_ppm.CANDIDATES)
    assert 750e6 < lo and hi < 960e6
    assert {c.rat for c in cell_ppm.CANDIDATES} == {'lte', 'nr'}
