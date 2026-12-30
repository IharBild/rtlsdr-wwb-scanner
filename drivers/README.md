# Drivers

The program loads the library itself (`wwb_scanner/receivers/librtlsdr.py`); since 30.12.2026 the
Python package pyrtlsdr is not used any more. `install_dll.py` of `rtlsdr-scanner-v10` works without
it; those of v4 to v9 still ask for it and are kept only for old installations.

## librtlsdr by platform

- Windows: `python drivers\rtlsdr-scanner-v10\install_dll.py` with the environment of the
  scanner active (see `rtlsdr-scanner-v10/README_RU.txt`). Linux and macOS use the
  CMake build of `rtlsdr-scanner-v8` with patches 0011 and 0012 of v10 (below).
- Linux and macOS (V23): the same patched sources, built on the computer. Needs a C compiler,
  cmake, git, pkg-config and libusb 1.0 (Debian / Ubuntu: `apt install build-essential cmake
  git pkg-config libusb-1.0-0-dev`; macOS: `brew install cmake pkg-config libusb`):

  ```bash
  cmake -S drivers/rtlsdr-scanner-v8 -B build-driver
  cmake --build build-driver
  cmake --install build-driver --prefix <Python environment of the scanner>
  ```

  Without it a system librtlsdr is used.
  macOS (V23.2): `install-macos.sh` takes the ready-made `rtlsdr-scanner-v8/macos-arm64/` or
  `macos-x86_64/librtlsdr.dylib` (libusb 1.0.30 linked in, checksums in `macos-SHA256SUMS.txt`),
  built by the CI job "Installer" (run 47691726796, commit 6e5a495) from the same sources and
  this CMake file; build info inside: `strings librtlsdr.dylib | grep "patches of"`. After a change in
  `source/patches` or in `CMakeLists.txt` the job stops until the two files are replaced by the
  ones of its artifact. Without them the script builds from source (needs Command Line Tools). The build was checked in a Linux sandbox without a
  dongle; no scan with a dongle was made on Linux or macOS (`docs/macos-todo.md`).

`rtlsdr-scanner-v4/` - rtlsdr.dll for RTL-SDR Blog V4, scanner build (x64 and x86),
with command line tools, sources (patches 0001-0005 on rtl-sdr-blog aed0ea1), USB model,
A/B test script `dll_ab_test.py` and SHA256SUMS. Read `README_RU.txt` first.

Status: built 02.11.2026, checked on the USB model and in Wine, A/B-tested on a real
RTL-SDR Blog V4 on 04.11.2026 (retune 58 -> 23 ms, PLL always locked) and in use since then.

Known: pyrtlsdr 0.4.0 and newer needs `rtlsdr_set_dithering`, which neither the stock
RTL-SDR Blog DLL nor this build exports -> keep `pyrtlsdr<0.4`, or add a stub (patch 0006).

`rtlsdr-scanner-v5/` (V20.6) - the v4 build plus patch 0006 "i2c retry": a failed tuner
I2C transfer (`i2c wr failed`, LIBUSB_ERROR_PIPE) is repeated up to 3 times with the I2C
repeater switched on again, and `rtlsdr_get_i2c_stats()` reports retries/failures (the
scanner prints them). x64 only. `python install_dll.py` finds the DLL that pyrtlsdr loads,
keeps a copy `.before-v5` and installs; `python install_dll.py rollback` puts it back.
Status: built 10.11.2026, checked on the USB model (forced -9 errors recover, repeater
restored, retune still 9 USB transfers) and in Wine; NOT yet tested on the real dongle.
Tested on the real dongle 11-12.11.2026 (scans, gain survey: 20-23 retries, 0 failures).

`rtlsdr-scanner-v6/` - the v5 build plus the fixes of the driver audit of 12.11.2026
(patches 0007, 0008), only on failure paths: after a tuner transfer that needed a retry
(the tuner may have been reset) all tuner registers are written again from the driver's
copy and the PLL lock is checked again (`rtlsdr_get_tuner_restores()`, console line
"r82xx: tuner registers restored"); after a failed write the next write restores all
registers and skipping redundant writes works again; no retries once the dongle is gone
(NO_DEVICE); `rtlsdr_read_sync()` returns LIBUSB_ERROR_TIMEOUT after 2 s + twice the
reading time instead of blocking for ever (`rtlsdr_set_sync_read_timeout()`). Normal
retunes unchanged (9 USB transfers). `source/build_all.sh` builds everything from pinned
sources; two builds gave bit-identical binaries. x64 only.
Status: built 12.11.2026, checked on the USB model (`source/model`, results for v5 and v6
in `model_results.txt`) and in Wine; NOT yet tested on the real dongle.
Tested on the real dongle 13.11.2026 (qa_pc standard, no-antenna, window: 0 FAIL).

`rtlsdr-scanner-v7/` - the v6 build plus patch 0009: `rtlsdr_set_dithering()` and the GPIO
API of the librtlsdr fork (`rtlsdr_set_gpio_output/_input/_bit`, `rtlsdr_get_gpio_bit`,
`rtlsdr_set_gpio_byte`, `rtlsdr_get_gpio_byte`, `rtlsdr_set_gpio_status`), which pyrtlsdr
0.4+ binds when it is imported (0.5.1 runs on Python 3.10+). Dithering stays on by default;
all v6 scenarios of the USB model give the same results. `install_dll.py` also installs into
a new environment (`<venv>\Scripts\rtlsdr.dll`, found through `wwb_scanner/dllpath.py`).
Status: built 13.11.2026, checked on the USB model and in Wine with Windows Python 3.13 and
pyrtlsdr 0.5.1; NOT yet tested on the real dongle.

Licenses: rtl-sdr GPL-2.0-or-later, libusb LGPL-2.1 (see `source/`).

`rtlsdr-scanner-v8/` (V22.11) - the v7 driver code unchanged, linked with libusb 1.0.30
instead of 1.0.29: libusb 1.0.30 fixes CVE-2026-47104 (one-byte out-of-bounds read in
`parse_iad_array()`) and CVE-2026-23679 (NULL dereference in `parse_interface()`), both a
crash from a malformed USB descriptor (external audit of 22.11.2026, B6 / AUD-10). Same 51
exports; the command line tools are bit-identical to v7; two builds gave bit-identical
files. `install_dll.py` keeps `.before-v8` (v7) for `rollback`.
Status: built 23.11.2026 in the sandbox; tested on the real dongle 23.11.2026 (qa_pc
standard: 0 FAIL, full scan 31-1766 MHz in 155 s). The default driver since V22.12 (the
portable build and the installation steps use it).

`rtlsdr-scanner-v9/` (22.12.2026) - a trial build for Windows x64, **not** the default: v8
plus patch 0010, `rtlsdr_set_tuner_gain_ext()` / `rtlsdr_get_tuner_gain_ext()` (LNA, mixer
and VGA codes set separately; 53 exports). The 29 gain steps and automatic gain write the
same registers as in v8 (VGA code 8), checked on the USB model (`T16`), not on a dongle.
Two builds gave bit-identical DLLs. It is for the measurement `tools/vga_probe.py`; macOS
and Linux stay on v8. `install_dll.py` keeps `.before-v9` for `rollback`.

`rtlsdr-scanner-v10/` (28.12.2026) - Windows x64, the default on Windows (V4 checked 28.12.2026): v8 plus patches
0011 (audit S-2) and 0012 (audit E-4). A failed EEPROM read at open no longer switches the bias tee on, the GPIO
functions write nothing after a failed read, and `rtlsdr_set_bias_tee_gpio()` returns -1 on
failure, so the input switch of the V4 is repeated. Patch 0012 counts failed register writes
(`rtlsdr_get_write_failures()`); the program opens the dongle again when there are any. Patch
0010 of v9 is not part of it. The 51 exports of v8 and the new one. Checked on the USB model (`tests/test_dll_v10_bias_tee.py`) and on a V4
under Windows (normal work; the USB failure itself on the model only). Since 29.12.2026 the CMake build of Linux and
macOS applies 0011 and 0012 too (checked: it builds on Linux and passes the library tests; no dongle).
`install_dll.py` keeps `.before-v10` for `rollback`.

## The WinUSB driver of the dongle (portable Windows build)

[winusb-helper/](winusb-helper/README.md): the program of the button "Install the driver", which
does what is otherwise done in Zadig. Not yet tried on a real PC.

## libairspy (V23: Airspy Mini)

For Windows there is a binary in [libairspy/](libairspy/README.md): master `fc61ab6` with
libusb 1.0.30, tried with an Airspy Mini on one PC (29.12.2026). The portable build carries it;
a pip install does not: copy `libairspy/x64/airspy.dll` to `<venv>\Scripts\airspy.dll`. The program loads it at run time
(`wwb_scanner/receivers/airspy.py`); without it the RTL-SDR works as before and no Airspy
is listed. `WWB_AIRSPY_LIB` names the library file when it is not found by itself.
Source: https://github.com/airspy/airspyone_host (folder `libairspy`, BSD licence in the
header of `src/airspy.c`); the code of V23 was written against commit `fc61ab6`. It needs
libusb 1.0 and a threads library.

First run with an Airspy Mini on 08.12.2026, Windows 11 only: `airspy.dll` (x64) of
`airspy_host_tools_win32_x86_x64_v1_0_10.zip` (GitHub release v1.0.10 of airspyone_host) in a
folder named by `WWB_AIRSPY_LIB` has every function used here. macOS and Linux were not tried
with a device. If a function is missing, the program says its name.

- Windows. The library is looked for as `airspy.dll` in `<venv>\Scripts` and on the DLL search
  path. Building it (README of airspyone_host): Visual Studio solution in `libairspy/vc` with
  libusb 1.0.20 and pthreads-win32 2.9.1, or MSYS2/mingw64 with CMake (then `libusb-1.0.dll`
  and `libwinpthread-1.dll` have to be next to it). The Python and the DLL must both be 64-bit.
  Loading the dependencies from `<venv>\Scripts` is not verified. A ready-made `airspy.dll`
  from airspy.com was not identified. Device driver: Windows normally installs WinUSB by
  itself; otherwise "WinUSB Compatibility Driver" on https://airspy.com/download/
- macOS. `brew install airspy` (https://formulae.brew.sh/formula/airspy: version 1.0.10,
  depends on libusb; on 30.11.2026 the page marked the formula deprecated, to be disabled on
  30.05.2027). The library is looked for in `/opt/homebrew/lib` and `/usr/local/lib`. Or build
  from source with CMake.
- Linux. Debian / Ubuntu: package `libairspy0` (1.0.10 in current releases), or from source:
  `sudo apt-get install build-essential cmake libusb-1.0-0-dev pkg-config`, then in the source
  folder `mkdir build; cd build; cmake ../ -DINSTALL_UDEV_RULES=ON; make; sudo make install;
  sudo ldconfig`.

