"""Deep test of 27.12.2026: D-1 - an error above 50 ppm was "Saved for this receiver" and never used; D-2 - a
receiver chosen in the window during the measurement got the correction of the one being measured."""
import numpy as np

from test_cell_dsp_offset import cell_signal, received
from test_cell_ppm_run import LTE, data_dir, two_cells, use                     # noqa: F401 (data_dir: fixture)
from wwb_scanner import dongles
from wwb_scanner.scanner import cell_dsp, cell_ppm, config


class ClockAir(object):
    """Two cells as a dongle with a crystal ``ppm`` fast records them: its tuner AND its sample clock are off
    (``CellAir`` moves the tuner only, which is enough for small errors)."""
    def __init__(self, ppm):
        self.ppm, self.dongle, self._made = ppm, None, {}

    def iq(self, fc, fs, n, seed):
        rng = np.random.RandomState(seed % (2 ** 31))
        x = (rng.randn(n) + 1j * rng.randn(n)) * 0.005
        if fs != cell_dsp.FS:
            return x
        for hz, nid1 in ((796e6, 11), (806e6, 90)):
            offset = hz - fc * (1 + self.ppm * 1e-6)
            if abs(offset) > 260e3:
                continue
            if hz not in self._made:
                self._made[hz] = cell_signal('lte', .27, nid1=nid1, nid2=1, seed=nid1)
            y = received(self._made[hz], offset, clock_ppm=self.ppm, snr_db=10., seed=seed % 9999)[:n]
            y = np.pad(y, (0, n - y.size))
            x = x + y * (0.08 / np.sqrt(np.mean(np.abs(y) ** 2)))
        return x


def test_an_error_above_50_ppm_is_refused_with_a_text(data_dir, monkeypatch):
    use(monkeypatch, ClockAir(55.))
    result = cell_ppm.run(config.ScanConfig(), candidates=LTE)
    assert result.status == 'large' and result.correction is None, result.text
    assert 'nothing saved' in result.text and '50 ppm' in result.text
    assert cell_ppm.load() is None


def test_the_correction_goes_to_the_receiver_that_was_measured(data_dir, monkeypatch):
    use(monkeypatch, two_cells(12.3))
    measured = []

    def choose_another(text):
        if not measured:
            measured.append(cell_ppm.file_path())
            dongles.use('other-serial', profile='airspy_mini')

    result = cell_ppm.run(config.ScanConfig(), candidates=LTE, on_progress=choose_another)
    assert result.status == 'ok', result.text
    assert cell_ppm.file_path() != measured[0] and cell_ppm.load() is None       # the other one got nothing
    dongles.leave_other()
    assert cell_ppm.load()['correction'] == result.correction
