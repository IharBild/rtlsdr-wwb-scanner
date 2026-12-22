"""V23, stage 7: a stand-in for libairspy, driven like the real library.

``FakeAirspyLib`` has the functions the Airspy backend calls. A thread plays
the consumer thread of libairspy and calls the callback with buffers of
float32 I/Q made from a ``sim.Air``. After a retune the next ``stale`` buffers
still hold the old frequency. The default is what an Airspy Mini did on
17.12.2026 (under 2 buffers); libairspy can queue more (RAW_BUFFER_COUNT in
airspy.c of fc61ab6).

As on Windows, the stream dies when the thread that called airspy_start_rx
ends: libairspy submits the first USB transfers from that thread (seen on the
owner's PC with an Airspy Mini on 08.12.2026).
"""
import ctypes
import threading
import time

import numpy as np

import sim

BUFFER = 65536              # complex samples of one callback (262144 bytes of raw samples)
QUEUED = 8                  # buffers queued in the library; one more can be in the making
STALE = 2                   # buffers of the old frequency after a retune: as measured 17.12.2026
SERIAL = 0x35AC63DC2B1A5A9F


class Transfer(ctypes.Structure):
    """airspy_transfer_t, written from airspy.h on its own (not taken from
    the program, so a wrong layout there shows)."""
    _fields_ = [('device', ctypes.c_void_p), ('ctx', ctypes.c_void_p),
                ('samples', ctypes.c_void_p), ('sample_count', ctypes.c_int),
                ('dropped_samples', ctypes.c_uint64), ('sample_type', ctypes.c_int)]


class FakeAirspyLib(object):
    def __init__(self, air=None, serials=(SERIAL,), rates=(6000000, 3000000), fail=None,
                 auto=True, stale=STALE, faults=()):
        self.air = air if air is not None else sim.Air()
        self.serials = list(serials)
        self.rates = list(rates)
        self.fail = dict(fail or {})       # function name -> return code
        self.auto = auto                   # False: the test pushes the buffers itself
        self.stale = stale
        self.faults = list(faults)         # sim.Fault of 'read_samples': the stream stalls
        self.calls = []                    # (name, argument) in order
        self.fs, self.fc = 0, 100e6
        self.open_handles = 0
        self.streaming = False
        self.hung_threads = 0
        self.closed_under_call = 0
        self.buffers = 0
        self._old = []                     # frequencies of the queued buffers
        self._callback = None
        self._thread = None
        self._stop = threading.Event()
        self._holders = []                 # threads that have a USB transfer of the stream

    def _done(self, name, arg=None, ok=0):
        self.calls.append((name, arg))
        return self.fail.get(name, ok)

    def names(self):
        return [n for n, _ in self.calls]

    # --- the functions of libairspy
    def airspy_list_devices(self, serials, count):
        if serials:
            for i, s in enumerate(self.serials[:count]):
                serials[i] = s
        return self._done('airspy_list_devices', ok=len(self.serials[:count] if serials else self.serials))

    def _open(self, name, device, arg):
        rc = self._done(name, arg)
        if rc == 0 and not self.serials:
            rc = -5
        if rc == 0:
            device._obj.value = 0x1000
            self.open_handles += 1
        return rc

    def airspy_open(self, device):
        return self._open('airspy_open', device, None)

    def airspy_open_sn(self, device, serial):
        if serial not in self.serials:
            return self._done('airspy_open_sn', serial, ok=-5)
        return self._open('airspy_open_sn', device, serial)

    def airspy_close(self, device):
        if self.streaming:
            self.airspy_stop_rx(device)
        self.open_handles -= 1
        return self._done('airspy_close')

    def airspy_get_samplerates(self, device, buf, n):
        if n == 0:
            buf[0] = len(self.rates)
        else:
            for i in range(n):
                buf[i] = self.rates[i]
        return self._done('airspy_get_samplerates', n)

    def airspy_set_samplerate(self, device, rate):
        self.fs = rate
        return self._done('airspy_set_samplerate', rate)

    def airspy_set_sample_type(self, device, kind):
        return self._done('airspy_set_sample_type', kind)

    def airspy_set_freq(self, device, hz):
        if self.streaming and not self._old:
            self._old = [self.fc] * self.stale
        self.fc = float(hz)
        self._control_transfer()
        return self._done('airspy_set_freq', hz)

    def airspy_set_linearity_gain(self, device, value):
        return self._done('airspy_set_linearity_gain', value)

    def airspy_set_sensitivity_gain(self, device, value):
        self._control_transfer()
        return self._done('airspy_set_sensitivity_gain', value)

    def airspy_set_rf_bias(self, device, value):
        return self._done('airspy_set_rf_bias', value)

    def airspy_start_rx(self, device, callback, ctx):
        rc = self._done('airspy_start_rx')
        if rc:
            return rc
        self._callback = callback
        self._holders = [threading.current_thread()]
        self._old = []
        self.streaming = True
        self._stop.clear()
        if self.auto:
            self._thread = threading.Thread(target=self._consumer, daemon=True)
            self._thread.start()
        return 0

    def airspy_stop_rx(self, device):
        self._stop.set()
        t, self._thread = self._thread, None
        if t is not None:
            t.join(10)
        self.streaming = False
        return self._done('airspy_stop_rx')

    def _control_transfer(self):
        """As on Windows with libusb 1.0.20 (log of 22.12.2026): a synchronous
        call handles the events of the library while it waits, and may put a
        buffer of the stream back into the queue from the calling thread. Here
        it always does."""
        if self.streaming:
            self._holders.append(threading.current_thread())

    def _starter_ended(self):
        """True, and the stream is over, when a thread has ended that started
        the stream or called the library while it ran."""
        if self.streaming and not all(t.is_alive() for t in self._holders):
            self.streaming = False
        return not self.streaming

    def airspy_is_streaming(self, device):
        self._starter_ended()
        return 1 if self.streaming else 0

    def airspy_error_name(self, code):
        return b'AIRSPY_ERROR_FAKE'

    # --- the stream
    def push(self, samples, dropped=0):
        """Call the callback with ``samples`` (complex), like the consumer thread."""
        data = np.ascontiguousarray(samples, dtype=np.complex64)
        t = Transfer()
        t.samples = data.ctypes.data
        t.sample_count = data.size
        t.dropped_samples = dropped
        t.sample_type = 0
        rc = self._callback(ctypes.cast(ctypes.pointer(t), self._callback.argtypes[0]))
        data[:] = 7.              # the library reuses its buffer: it has to be copied
        if rc:
            self.streaming = False
        return rc

    def make_buffer(self):
        fc = self._old.pop() if self._old else self.fc
        self.buffers += 1
        return self.air.iq(fc, float(self.fs), BUFFER, int(fc // 1000) + self.buffers)

    def _consumer(self):
        while not self._stop.is_set():
            for f in self.faults:
                if f.action == 'hang' and f.when(self.buffers + 1, self.fc) and not f.hits:
                    f.hits += 1
                    self.hung_threads += 1
                    time.sleep(f.hang_s)
            x = self.make_buffer()
            if self._stop.is_set() or self._starter_ended() or self.push(x):
                break
            time.sleep(0.001)


class PacedAirspyLib(FakeAirspyLib):
    """For speed measurements (V23, stage 8b): a buffer is complete every
    BUFFER / fs seconds, as from a device, and always holds the same noise (made
    once, so that the stand-in itself costs little CPU). A model of the queue of
    libairspy: when more than QUEUED complete buffers wait for the callback, the
    older ones are lost and counted in dropped_samples. Real losses on a
    computer with a device were never measured."""

    def __init__(self, **kw):
        super().__init__(**kw)
        rng = np.random.RandomState(1)
        self._block = ((rng.randn(BUFFER) + 1j * rng.randn(BUFFER)) * 0.03).astype(np.complex64)

    def _consumer(self):
        period = BUFFER / float(self.fs)
        t0, k = time.perf_counter(), 0           # k: the next buffer
        while not self._stop.is_set():
            now = time.perf_counter()
            ready = t0 + (k + 1) * period
            if now < ready:
                self._stop.wait(ready - now)
                continue
            if self._starter_ended():
                break
            waiting = int((now - t0) / period) - k
            lost = max(0, waiting - QUEUED)
            k += lost + 1
            self.buffers += 1
            if self.push(self._block.copy(), lost * BUFFER):
                break

