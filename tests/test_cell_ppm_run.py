"""Measuring the frequency correction with the receiver (wwb_scanner/scanner/cell_ppm.py) on the
dongle simulator: what is saved, and that a later opening of the dongle uses it."""
import json

import numpy as np
import pytest

import sim
from fake_airspy import FakeAirspyLib
from test_cell_dsp_offset import cell_signal
from wwb_scanner import paths
from wwb_scanner.receivers import SamplesDropped
from wwb_scanner.receivers.airspy import AirspyReceiver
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
    assert abs(result.ppm - 12.3) < 0.1 and abs(result.correction - 12.3) < 0.1
    assert sorted(c.pci for c in result.cells) == [34, 271]
    assert cell_ppm.load()['correction'] == result.correction
    assert len(texts) == 2 and '796' in texts[0]
    assert not made[-1].device_opened


def test_the_saved_correction_is_used_and_a_new_measurement_adds_it(data_dir, monkeypatch):
    made = use(monkeypatch, two_cells(12.3))
    cell_ppm.run(config.ScanConfig(), candidates=LTE)
    scanner = Scanner(config=config.ScanConfig(), history=None)
    scanner.sdr_wrapper.open_sdr()
    dongle = made[-1]
    assert abs(dongle.correction_ppm - 12.3) < 0.1
    assert dongle.freq_correction == 0 and scanner.freq_correction == 0     # librtlsdr is not used
    scanner.sdr_wrapper.receiver.tune(796e6)
    assert dongle.tuned[-1] == pytest.approx(796e6 / (1 + dongle.correction_ppm * 1e-6), abs=1)
    scanner.sdr_wrapper.close_sdr()
    again = cell_ppm.run(config.ScanConfig(), candidates=LTE)
    assert again.status == 'ok' and abs(again.ppm - 12.3) < 0.1     # not 0.3


def test_without_a_measurement_the_dongle_is_left_as_it_is(data_dir, monkeypatch):
    made = use(monkeypatch, two_cells(0.))
    scanner = Scanner(config=config.ScanConfig(), history=None)
    scanner.sdr_wrapper.open_sdr()
    assert made[-1].freq_correction == 0 and scanner.freq_correction == 0
    scanner.sdr_wrapper.receiver.tune(796e6)
    assert made[-1].tuned[-1] == 796e6
    scanner.sdr_wrapper.close_sdr()


def test_a_correction_of_the_settings_is_not_replaced(data_dir, monkeypatch):
    made = use(monkeypatch, two_cells(0.))
    conf = config.ScanConfig()
    cell_ppm.save(7.0, [])
    conf.device.freq_correction = -3
    scanner = Scanner(config=conf, history=None)
    scanner.sdr_wrapper.open_sdr()
    assert made[-1].freq_correction == -3
    assert getattr(made[-1], 'correction_ppm', 0.) == 0.
    scanner.sdr_wrapper.close_sdr()


def test_lte_and_5g_count_together(data_dir, monkeypatch):
    use(monkeypatch, CellAir({796e6: ('lte', 11), 773.05e6: ('nr', 40)}, -0.7))
    result = cell_ppm.run(config.ScanConfig(), candidates=LTE + NR)
    assert result.status == 'ok', result.text
    assert sorted(c.rat for c in result.cells) == ['lte', 'nr']
    assert abs(result.ppm + 0.7) < 0.1 and abs(result.correction + 0.7) < 0.1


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


def at_rate(x, fs, up=25, down=16):
    """``x`` (1.92 MS/s, repeated without a seam) at ``fs``, the Airspy's 3 MS/s."""
    x = x[:x.size // down * down]
    n, m = x.size, x.size // down * up
    spec = np.fft.fft(x)
    wide = np.zeros(m, dtype=complex)
    wide[:n // 2], wide[-(n - n // 2):] = spec[:n // 2], spec[n // 2:]
    return np.fft.ifft(wide) * (m / float(n))


class AirspyAir(object):
    """The cells of ``CellAir`` as one continuous 3 MS/s stream of an Airspy ``ppm`` fast."""
    def __init__(self, carriers, ppm, level=0.08):
        self.carriers, self.ppm, self.level = carriers, ppm, level
        self._made, self._at = {}, 0

    def iq(self, fc, fs, n, seed):
        rng = np.random.RandomState(seed % (2 ** 31))
        x = (rng.randn(n) + 1j * rng.randn(n)) * 0.005
        at = np.arange(self._at, self._at + n)
        self._at += n
        for hz, (rat, nid1) in self.carriers.items():
            offset = hz - fc * (1 + self.ppm * 1e-6)
            if abs(offset) > 260e3:
                continue
            if hz not in self._made:            # 40 ms: whole frames of LTE, two SS periods of NR
                sig = at_rate(cell_signal(rat, 0.04, nid1=nid1, nid2=1), fs)
                self._made[hz] = sig * (self.level / np.sqrt(np.mean(np.abs(sig) ** 2)))
            sig = self._made[hz]
            x = x + sig[at % sig.size] * np.exp(2j * np.pi * offset / fs * at)
        return x


def use_airspy(monkeypatch, air):
    lib = FakeAirspyLib(air=air)

    def make(serial_number=None, device_index=None):
        return AirspyReceiver(serial_number=serial_number, device_index=device_index, lib=lib)
    make.get_device_serial_addresses = lambda: ['%016X' % s for s in lib.serials]
    monkeypatch.setattr(sdrwrapper, 'Airspy', make)
    return lib


def test_the_airspy_is_measured_saved_and_corrected(data_dir, monkeypatch):
    air = AirspyAir({796e6: ('lte', 11), 806e6: ('lte', 90)}, -4.3)
    lib = use_airspy(monkeypatch, air)
    conf = config.ScanConfig.for_profile('airspy_mini')
    seen = []
    result = cell_ppm.run(conf, candidates=LTE, on_capture=lambda cand, iq: seen.append(iq.size))
    assert result.status == 'ok', result.text
    assert abs(result.ppm + 4.3) < 0.1 and result.correction == round(result.ppm, 2)
    assert sorted(c.pci for c in result.cells) == [34, 271]
    assert 'Saved for this receiver' in result.text
    assert ('airspy_set_samplerate', 3000000) in lib.calls
    assert seen == [int(cell_ppm.CAPTURE_S * cell_dsp.FS) // 1024 * 1024] * 2    # at 1.92 MS/s
    assert lib.open_handles == 0
    saved = list(data_dir.rglob(cell_ppm.FILE_NAME))
    assert len(saved) == 1 and 'airspy_mini' in str(saved[0])

    scanner = Scanner(config=conf, history=None)
    scanner.sdr_wrapper.open_sdr()
    scanner.sdr_wrapper.receiver.tune(796e6)
    tuned = [a for n, a in lib.calls if n == 'airspy_set_freq'][-1]
    assert tuned == int(round(796e6 / (1 + result.correction * 1e-6)))     # about 3.4 kHz higher
    scanner.sdr_wrapper.close_sdr()

    again = cell_ppm.run(conf, candidates=LTE)          # measured without the saved correction
    assert again.status == 'ok' and abs(again.ppm + 4.3) < 0.1, again.text


def test_samples_lost_on_the_way_from_the_airspy_are_read_again(data_dir, monkeypatch):
    use_airspy(monkeypatch, AirspyAir({796e6: ('lte', 11), 806e6: ('lte', 90)}, 0.))
    real, calls = AirspyReceiver.read, []

    def read(self, n):
        calls.append(n)
        if len(calls) == 1:
            raise SamplesDropped('lost')
        return real(self, n)
    monkeypatch.setattr(AirspyReceiver, 'read', read)
    result = cell_ppm.run(config.ScanConfig.for_profile('airspy_mini'), candidates=LTE)
    assert result.status == 'ok' and abs(result.ppm) < 0.1, result.text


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
    assert cell_ppm.load()['correction'] == 0.62
    for bad in ('{', '[]', '{"ppm": "x"}', json.dumps({'ppm': 900}), '{"ppm": NaN}'):
        open(cell_ppm.file_path(), 'w').write(bad)
        assert cell_ppm.load() is None, bad
    assert cell_ppm.clear()


def test_every_candidate_is_within_the_dongle():
    lo, hi = min(c.tune_hz for c in cell_ppm.CANDIDATES), max(c.tune_hz for c in cell_ppm.CANDIDATES)
    assert 750e6 < lo and hi < 960e6
    assert {c.rat for c in cell_ppm.CANDIDATES} == {'lte', 'nr'}


def test_a_check_measures_with_the_saved_correction_on(data_dir, monkeypatch):
    made = use(monkeypatch, two_cells(12.3))
    cell_ppm.run(config.ScanConfig(), candidates=LTE)
    saved = cell_ppm.load()
    result = cell_ppm.run(config.ScanConfig(), candidates=LTE, check=True)
    assert result.status == 'ok' and abs(result.ppm) < 0.1, result.text
    assert made[-1].correction_ppm == saved['correction']
    assert 'the shift works' in result.text and '%+.2f' % saved['correction'] in result.text
    assert cell_ppm.load() == saved                                 # a check writes nothing


def test_a_check_says_when_the_correction_does_not_fit(data_dir, monkeypatch):
    use(monkeypatch, two_cells(12.3))
    cell_ppm.save(-12.3, [])                                        # the wrong sign
    result = cell_ppm.run(config.ScanConfig(), candidates=LTE, check=True)
    assert abs(result.ppm - 24.6) < 0.1 and 'NOT as expected' in result.text
    assert cell_ppm.load()['correction'] == -12.3


def test_a_check_without_a_saved_correction(data_dir, monkeypatch):
    use(monkeypatch, two_cells(12.3))
    result = cell_ppm.run(config.ScanConfig(), candidates=LTE, check=True)
    assert result.status == 'nothing' and 'no saved correction' in result.text


def test_a_scan_keeps_the_measured_correction_it_was_made_with(data_dir, monkeypatch):
    from wwb_scanner.scan_objects.spectrum import Spectrum
    from wwb_scanner.utils import dbstore
    use(monkeypatch, two_cells(0.))

    def scan():
        conf = config.ScanConfig()
        conf.scan_range = [500., 501.]
        scanner = Scanner(config=conf, history=None)
        scanner.run_scan()
        assert scanner.error is None, scanner.error
        return scanner.spectrum
    assert not getattr(scan(), 'ppm_marks', None)                   # nothing measured: nothing noted
    cell_ppm.save(-4.3, [])
    spectrum = scan()
    assert spectrum.ppm_marks == [dict(ppm=-4.3, measured=cell_ppm.load()['measured'])]
    marks = dbstore.scan_marks(spectrum)                            # history and session
    assert Spectrum(marks=marks).ppm_marks == spectrum.ppm_marks


def cells(*ppm_z):
    return [cell_ppm.Found('nr', 760. + i, p, 0.01, i, 0.3, z) for i, (p, z) in enumerate(ppm_z)]


def test_weak_cells_do_not_outvote_strong_ones():
    # Airspy Mini, 27.12.2026: two real cells, two false ones at -12.9 and -0.58
    status, ppm, used = cell_ppm.combine(cells((-12.92, 18), (-0.58, 18), (-0.06, 122), (0.04, 292)))
    assert status == 'ok' and ppm == pytest.approx(-0.01) and len(used) == 2
    # more weak cells that agree than strong ones
    status, ppm, used = cell_ppm.combine(cells((-6.7, 16), (-6.68, 18), (-6.66, 17), (0.0, 100), (0.1, 200)))
    assert status == 'ok' and ppm == pytest.approx(0.05) and len(used) == 2


def test_weak_cells_alone_are_not_saved():
    assert cell_ppm.combine(cells((-6.68, 16), (-6.66, 18)))[0] == 'weak'
    assert cell_ppm.combine(cells((-6.68, 16)))[0] == 'weak'
    result = cell_ppm._result(cells((-6.68, 16), (-6.66, 18)))
    assert result.correction is None and 'only weak' in result.text


def test_a_weak_cell_confirms_a_strong_one():
    status, ppm, used = cell_ppm.combine(cells((0.0, 100), (0.1, 18), (-6.7, 17), (-6.68, 16)))
    assert status == 'ok' and len(used) == 2
    status, ppm, used = cell_ppm.combine(cells((0.0, 100), (-6.7, 17), (-6.68, 16)))
    assert status == 'one' and ppm == 0.0 and len(used) == 1


def test_strong_cells_that_disagree_are_not_settled_by_weak_ones():
    assert cell_ppm.combine(cells((0.0, 100), (5.0, 100), (0.1, 18), (0.2, 16)))[0] == 'disagree'
