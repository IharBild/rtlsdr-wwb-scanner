# libairspy for Windows

`x64/airspy.dll` is libairspy, the library the program opens for the Airspy Mini
(`wwb_scanner/receivers/airspy.py`). `tools/portable/build.py` puts it into
`_internal\Scripts` of the portable program. A pip install does not use it by
itself: copy the file to `<venv>\Scripts\airspy.dll` (see `drivers/README.md`).

- libairspy: https://github.com/airspy/airspyone_host, master commit
  `fc61ab6be57ed61f0e2bdd9c6dfae74cacef57d0` (2026-07-19). Over the release
  v1.0.10 it has a 500 ms timeout on control requests (a hung receiver does not
  hang the call) and fixes of the stream start and stop.
- `iqconverter_float.c/.h` and `iqconverter_int16.c/.h` are those of the release
  v1.0.10 (`229d5a5045b890621cd9cc200a19b1541c6021ae`, MIT). Since 11.06.2025
  master has these files under a licence that forbids redistribution outside
  Airspy products: do not build this DLL from them. `build_all.sh` checks it.
- libusb 1.0.30, commit `87a55632db62c9bdc58cd31d3ccfa673f1bb017f`, linked in
  statically (LGPL 2.1: `COPYING.libusb.LGPL-2.1`), winpthreads static.
- `patches/0001`: WinUSB RAW_IO on the sample endpoint, only when
  `WWB_AIRSPY_RAW_IO=1` at the start of the stream; `airspy_wwb_raw_io()` tells
  whether it is on. Off by default: on the owner's PC it changed nothing.
- Built with `build_all.sh` (MinGW-w64 on Linux); two builds give the same file.
  Checksum: `SHA256SUMS.txt`. Model of the patch on a stand-in of libusb:
  `sh model/run_model.sh <airspy-src> <libusb-src>`.

## What was checked

Owner's PC (Windows 11, Airspy Mini, 29.12.2026), this file:

- 8 blocks of 60 s at 6 MS/s, with and without load, with and without RAW_IO:
  no samples lost.
- A scan of 30–1700 MHz in the program without an antenna. Median of the raw
  floor against the DLL he used before (a scan 19 minutes earlier): +0.05 to
  +0.35 dB below 1000 MHz, +0.8 dB above. The cause of the difference is not
  known; the same receiver moved by up to 1.6 dB between two days.

**Not checked:** the portable build with this file, unplugging the receiver
during a scan, other PCs, another Airspy model.

No driver is needed: Windows installs WinUSB for the Airspy by itself.
