"""V23, stage 7: Airspy Mini through libairspy (ctypes).

Written from airspy.h and airspy.c of airspy/airspyone_host (commit fc61ab6)
and tested on a stand-in for the library (tests/fake_airspy.py). First run
with an Airspy Mini (Windows, libairspy 1.0.10) on 08.12.2026.

On Windows a USB transfer is cancelled when the thread that submitted it ends,
and the scan calls the receiver from short-lived threads (run_with_timeout).
airspy_start_rx submits the first transfers from the calling thread; a later
call (set_freq, gain) handles libusb events while it waits and may submit one
again (PC, 22.12.2026, LIBUSB_DEBUG=4). So while the stream runs, every call
that does USB I/O is made by one thread that stays until the stream is stopped.

libairspy calls ``_on_samples`` from its own thread with float32 I/Q for as
long as the stream runs. The callback only copies the buffer into a ring.
After a retune, a new gain or a new sample rate the ring starts again (a new
generation) and the first ``profile.settle_samples`` received are thrown
away: the library still holds buffers of the old setting in its own queue. A
buffer that comes late means the queue may be full; then more is thrown away.

Every call into the library goes through gate.call (gate.py); closing stops
the stream first. The library is not part of this package: drivers/README.md
says where to get it.
"""
import collections
import ctypes
import logging
import os
import queue
import sys
import threading
import time

import numpy as np

from wwb_scanner.receivers import Receiver, SamplesDropped, corrected_hz, gate

logger = logging.getLogger(__name__)

LIBRARY_ENV = 'WWB_AIRSPY_LIB'      # full path of the library, overrides the search
SAMPLE_FLOAT32_IQ = 0               # enum airspy_sample_type
STREAMING = 1                       # AIRSPY_TRUE
BYTES_PER_SAMPLE = 8                # float32 I, float32 Q
# kept while nothing reads (16 MB); a read that needs more keeps twice what it needs
RING_SAMPLES = 2 * 1024 * 1024
# While the callback is held up (another thread of the program keeps the interpreter) the
# library queues buffers: 8 (RAW_BUFFER_COUNT in airspy.c) and the one being converted. A
# buffer this many buffer times after the one before means that happened, and after a retune
# all that could wait there is thrown away, not only profile.settle_samples.
QUEUE_BUFFERS = 9
LATE_BUFFERS = 1.5                  # TODO-HW: not measured with a device
# a read waits this long on top of the time the samples take
WAIT_S = 3.0
MAX_RATES = 64


class AirspyError(IOError):
    """A call of libairspy failed, or the stream stopped."""


class AirspyNotAvailable(RuntimeError):
    """libairspy is not installed or can not be loaded."""


class Transfer(ctypes.Structure):
    """airspy_transfer_t of airspy.h."""
    _fields_ = [('device', ctypes.c_void_p),
                ('ctx', ctypes.c_void_p),
                ('samples', ctypes.c_void_p),
                ('sample_count', ctypes.c_int),
                ('dropped_samples', ctypes.c_uint64),
                ('sample_type', ctypes.c_int)]


# int (*airspy_sample_block_cb_fn)(airspy_transfer* transfer); __cdecl on Windows
CALLBACK = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(Transfer))

_DEVICE = ctypes.c_void_p
PROTOTYPES = {
    'airspy_list_devices': (ctypes.c_int, [ctypes.POINTER(ctypes.c_uint64), ctypes.c_int]),
    'airspy_open': (ctypes.c_int, [ctypes.POINTER(_DEVICE)]),
    'airspy_open_sn': (ctypes.c_int, [ctypes.POINTER(_DEVICE), ctypes.c_uint64]),
    'airspy_close': (ctypes.c_int, [_DEVICE]),
    'airspy_get_samplerates': (ctypes.c_int, [_DEVICE, ctypes.POINTER(ctypes.c_uint32),
                                              ctypes.c_uint32]),
    'airspy_set_samplerate': (ctypes.c_int, [_DEVICE, ctypes.c_uint32]),
    'airspy_set_sample_type': (ctypes.c_int, [_DEVICE, ctypes.c_int]),
    'airspy_set_freq': (ctypes.c_int, [_DEVICE, ctypes.c_uint32]),
    'airspy_set_sensitivity_gain': (ctypes.c_int, [_DEVICE, ctypes.c_uint8]),
    'airspy_set_rf_bias': (ctypes.c_int, [_DEVICE, ctypes.c_uint8]),
    'airspy_start_rx': (ctypes.c_int, [_DEVICE, CALLBACK, ctypes.c_void_p]),
    'airspy_stop_rx': (ctypes.c_int, [_DEVICE]),
    'airspy_is_streaming': (ctypes.c_int, [_DEVICE]),
    'airspy_error_name': (ctypes.c_char_p, [ctypes.c_int]),
}


def library_candidates(platform=None, env=None):
    """Names and paths tried for libairspy, in this order."""
    platform = sys.platform if platform is None else platform
    env = os.environ if env is None else env
    if env.get(LIBRARY_ENV):
        return [env[LIBRARY_ENV]]
    if platform == 'win32':
        # next to rtlsdr.dll (the Scripts folder of the environment), then the system search
        return [os.path.join(sys.prefix, 'Scripts', 'airspy.dll'), 'airspy.dll']
    if platform == 'darwin':
        return ['/opt/homebrew/lib/libairspy.dylib', '/usr/local/lib/libairspy.dylib',
                'libairspy.dylib']
    return ['libairspy.so', 'libairspy.so.0']


def load_library():
    """libairspy with the argument types of the functions used."""
    errors = []
    for path in library_candidates():
        try:
            lib = ctypes.CDLL(path)
        except OSError as exc:
            errors.append('%s: %s' % (path, exc))
            continue
        for name, (restype, argtypes) in PROTOTYPES.items():
            fn = getattr(lib, name, None)
            if fn is None:
                raise AirspyNotAvailable('The library %s has no function %s: it is not a usable '
                                         'libairspy (see drivers/README.md).' % (path, name))
            fn.restype, fn.argtypes = restype, argtypes
        return lib
    raise AirspyNotAvailable('libairspy was not found (see drivers/README.md; the variable %s can '
                             'name the file). Tried: %s' % (LIBRARY_ENV, '; '.join(errors)))


def serial_numbers(lib):
    """Serial numbers (16 hex digits) of the connected Airspy receivers."""
    n = lib.airspy_list_devices(None, 0)
    if n <= 0:
        return []
    buf = (ctypes.c_uint64 * n)()
    n = lib.airspy_list_devices(buf, n)
    return ['%016X' % buf[i] for i in range(max(n, 0))]


def _serve(jobs):
    """The thread that holds the stream: makes the calls put into ``jobs``."""
    while True:
        job = jobs.get()
        if job is None:
            return
        fn, args, result, done = job
        try:
            result.append((True, fn(*args)))
        except BaseException as exc:
            result.append((False, exc))
        done.set()


def available_serial_numbers():
    """serial_numbers, or [] when the library is not there."""
    try:
        return serial_numbers(load_library())
    except AirspyNotAvailable as exc:
        logger.debug('%s', exc)
        return []


class AirspyReceiver(Receiver):
    name = 'airspy'
    # V23: what read() returns; the engine f32 (scanner/dsp.py) sets complex64
    sample_dtype = np.complex128

    @staticmethod
    def get_device_serial_addresses():
        """As pyrtlsdr's RtlSdr lists them (dongles.resolve)."""
        return serial_numbers(load_library())

    def __init__(self, serial_number=None, device_index=None, lib=None):
        from wwb_scanner.receivers.profile import AIRSPY_MINI
        self._profile = AIRSPY_MINI
        self._lib = load_library() if lib is None else lib
        self.wait_s = WAIT_S
        self.peak = 0.               # largest |I| or |Q| received, before limiting to 1
        self._cond = threading.Condition()
        self._ring = collections.deque()     # bytes of whole buffers
        self._head = 0               # bytes of the first buffer already used
        self.buffered = 0            # samples in the ring
        self._generation = 0
        self._skip = 0               # samples still to throw away
        self._discard = 0            # samples to throw away in this generation, all told
        self._arrived = 0            # buffers received in this generation
        self.late_after = LATE_BUFFERS   # buffer periods; inf: tools/airspy_probe.py, which measures the queue
        self._behind = 0             # buffers that may still wait in the library's queue
        self._buffer = 65536         # samples of one buffer of the library
        self._arrival = None         # when the last buffer came, by self._clock
        self._clock = time.perf_counter     # fine on Windows too, unlike monotonic before 3.13
        self._wanted = 0             # samples the running read needs
        self._dropped = 0            # samples lost since the last read looked
        self._callback_error = None
        self._streaming = False
        self._tuned_hz = None
        self._transfers = 0          # buffers since the stream was started
        self._started_at = self._last_transfer = 0.
        self._jobs = None            # calls for the thread that holds the stream
        self._owner = None           # that thread
        self._usb_lock = threading.Lock()    # guards _jobs and the calls made without it
        self._closing = False
        self._failed = False
        self._handle = None
        self._sample_rate = None
        self._gain = None
        self._callback = CALLBACK(self._on_samples)     # kept: the library calls it
        self._open(serial_number, device_index)

    # --- opening and closing
    def _check(self, what, code):
        if code != 0:
            name = self._lib.airspy_error_name(code)
            raise AirspyError('%s failed: %s (%d)'
                              % (what, name.decode('ascii', 'replace') if name else '?', code))

    def _open(self, serial_number, device_index):
        serials = serial_numbers(self._lib)
        if serial_number:
            serial = str(serial_number)
        elif serials:
            ok = isinstance(device_index, int) and 0 <= device_index < len(serials)
            serial = serials[device_index if ok else 0]
        else:
            serial = None
        handle = ctypes.c_void_p()
        if serial is None:
            self._check('airspy_open', self._lib.airspy_open(ctypes.byref(handle)))
        else:
            try:
                number = int(serial, 16)
            except ValueError:
                raise AirspyError('%r is not the serial number of an Airspy' % serial)
            self._check('airspy_open_sn',
                        self._lib.airspy_open_sn(ctypes.byref(handle), number))
        self._handle = handle
        self.serial = serial
        try:
            # first: the list of sample rates depends on the sample type
            self._check('airspy_set_sample_type',
                        self._lib.airspy_set_sample_type(handle, SAMPLE_FLOAT32_IQ))
            self.sample_rates = self._read_sample_rates()
            self._check('airspy_set_rf_bias', self._lib.airspy_set_rf_bias(handle, 0))
            p = self._profile
            self.sample_rate = (p.default_sample_rate if p.default_sample_rate in self.sample_rates
                                else max(self.sample_rates))
            self.gain = p.default_gain
        except BaseException:
            self.close()
            raise

    def _read_sample_rates(self):
        count = ctypes.c_uint32 * 1
        first = count()
        self._check('airspy_get_samplerates',
                    self._lib.airspy_get_samplerates(self._handle, first, 0))
        n = first[0]
        if not 0 < n <= MAX_RATES:
            raise AirspyError('airspy_get_samplerates: %d sample rates' % n)
        rates = (ctypes.c_uint32 * n)()
        self._check('airspy_get_samplerates',
                    self._lib.airspy_get_samplerates(self._handle, rates, n))
        usable = tuple(r for r in self._profile.sample_rates if r in list(rates))
        if not usable:
            raise AirspyError('This Airspy offers %s: the program supports %s of the %s.' % (
                ', '.join('%g MS/s' % (r / 1e6) for r in rates),
                ' and '.join('%g MS/s' % (r / 1e6) for r in self._profile.sample_rates),
                self._profile.name))
        return usable

    @property
    def profile(self):
        return self._profile

    @property
    def device_opened(self):
        """gate.call refuses a call when this is False."""
        return self._handle is not None and not self._failed and not self._closing

    @property
    def is_open(self):
        return self.device_opened

    def close(self):
        with self._cond:
            if self._handle is None or self._closing:
                return
            self._closing = True
            self._cond.notify_all()          # a waiting read ends
        with gate.quiet(self) as ok:
            if not ok:
                logger.error('The Airspy is not closed: a call on it did not end. Unplug it and '
                             'plug it back in.')
                return
            # without self._cond: stop_rx waits for the thread that runs the callback
            try:
                self._stop()
            finally:
                handle, self._handle = self._handle, None
                self._check('airspy_close', self._lib.airspy_close(handle))

    # --- the stream
    def _new_generation(self):
        with self._cond:
            self._generation += 1
            self._ring.clear()
            self._head = 0
            self.buffered = 0
            self._skip = max(self._profile.settle_samples, self._behind * self._buffer)
            self._discard = self._skip
            self._arrived = 0
            self._dropped = 0

    def _usb(self, fn, *args):
        """``fn(*args)`` of the library: on the thread that holds the stream
        while there is one (see the top of the file), else right here."""
        with self._usb_lock:
            if self._jobs is None:
                return fn(*args)
            result, done = [], threading.Event()
            self._jobs.put((fn, args, result, done))
        done.wait()
        returned, value = result[0]
        if not returned:
            raise value
        return value

    def _start(self):
        if not self._streaming:
            self._callback_error = None
            self._transfers = 0
            self._arrival, self._behind = None, 0
            self._started_at = self._last_transfer = time.monotonic()
            jobs = queue.Queue()
            owner = threading.Thread(target=_serve, args=(jobs,), daemon=True,
                                     name='wwb-airspy-stream')
            owner.start()
            with self._usb_lock:
                self._jobs, self._owner = jobs, owner
            try:
                self._check('airspy_start_rx', self._usb(
                    self._lib.airspy_start_rx, self._handle, self._callback, None))
            except BaseException:
                self._end_owner()
                raise
            self._streaming = True

    def _end_owner(self):
        with self._usb_lock:
            jobs, self._jobs = self._jobs, None
            owner, self._owner = self._owner, None
            if jobs is not None:
                jobs.put(None)       # after the calls already waiting
        if owner is not None:
            owner.join(5)

    def _stop(self):
        if self._streaming:
            self._streaming = False
            try:
                code = self._usb(self._lib.airspy_stop_rx, self._handle)
                if code != 0:
                    logger.warning('airspy_stop_rx failed (%d)', code)
            finally:
                self._end_owner()           # only now: the transfers are cancelled

    def _on_samples(self, transfer):
        """Called by libairspy in its own thread: copy, nothing else."""
        try:
            t = transfer.contents
            generation = self._generation
            data = ctypes.string_at(t.samples, t.sample_count * BYTES_PER_SAMPLE)
            self._transfers += 1
            self._last_transfer = time.monotonic()
            now, before = self._clock(), self._arrival
            self._arrival = now
            with self._cond:
                late = (before is not None and self._sample_rate
                        and now - before > self.late_after * t.sample_count / float(self._sample_rate))
                self._buffer = t.sample_count
                if late:
                    self._behind = QUEUE_BUFFERS
                    logger.debug('an Airspy buffer came %.0f ms after the one before', 1000 * (now - before))
                elif self._behind:
                    self._behind -= 1
                if self._closing or generation != self._generation:
                    return 0
                if late and self._arrived * t.sample_count < self._profile.settle_samples:
                    more = (self._arrived + QUEUE_BUFFERS) * t.sample_count - self._discard
                    if more > 0:
                        self._skip += more
                        self._discard += more
                self._arrived += 1
                self._ring.append(data)
                self.buffered += t.sample_count
                self._dropped += t.dropped_samples
                cap = max(RING_SAMPLES, 2 * (self._skip + self._wanted))
                while self.buffered > cap and len(self._ring) > 1:
                    # nothing reads: the oldest samples go
                    old = (len(self._ring.popleft()) - self._head) // BYTES_PER_SAMPLE
                    self._head = 0
                    self.buffered -= old
                    self._skip = max(0, self._skip - old)
                self._cond.notify_all()
            return 0
        except BaseException as exc:      # an exception can not cross into the library
            self._callback_error = exc
            return -1                     # stops the stream; read() raises

    def _take(self, n):
        """``n`` samples from the front of the ring (self._cond is held)."""
        parts, left = [], n * BYTES_PER_SAMPLE
        while left:
            first = self._ring[0]
            piece = first[self._head:self._head + left]
            parts.append(piece)
            left -= len(piece)
            self._head += len(piece)
            if self._head >= len(first):
                self._ring.popleft()
                self._head = 0
        self.buffered -= n
        return b''.join(parts)

    def _skip_old(self):
        while self._skip and self.buffered:
            have = (len(self._ring[0]) - self._head) // BYTES_PER_SAMPLE
            n = min(have, self._skip)
            self._head += n * BYTES_PER_SAMPLE
            if n == have:
                self._ring.popleft()
                self._head = 0
            self._skip -= n
            self.buffered -= n

    def tune(self, freq_hz):
        with gate.call(self):
            self._check('airspy_set_freq',
                        self._usb(self._lib.airspy_set_freq, self._handle,
                                  int(round(corrected_hz(self, freq_hz)))))
            self._tuned_hz = freq_hz
            self._new_generation()
            self._start()

    def read(self, n):
        from wwb_scanner.scanner.sample_processing import SdrTimeout
        n = int(n)
        with gate.call(self):
            if not self._streaming:
                self._new_generation()
                self._start()
            with self._cond:
                self._wanted = n
                try:
                    data = self._wait_for(n, SdrTimeout)
                finally:
                    self._wanted = 0
        return self._samples(data)

    def _samples(self, data):
        """The float32 I/Q ``data`` as ``sample_dtype``, limited to +-1.
        The float I/Q has the scale of the converter (peaks up to 0.69 in the gain survey
        of 24.12.2026; AIRSPY_MINI.clip_level), so the limit is not reached in practice."""
        x = np.frombuffer(data, dtype=np.float32)
        if self.sample_dtype is np.complex64:
            if x.size:      # a view of the received bytes; copied only to limit it
                peak = max(float(x.max()), -float(x.min()))
                self.peak = max(self.peak, peak)
                if not peak <= 1.:
                    x = np.clip(x, -1., 1.)
            return x.view(np.complex64)
        x = x.astype(np.float64)
        if x.size:
            self.peak = max(self.peak, float(np.abs(x).max()))
            np.clip(x, -1., 1., out=x)
        return x.view(np.complex128)

    def _wait_for(self, n, timeout_error):
        limit = self.wait_s + (self._skip + n) / float(self._sample_rate)
        deadline = time.monotonic() + limit
        while True:
            if self._closing:
                raise gate.DongleClosed('the Airspy was closed during a read')
            if self._callback_error is not None:
                self._failed = True
                raise AirspyError('receiving samples failed: %s' % self._callback_error)
            self._skip_old()
            if self._dropped:
                lost, self._dropped = self._dropped, 0
                self._ring.clear()
                self._head = 0
                self.buffered = 0
                exc = SamplesDropped('%d samples were lost on the way from the Airspy' % lost)
                exc.lost = lost
                raise exc
            if not self._skip and self.buffered >= n:
                return self._take(n)
            status = self._lib.airspy_is_streaming(self._handle)
            if status != STREAMING:
                self._failed = True
                logger.error('the Airspy stream ended: %s', self._stream_state(status, n))
                raise AirspyError('the Airspy stopped sending samples (unplugged, or a USB error)')
            left = deadline - time.monotonic()
            if left <= 0:
                raise timeout_error('no samples from the Airspy in %.1f s' % limit)
            self._cond.wait(min(left, 0.05))

    def _stream_state(self, status, n):
        """What was seen when the stream ended, for the log."""
        now = time.monotonic()
        owner = self._owner
        return ('status %d, %d transfers in %.1f s, last %.0f ms ago, %d of %d samples there, '
                'tuned %.3f MHz, starting thread %s'
                % (status, self._transfers, now - self._started_at,
                   1000 * (now - self._last_transfer), self.buffered, n,
                   (self._tuned_hz or 0) / 1e6,
                   'alive' if owner is not None and owner.is_alive() else 'gone'))

    # --- settings
    @property
    def sample_rate(self):
        return self._sample_rate

    @sample_rate.setter
    def sample_rate(self, hz):
        if hz not in self.sample_rates:
            raise AirspyError('The sample rate %r Hz is not one of %s.' % (
                hz, ', '.join('%d' % r for r in self.sample_rates)))
        hz = int(hz)
        with gate.call(self):
            if hz == self._sample_rate:
                return
            self._stop()
            self._check('airspy_set_samplerate',
                        self._lib.airspy_set_samplerate(self._handle, hz))
            self._sample_rate = hz
            self._new_generation()

    @property
    def gain(self):
        return self._gain

    @gain.setter
    def gain(self, index):
        p = self._profile
        value = float(int(round(min(max(float(index), p.gain_min), p.gain_max))))
        with gate.call(self):
            # profile.gain_mode: more gain before the mixer, less after it
            self._check('airspy_set_sensitivity_gain',
                        self._usb(self._lib.airspy_set_sensitivity_gain, self._handle, int(value)))
            self._gain = value
            if self._streaming:
                self._new_generation()

    def gains(self):
        p = self._profile
        return [float(g) for g in range(int(p.gain_min), int(p.gain_max) + 1)]

    def __repr__(self):
        return '<AirspyReceiver %s>' % self.serial
