# Changelog

Versions up to V22.14 are described in [README.md](README.md).

## V23.0 (02.12.2026)

Contains everything of V22.15 (dongle model, large imports, peak check of clipped tiles).
Checked on Windows 11 with a Blog V4 and an antenna (02.12.2026): full run of the QA kit with
a 30-minute load - 289 PASS, 1 WARN (overload from the air), 0 FAIL; control scans
0.5-1766 MHz with and without "Own gain per band"; the portable V22.15 selftest. CI green on
Windows, Linux 3.11/3.13/3.14, macOS Intel and arm64. **Not checked:** an Airspy on a
device, a Mac on hardware, Stop in the middle of a scan on the dongle, WWB 7.9 / WSM 4.9 with
V23 files.

- Receiver profiles (`receivers/profile.py`): the limits, gain, sample rates and tile of each
  receiver. The RTL-SDR measures as in V22.14.
- Airspy Mini: backend on libairspy, choice in Device Settings, `tools/airspy_probe.py`.
  Never run on a device.
- A tile is processed while the next one is received (`processing.pipeline`, on).
- Processing engines (`processing.backend`): `reference` (default, the code of before),
  `opt64` (bit for bit the same, less memory), `f32` (single precision, within 0.01 dB,
  NumPy 2). Settings of the core only; the window has no switch.
- Linux and macOS: library build with cmake, macOS jobs in CI.
- Groundwork for faster receivers: profile metadata, `scanner/level_cal.py` (not used),
  scaling test and plan.
- Reports of the stages and measurements: `docs/reports/`.
