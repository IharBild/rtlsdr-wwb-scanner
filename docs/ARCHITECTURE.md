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
- `wwb_scanner/limits.py`: frequency range of the dongle. `wwb_scanner/paths.py`: data folders.
- `wwb_scanner/portable.py`: the portable program; `wwb_scanner/shortcut.py`: the shortcut with the icon (Windows, pip).
- `wwb_scanner/usb_driver.py`, `wwb_scanner/ui/pyside/usb_driver_qt.py`: dongle driver button (`drivers/winusb-helper`).
- `wwb_scanner/dllpath.py`: finds the dongle DLL on Windows; on Linux and macOS our built
  librtlsdr (`drivers/rtlsdr-scanner-v8/CMakeLists.txt`), when installed.
- `wwb_scanner/dongles.py`: serial numbers and calibrations per dongle and model (`wwb_scanner/models.py`: V3 / V4 / V4L).
- `wwb_scanner/bands.py`: country and system bands; `wwb_scanner/coordination.py`: free ranges and own frequencies (unmeasured is never "free"); `wwb_scanner/scan_summary.py`: what to check in a scan (gaps, overload, marks, calibration) ; an imported file is never "clean". `wwb_scanner/show_import.py`: own frequencies from WWB and WSM files; `wwb_scanner/intermod.py`: intermodulation between them (no Qt). `wwb_scanner/wwb_lists.py`: `.ils` and `.fxl` of free ranges for WWB.
- `wwb_scanner/log_config.py`: logging.

Receivers and driver
- `wwb_scanner/receivers/__init__.py`: the `Receiver` interface.
- `wwb_scanner/receivers/gate.py`: no dongle is closed under a USB call.
- `wwb_scanner/receivers/rtlsdr.py`: RTL-SDR backend, IF filter.
- `wwb_scanner/receivers/librtlsdr.py`: finds and calls the dongle library (ctypes); the program does not use pyrtlsdr
  (GPL v3).
- `wwb_scanner/receivers/airspy.py`: Airspy Mini backend (ctypes to libairspy); the stream is
  started by a thread of its own that lives as long as the stream (see the module).
- `wwb_scanner/receivers/profile.py`: what each kind of receiver can do (limits, gain unit).
- `wwb_scanner/scan_dll/__init__.py`: extra functions of the scanner DLL.

Scanning and DSP
- `wwb_scanner/scanner/__init__.py`: package.
- `wwb_scanner/scanner/main.py`: scan sequence, tiles, banded gain, finishing.
- `wwb_scanner/scanner/sample_processing.py`: tiles, overload, images, peak checks.
- `wwb_scanner/scanner/rtl_heuristics.py`: pure functions for tiles read with two gains.
- `wwb_scanner/scanner/pipeline.py`: the worker thread that processes tiles.
- `wwb_scanner/scanner/config.py`: settings, their limits, tested defaults, samples of a tile.
- `wwb_scanner/scanner/dsp.py`: processing engines (`processing.backend`): `reference`
  (default), `opt64` (bit for bit), `f32` (within 0.01 dB); `processing.dsp_threads`.
- `wwb_scanner/scanner/psd.py`: Welch PSD.
- `wwb_scanner/scanner/level_cal.py`: the place for a level calibration; not used. `wwb_scanner/scanner/windows.py`: FFT windows.
- `wwb_scanner/scanner/cleanup.py`: ripple, own spurs and lines, floor.
- `wwb_scanner/scanner/recheck.py`: View > Narrow check and Watch; `wwb_scanner/scanner/compare.py`: Changes since a scan.
- `wwb_scanner/scanner/gain_cal.py`: calibration of the real gain steps; `wwb_scanner/scanner/fm_scale.py`: "Check the frequency scale" (FM against the 100 kHz grid, V23.2). `wwb_scanner/scanner/cell_ppm.py`: "Measure ppm (4G/5G)", `wwb_scanner/scanner/cell_dsp.py`: its signal processing, `tools/cell_ppm.py`: the console.
- `wwb_scanner/scanner/gain_plan.py`: own gain per band (A+).
- `wwb_scanner/scanner/gain_profile.py`: Suggest gain.
- `wwb_scanner/scanner/sdrwrapper.py`: open and close the dongle.
- `wwb_scanner/scanner/scan_timing.py`: time per step of a scan.
- `wwb_scanner/scanner/watchdog.py`: thread stacks of a stuck scan.

Scans and files
- `wwb_scanner/scan_objects/__init__.py`: package.
- `wwb_scanner/scan_objects/spectrum.py`: points of a scan and metadata.
- `wwb_scanner/scan_objects/samplearray.py`: array of points; `wwb_scanner/scan_objects/peak.py`: peak per tile.
- `wwb_scanner/scan_objects/passes.py`: several passes of one scan.
- `wwb_scanner/scan_objects/receiver_info.py`: the receiver named in a saved scan.
- `wwb_scanner/file_handlers/__init__.py`: package.
- `wwb_scanner/file_handlers/exporters.py`: WWB CSV, sdb2, sdb3, WSM CSV.
- `wwb_scanner/file_handlers/importers.py`: the same formats, with limits.
- `wwb_scanner/utils/__init__.py`: package.
- `wwb_scanner/utils/dbstore.py`: history of scans; `wwb_scanner/session.py`: scans + venue in a zip. Window language: `wwb_scanner/ui/pyside/i18n.py`, texts in `wwb_scanner/ui/pyside/translations/__init__.py`, `wwb_scanner/ui/pyside/translations/rus.py`, `wwb_scanner/ui/pyside/translations/pol.py`, `wwb_scanner/ui/pyside/translations/ukr.py`, `wwb_scanner/ui/pyside/translations/bel.py`.
- `wwb_scanner/utils/numpyjson.py`: numpy in JSON, safe npz loading. `wwb_scanner/utils/atomic.py`: flush and rename with retries (calibrations).
- `wwb_scanner/utils/config.py`: settings objects with fixed keys.
- `wwb_scanner/utils/color.py`: colours of scans.
- `wwb_scanner/utils/dbmath.py`: dB conversions.

Window (PySide6; QML in `wwb_scanner/ui/pyside/qml`)
- `wwb_scanner/ui/__init__.py`: package.
- `wwb_scanner/ui/launch.py`: entry point.
- `wwb_scanner/ui/selftest.py`: `--selftest` of the portable program.
- `wwb_scanner/ui/pyside/__init__.py`: resources.
- `wwb_scanner/ui/pyside/main.py`: application, style, error hooks; `wwb_scanner/ui/pyside/textsize.py`: text size.
- `wwb_scanner/ui/pyside/qt.py`: Qt binding; `wwb_scanner/ui/pyside/graphics_choice.py`: --graphics back end; `wwb_scanner/ui/pyside/single_instance.py`: one copy at a time (lock file); `wwb_scanner/ui/pyside/stall_watch.py`: logs where the window is stuck (no answer for 0.5 s) and which frame phase is slow. `wwb_scanner/crash_trace.py`: `logs/crash.txt` (stacks of all threads after a native crash) and the flag `logs/running.flag` (the next start logs a run that did not end normally).
- `wwb_scanner/ui/pyside/scanner.py`: scan controls and scan thread.
- `wwb_scanner/ui/pyside/graph.py`: scans on the graph, decimation, export calls.
- `wwb_scanner/ui/pyside/plot_item.py`, `qml/PlotView.qml`: axes and curves (no Qt Charts or Qt Graphs: GPL v3 only).
  Every curve is painted in the window thread into an image of its own; no Python runs in the render thread.
- `wwb_scanner/ui/pyside/bands_qt.py`: bands for QML; `wwb_scanner/ui/pyside/aids.py`: `coordination.py` and `scan_summary.py` for QML; `wwb_scanner/ui/pyside/hatch_item.py`: hatching of the graph (no Canvas).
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

Drivers (`drivers/README.md`): Windows `drivers/rtlsdr-scanner-v10`, Linux/macOS `drivers/rtlsdr-scanner-v8` (CMake).

## Scaling (Масштабирование): a plan only, no code, nothing measured on a device

- Assumed: about 1 GB/s (240 MS/s, 14-16 bit I/Q in 2 bytes each: 960 MB/s).
- A tile keeps its points and Welch segments, so its reception stays 34 ms (8.2 million
  samples at 240 MS/s, near `MAX_SAMPLES_PER_TILE`); tiles are 100 times wider, so fewer.
- Native data plane: reception into ready buffers, FFT on threads or a GPU; Python gets
  the result only (C ABI and ctypes, numpy fallback, no compiler at install).
- Later: `stream()` and a result frame (frequencies, PSD, time, loss flags) only with a
  device; one map of own lines instead of `hf_lines` below 31 MHz; min/max decimation,
  waterfall, storage in blocks. The CPU path stays the reference (GPUs differ).
- Ready now: `sample_format`, `capabilities`, `scanner/level_cal.py` (not used),
  `Air.stream` (`tests/sim.py`), `tests/test_scaling_fast_profile.py` (24 MS/s).
