"""V23 stage 8b, item 4: with the engine f32 the Airspy backend hands out its
float32 samples as complex64 without a conversion. Stand-in for libairspy; no
Airspy was used."""
import numpy as np
import pytest

import sim
import test_sdrwrapper_airspy_scan as scans
from fake_airspy import BUFFER, FakeAirspyLib
from profile_scan import home_fixture
from wwb_scanner.receivers import airspy
from wwb_scanner.scanner import dsp

__all__ = ['home_fixture']
NUMPY_2 = int(np.__version__.split('.')[0]) >= 2


def _read(dtype, scale):
    lib = FakeAirspyLib()
    rx = airspy.AirspyReceiver(lib=lib)
    try:
        if dtype is not None:
            rx.sample_dtype = dtype
        rx.tune(475e6)
        k = np.arange(BUFFER)
        x = (scale * np.exp(2j * np.pi * k / 97.)).astype(np.complex64)
        rx._new_generation()
        rx._skip = 0
        lib.push(x)
        return rx.read(4096), rx.peak
    finally:
        rx.close()


@pytest.mark.parametrize('scale', [0.5, 1.4])       # 1.4: above full scale, limited to 1
def test_the_same_values_as_double_precision(scale):
    a, peak_a = _read(None, scale)
    b, peak_b = _read(np.complex64, scale)
    assert a.dtype == np.complex128 and b.dtype == np.complex64
    assert np.array_equal(a, b) and peak_a == peak_b
    assert np.abs(b.real).max() <= 1. and np.abs(b.imag).max() <= 1.
    if scale < 1.:
        assert not b.flags.owndata and not b.flags.writeable      # a view, no copy


def test_every_engine_names_its_samples():
    assert dsp.get_backend('reference').sample_dtype is np.complex128
    assert dsp.get_backend('opt64').sample_dtype is np.complex128
    assert dsp.F32Backend.sample_dtype is np.complex64


@pytest.mark.usefixtures('home')
@pytest.mark.parametrize('engine, dtype', [
    ('reference', np.complex128),
    pytest.param('f32', np.complex64, marks=pytest.mark.skipif(not NUMPY_2, reason='NumPy 2'))])
def test_a_scan_asks_the_receiver_for_the_samples_of_the_engine(monkeypatch, engine, dtype):
    seen = set()
    real = airspy.AirspyReceiver.read

    def read(self, n):
        x = real(self, n)
        seen.add(x.dtype.type)
        return x
    monkeypatch.setattr(airspy.AirspyReceiver, 'read', read)
    sc, _ = scans.run(monkeypatch, FakeAirspyLib(air=scans.air()), processing={'backend': engine})
    assert sc.error is None, sc.error
    assert seen == {dtype}
    f, y = sim.spectrum_arrays(sc)
    assert abs(f[y.argmax()] - scans.CARRIER / 1e6) <= 0.026
