"""V23.5 (DSP-1 B, TODO-HW): the analysis of tools/spur_probe.py finds the offset of a narrow tone from the
nominal frequency (the script itself needs a dongle and is not run here)."""
import importlib.util
import os

import numpy as np
import pytest

_P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools', 'spur_probe.py')
spec = importlib.util.spec_from_file_location('spur_probe', _P)
spur_probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(spur_probe)


def _record(offset_hz, n=2 ** 18, fs=2.4e6, amp=0.05, seed=0):
    t = np.arange(n) / fs
    r = np.random.RandomState(seed)
    return amp * np.exp(2j * np.pi * offset_hz * t) + 0.005 * (r.randn(n) + 1j * r.randn(n))


@pytest.mark.parametrize('off', [0., 1234., -2500.])
def test_the_offset_of_a_tone_is_found(off):
    # tone at center + 100 kHz + off; nominal = center + 100 kHz
    iq = _record(100e3 + off)
    got, snr = spur_probe.analyze(iq, 2.4e6, 500e6 + 100e3, 500e6)
    assert got == pytest.approx(off, abs=60.)          # a fifth of a bin
    assert snr > 25


def test_no_tone_gives_a_low_level():
    iq = _record(100e3, amp=0.0)
    _, snr = spur_probe.analyze(iq, 2.4e6, 500e6 + 100e3, 500e6)
    assert snr < 15


def test_a_frequency_outside_the_record_is_an_error():
    with pytest.raises(ValueError):
        spur_probe.analyze(_record(0.), 2.4e6, 600e6, 500e6)
