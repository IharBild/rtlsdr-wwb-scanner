# Changelog

Versions up to V22.14 are described in [README.md](README.md).

## Unreleased (after V23.1.1)

- New: **macOS app** `WWB Scanner.app` in a `.dmg`, one for Apple silicon and one for Intel
  (`tools/portable/build_macos.py`, CI job "macOS app" in `portable.yml`; an artifact of every run,
  attached to a published release). No Python needed. Signed ad hoc, **not notarized**: macOS asks
  once (`READ ME FIRST.txt` in the image). The app keeps its data in `~/wwb_scanner_data`, not
  inside itself; the dongle library inside it is found through `sys._MEIPASS`. **Not run on a Mac
  with a dongle**, and not built on a Mac before the first CI run.
- New: **macOS install in one command** (`install-macos.sh`, Apple silicon and Intel, no Homebrew,
  no administrator password): uv and Python 3.13, libusb 1.0.30 built statically into the scanner's
  `librtlsdr.dylib`, the program, a self-test and "WWB Scanner" in `~/Applications`. The CMake
  build takes `-DLIBUSB_ROOT=<dir>` for a static libusb (the system libusb through pkg-config
  stays the default). CI job "Installer" runs the script on both kinds of Mac. **Not checked on a
  Mac with a dongle**, and not run on a Mac before the first CI run.
- New: the manuals (quick start, "how and what we measure") in English, Russian, Polish, Ukrainian
  and Belarusian are in the program: **Help** menu (F1), in the language of the window. The files
  are in `wwb_scanner/manual/<language>/` and in the package data.
- The tooltip of "Check peaks with less gain" said "up to 30 tiles"; the check is limited by time
  (15 % of the scan, 10 to 60 s) since V22.8. Text and translations corrected.
- README: the number of tests (was "about 750").

## V23.1.1 (04.12.2026)

Checked by the owner in Shure WWB 7.9 (CSV with -120, -140, -1400 for a gap) and Sennheiser
WSM 4.9 (import of CSV and .sdb2 with gaps). **Not checked:** the exported -140.0 CSV in the
WWB "Calculate" step, the new .sdb files in WWB, macOS and Linux with a dongle.

- Fix: after "Bands: N ranges" a click in Start/End (focus lost without a change) cleared the
  ranges and the scan went over the whole span.
- Shure CSV: a gap is written as -140.0 (was: rows left out, which WWB draws as a straight
  line). Reading a CSV, -140 rows are a gap again; so are -140 points in .sdb3.
- New: .sdb (WWB 7 XML without `<freq_set>`), import and export, in the file dialogs.
- .sdb2 and .sdb are written as WWB re-saves them: 4 spaces, LF, no line end at the end, '/' in
  the path. The sdb3 header already was identical to WWB's; the gap value differs (-1400 here,
  -140 in WWB), left as it was until it is checked in WWB.
- sdb3 is written with 0.1 dB (Scale Factor 10, was whole dB: the noise floor became a flat line in
  WWB). Checked by the owner in WWB 7.9: the file opens, noise is shown, gaps are hatched.
- WSM export: the "points were not measured" line is shown once (was twice) and says that WSM
  treats unscanned frequencies as free.

## V23.1 (03.12.2026)

Checked on Windows 11 with a Blog V4 and an antenna (03.12.2026): full run of the QA kit
(302 PASS, 0 FAIL, 3 WARN: files against the V23.0 manifest, ADC overload from the air),
dongle unplugged in the middle of a scan (finished in 27 s, 7044 points kept), 30-minute load
(63 scans 470-800 MHz, 29.1 -> 29.0 s, no errors, memory +17 MB), control scans 0.5-1766 MHz.
**Not checked:** macOS and Linux with a dongle, an Airspy on a device, WWB 7.9 and WSM 4.9 with
V23.1 files, the new phase text on the screen of the PC (the logic and the text are tested).

- The calibration levels the floor below 31 MHz too (`hf_freq`, `hf_floor_db` in the profile):
  with a terminator the floor is -95.6 dBFS over the whole range (was -77 dBFS at 0.5-31 MHz).
  Calibrations made before V23.1 work as before; the status line asks to calibrate again.
- After the last tile the window shows what the program does (reading tiles again, peak check,
  processing, cleaning) with "n of m"; the time left has units.
- Overloaded scans finish faster: tile floors are cached in `finish_low_gain` (13 s -> 1 s on a
  synthetic scan; about 80 s -> 4 s on a 0.5-1766 MHz scan with an antenna).
- The graph cannot be scrolled or zoomed out outside the scanned range; tips are readable
  (sentences are not cut), the reset hint has an "i"; a window title without the exe version.
- Start / End instead of "Start Freq" / "End Freq" in Russian, Polish, Ukrainian, Belarusian;
  messages of the program are translated (304+ templates).
- Sweeps per scan 20 by default; "Reset to tested values"; sessions (File > Save / Open session);
  language choice (View > Language).
- `docs/INSTALL.md`: dongle driver and install on Windows 10/11, macOS and Linux.
- `tools/qa_sandbox.py`: the checkout is used (not an old install), the test progress is shown.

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
