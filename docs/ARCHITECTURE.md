# Architecture

## Data flow of a scan

1. The window (`wwb_scanner/ui/pyside/scanner.py`) hands the settings to
   `wwb_scanner/service.py`, which runs a `Scanner` (`wwb_scanner/scanner/main.py`).
   The core never imports the window; it reports through `wwb_scanner/events.py`.
2. `Scanner` opens the receiver (`wwb_scanner/scanner/sdrwrapper.py`; the profile of the
   settings chooses `wwb_scanner/receivers/rtlsdr.py` or `wwb_scanner/receivers/airspy.py`)
   and builds one `SampleSet` per tile.
3. `SampleCollection.scan_all_freqs` walks the tiles. A tile tunes, throws away
   `NUM_SAMPLES_DISCARDED` samples, reads once
   (`wwb_scanner/scanner/sample_processing.py`) and goes to `process_samples`
   (PSD: the engine of `wwb_scanner/scanner/dsp.py`; the default is
   `wwb_scanner/scanner/psd.py`) in the one worker thread of
   `wwb_scanner/scanner/pipeline.py` while the next tile is received (at most
   two tiles accepted, order kept). A clipped or re-read tile, every tile read
   again after the loop, and all tiles with `processing.pipeline` off are
   processed in the scan thread. The dongle is used by the scan thread only.
   An error in the processing ends the scan; what was measured is kept.
4. `on_sample_set_processed` (under a lock; in the thread that processed) puts the kept bins into a `Spectrum`
   (`wwb_scanner/scan_objects/spectrum.py`).
5. After the last tile the spectrum is cropped to the ranges, cleaned
   (`wwb_scanner/scanner/cleanup.py`) and saved to the history
   (`wwb_scanner/utils/dbstore.py`).
6. Export and import: `wwb_scanner/file_handlers/exporters.py`,
   `wwb_scanner/file_handlers/importers.py`.

## Module map

Core and service
- `wwb_scanner/__init__.py`: package.
- `wwb_scanner/core.py`: JSON base classes.
- `wwb_scanner/service.py`: runs a scan for the window or a script.
- `wwb_scanner/events.py`: event bus of the core.
- `wwb_scanner/limits.py`: frequency range of the dongle.
- `wwb_scanner/paths.py`: data folders.
- `wwb_scanner/portable.py`: the portable program.
- `wwb_scanner/dllpath.py`: finds the dongle DLL on Windows; on Linux and macOS our built
  librtlsdr (`drivers/rtlsdr-scanner-v8/CMakeLists.txt`), when installed.
- `wwb_scanner/dongles.py`: serial numbers and calibrations per dongle.
- `wwb_scanner/bands.py`: country and system bands.
- `wwb_scanner/log_config.py`: logging.

Receivers and driver
- `wwb_scanner/receivers/__init__.py`: the `Receiver` interface.
- `wwb_scanner/receivers/gate.py`: no dongle is closed under a USB call.
- `wwb_scanner/receivers/rtlsdr.py`: RTL-SDR backend, IF filter.
- `wwb_scanner/receivers/airspy.py`: Airspy Mini backend (ctypes to libairspy, never run
  with a device).
- `wwb_scanner/receivers/profile.py`: what each kind of receiver can do (limits, gain unit).
- `wwb_scanner/scan_dll/__init__.py`: extra functions of the scanner DLL.

Scanning and DSP
- `wwb_scanner/scanner/__init__.py`: package.
- `wwb_scanner/scanner/main.py`: scan sequence, tiles, banded gain, finishing.
- `wwb_scanner/scanner/sample_processing.py`: tiles, overload, images, peak checks.
- `wwb_scanner/scanner/rtl_heuristics.py`: pure functions for tiles read with two gains.
- `wwb_scanner/scanner/pipeline.py`: the worker thread that processes tiles.
- `wwb_scanner/scanner/config.py`: settings, their limits, tested defaults, samples of a tile.
- `wwb_scanner/scanner/dsp.py`: the processing engines (`processing.backend`): `reference`
  (default), `opt64` (bit for bit the same), `f32` (single precision, within 0.01 dB);
  `processing.dsp_threads` for the last two.
- `wwb_scanner/scanner/psd.py`: Welch PSD.
- `wwb_scanner/scanner/level_cal.py`: the place for a level calibration; not used.
- `wwb_scanner/scanner/windows.py`: FFT windows.
- `wwb_scanner/scanner/cleanup.py`: ripple, own spurs and lines, floor.
- `wwb_scanner/scanner/gain_cal.py`: calibration of the real gain steps.
- `wwb_scanner/scanner/gain_plan.py`: own gain per band (A+).
- `wwb_scanner/scanner/gain_profile.py`: Suggest gain.
- `wwb_scanner/scanner/sdrwrapper.py`: open and close the dongle.
- `wwb_scanner/scanner/scan_timing.py`: time per step of a scan.
- `wwb_scanner/scanner/watchdog.py`: thread stacks of a stuck scan.

Scans and files
- `wwb_scanner/scan_objects/__init__.py`: package.
- `wwb_scanner/scan_objects/spectrum.py`: points of a scan and metadata.
- `wwb_scanner/scan_objects/samplearray.py`: array of points.
- `wwb_scanner/scan_objects/passes.py`: several passes of one scan.
- `wwb_scanner/scan_objects/receiver_info.py`: the receiver named in a saved scan.
- `wwb_scanner/file_handlers/__init__.py`: package.
- `wwb_scanner/file_handlers/exporters.py`: WWB CSV, sdb2, sdb3, WSM CSV.
- `wwb_scanner/file_handlers/importers.py`: the same formats, with limits.
- `wwb_scanner/utils/__init__.py`: package.
- `wwb_scanner/utils/dbstore.py`: history of scans.
- `wwb_scanner/utils/numpyjson.py`: numpy in JSON, safe npz loading.
- `wwb_scanner/utils/config.py`: settings objects with fixed keys.
- `wwb_scanner/utils/color.py`: colours of scans.
- `wwb_scanner/utils/dbmath.py`: dB conversions.

Window (PySide6; QML in `wwb_scanner/ui/pyside/qml`)
- `wwb_scanner/ui/__init__.py`: package.
- `wwb_scanner/ui/launch.py`: entry point.
- `wwb_scanner/ui/selftest.py`: `--selftest` of the portable program.
- `wwb_scanner/ui/pyside/__init__.py`: resources.
- `wwb_scanner/ui/pyside/main.py`: application, style, error hooks.
- `wwb_scanner/ui/pyside/qt.py`: Qt binding.
- `wwb_scanner/ui/pyside/scanner.py`: scan controls and scan thread.
- `wwb_scanner/ui/pyside/graph.py`: graph model, decimation, export calls.
- `wwb_scanner/ui/pyside/bands_qt.py`: bands for QML.
- `wwb_scanner/ui/pyside/device_config.py`: dongle list.
- `wwb_scanner/ui/pyside/status.py`: status line and error dialog.
- `wwb_scanner/ui/pyside/utils.py`: Qt helpers.

## Invariants and the tests that hold them

| Invariant | Tests |
|---|---|
| Same spectrum as the reference scenarios (with tolerances) | `tests/test_golden.py`, `tests/golden_scenarios.py` |
| Gaps stay gaps in graph and files | `tests/test_v18.py`, `tests/test_v2214_export.py`, `tests/test_qa_stability.py` |
| No dongle is closed under a USB call | `tests/test_v228.py`, `tests/test_v229.py` |
| A hanging USB call ends in a timeout | `tests/test_v181.py`, `tests/test_v2214_reliability.py` |
| `offset_tuning` is never used (bias tee on the V4) | `tests/test_v229.py` |
| IF filter and 25 kHz points at every sample rate | `tests/test_v2210.py` |
| Settings are checked in one place | `tests/test_v2214_settings.py` |
| The core reports through events, no `print` | `tests/test_v221.py` |
| Loading files never runs code | `tests/test_security.py` |
| WWB CSV format | `tests/test_csv_format.py` |

Some tests read source text (`tests/test_v211.py`, `tests/test_v208.py`,
`tests/test_security.py`, `tests/test_v229.py`), and the version markers of
`tools/qa_common.py` search for names inside modules. Check both before moving code.

## RTL-specific code and general code

Written for the RTL2832U and R82xx tuners and their artefacts:
`wwb_scanner/receivers/rtlsdr.py`, `wwb_scanner/scan_dll/__init__.py`,
`wwb_scanner/limits.py`; the constants `NUM_SAMPLES_DISCARDED`, `CLIP_LEVEL`,
the tile keep ratio and centre gap, and the neighbour, image and peak checks in
`wwb_scanner/scanner/sample_processing.py` and
`wwb_scanner/scanner/rtl_heuristics.py`; spurs, comb and ripple in
`wwb_scanner/scanner/cleanup.py`; the gain steps in
`wwb_scanner/scanner/gain_cal.py`, `wwb_scanner/scanner/gain_plan.py` and
`wwb_scanner/scanner/gain_profile.py`.

History, file formats and bands do not depend on the receiver.

Drivers: `drivers/rtlsdr-scanner-v8` is the current one, see `drivers/README.md`.

## Scaling (Масштабирование): a plan, there is no code for it

For a receiver to come with many times more data. No such device is here; nothing below
was measured on one.

- **Assumptions.** A stream of about 1 GB/s: 240 MS/s of 14-16 bit I/Q in two bytes each
  (240e6 x 2 x 2 = 960 MB/s).
- **Time of a tile and number of tiles.** With the same 25 kHz points and the same number
  of Welch segments a tile has samples in proportion to the sample rate, so its time of
  reception stays (81920 / 2.4 MS/s = 34 ms; at 240 MS/s about 8.19 million samples, again
  34 ms) plus the retune and settling of that device. The tiles are as much wider as the
  rate is higher (step 0.325 x rate: 78 MHz instead of 0.78), so there are about 100 times
  fewer. A tile of 240 MS/s is just under `MAX_SAMPLES_PER_TILE` (2^23).
- **Native data plane.** Reception into buffers made beforehand, FFT on several threads or
  on a GPU, all in native code; Python gets the result only. A tile as complex128 would be
  about 131 MB, so no copy of it should reach Python. The rules for native code are those
  of the processing engines (C ABI and ctypes, a numpy fallback, no compiler at install).
- **Stream interface and result frame.** A `stream()` of the receiver and a frame with
  frequencies, PSD, time and flags of lost samples. Not to be introduced before there is a
  device.
- **Own lines.** One map of the lines a receiver makes itself, for every receiver and
  frequency, instead of `hf_lines` below 31 MHz.
- **Graph and storage.** The graph reduces points by minimum and maximum and gets a
  waterfall; scans are stored in blocks.
- **The CPU path stays the reference**: results of a GPU differ between vendors, so they
  are compared with `reference` and never replace it as the standard.

In place already (no behaviour changes): `DeviceProfile.sample_format` and `capabilities`,
`scanner/level_cal.py` (not used), `Air.stream` of the simulator (`tests/sim.py`) and the
scaling test `tests/test_scaling_fast_profile.py` with a test profile of 24 MS/s.

