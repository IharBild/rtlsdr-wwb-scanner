# Changelog

Versions up to V22.14 are described in [README.md](README.md).

## V23.0 (30.11.2026) - not released

Checked with tests and a simulator only. Nothing of V23.0 was checked on a dongle, an Airspy
or a Mac.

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
