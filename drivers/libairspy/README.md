# libairspy for the portable Windows build

`x64/airspy.dll` is libairspy, the library the program opens for the Airspy Mini
(`wwb_scanner/receivers/airspy.py`). `tools/portable/build.py` puts it into
`_internal\Scripts` of the portable program; a pip install does not use it (see
`drivers/README.md`).

- libairspy: https://github.com/airspy/airspyone_host, tag v1.0.10, commit
  `229d5a5045b890621cd9cc200a19b1541c6021ae` (BSD licence: `LICENSE.libairspy`).
  The DLL of this release is the one the owner ran with an Airspy Mini.
- libusb 1.0.30, commit `87a55632db62c9bdc58cd31d3ccfa673f1bb017f`, linked in
  statically (LGPL 2.1: `COPYING.libusb.LGPL-2.1`), winpthreads static.
- Built with `build_all.sh` (MinGW-w64 on Linux); two builds give the same file.
  Checksums: `SHA256SUMS.txt`.

## What was checked

Under Wine: the DLL loads, the 14 functions the program uses are there, the list
of devices is empty without a receiver. **Not checked: this build with a real
Airspy, or on Windows.**

No driver is needed: Windows installs WinUSB for the Airspy by itself.
