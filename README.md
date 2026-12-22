# rtlsdr-wwb-scanner — RTL-SDR Blog V4 fork

RF scanner for wireless microphones and in-ear monitors. It scans the spectrum with an
inexpensive [RTL-SDR][osmosdr-wiki] dongle and exports the scan for
**Shure Wireless Workbench (WWB)** and **Sennheiser Wireless Systems Manager (WSM)**
frequency coordination. Free, GPL-2.0.

## Quick start (Windows, nothing to install)

1. **Download** `WWB-Scanner-<version>-win64-portable.zip` from the
   [latest release](https://github.com/IharBild/rtlsdr-wwb-scanner/releases/latest) and unpack it
   anywhere you can write to (a USB stick works). Start `wwb_scanner.exe`. Windows may say
   "protected your PC" because the exe is not signed: **More info > Run anyway**.
2. **Driver, once per PC:** plug in the dongle, start [Zadig](https://zadig.akeo.ie/),
   *Options > List All Devices*, choose "Bulk-In, Interface (Interface 0)" (or
   "RTL2838UHIDIR"), driver **WinUSB**, *Replace Driver*. Skip it if SDR# or SDR++ already works.
3. **Antenna: no DC on the coax** (details [below](#before-you-connect-an-antenna-no-dc-on-the-coax)).
4. **Bands...** > choose the country and tick the systems you bring, then scan.
   For a clean floor calibrate once per gain setting (**Scan settings > Calibrate dongle**, antenna removed).
5. **File > Export:** `.sdb3` (WWB 7) or *Shure WWB CSV* for WWB;
   *Sennheiser WSM CSV* for WSM. WSM has no mark for "not scanned": a scan with gaps asks
   for confirmation first, so scan the whole range you need.

**What is checked:** only the RTL-SDR Blog V4 on Windows, on a real dongle (see
[Tested with](#tested-with)). Blog V3 and V4L, macOS, Linux and the Airspy Mini work in the
simulator or on a USB model only; what is not checked is listed in the
[release notes](https://github.com/IharBild/rtlsdr-wwb-scanner/releases/latest) and below.
Levels are **dBFS/Hz at the gain of the scan** (relative, not dBm), even where WWB labels them dBm.

### What it looks like

The scanner window: a 470-800 MHz scan with the TV channels, the country rules (here Poland)
and the marked own spurs of the dongle. Levels are dBFS/Hz.

![wwb_scanner window with a 470-800 MHz scan](docs/images/scanner-window.png)

The same scan exported as `.sdb3`, `.sdb`, `.sdb2` and CSV and opened in Shure WWB 7.9
(*Scan data*, 470-800 MHz, WWB labels the levels dBm):

![The exported scans in Wireless Workbench](docs/images/wwb-scan-data.png)

The scan exported as *Sennheiser WSM CSV* opened in WSM (*RF Spectrum Analyzer*), and used in
the coordination of a Professional Setup:

![Sennheiser WSM, RF Spectrum Analyzer](docs/images/wsm-rf-spectrum-analyzer.png)
![Sennheiser WSM, coordination with the scan](docs/images/wsm-coordination.png)

The driver step: Zadig with the Blog V4 on the WinUSB driver.

![Zadig, Blog V4, WinUSB](docs/images/zadig-winusb.png)

Questions, errors, requests for a receiver or a country: use
[Issues](https://github.com/IharBild/rtlsdr-wwb-scanner/issues) (forms ask for the version, the
dongle and the console text). Installation with Python, updating and macOS/Linux: see
[Installation](#installation-windows) and [docs/INSTALL.md](docs/INSTALL.md). The long list of
changes by version is in "What is new compared to upstream" below and in [CHANGELOG.md](CHANGELOG.md).

This is a fork of [nocarryr/rtlsdr-wwb-scanner](https://github.com/nocarryr/rtlsdr-wwb-scanner)
by Matthew Reid. It is maintained for the **RTL-SDR Blog V4** on **Windows**, for a rental
company in Poland and for sound engineers across Europe. Most of the code in this fork was
written with Claude (Anthropic); every release is checked on a real V4 dongle by the
maintainer.

Current version: **V23.3** (17.12.2026) in the branch `v4-fixes`; the commands in
"Installation" below install it. New window, free ranges, scan verdict, Max hold, USA rules,
macOS app and the first Airspy Mini fixes from a real receiver: see [CHANGELOG.md](CHANGELOG.md).
Checked with the automated tests (simulator); **not yet checked as a whole on a dongle**. The last
full hardware run was V23.1 (03.12.2026, Windows 11, Blog V4). The previous line **V22.15** is the tag `v22.15`
(there is no separate V22 branch any more). Tagged versions are on the
[releases page](https://github.com/IharBild/rtlsdr-wwb-scanner/releases). The `master` branch
is the original upstream code and is not used here.

## Manuals / Руководства

| Language | Quick start | How and what we measure |
|---|---|---|
| English | [Quick start](wwb_scanner/manual/en/quick-start.md) | [Measurement](wwb_scanner/manual/en/measurement.md) |
| Русский | [Быстрый старт](wwb_scanner/manual/ru/quick-start.md) | [Как и что измеряем](wwb_scanner/manual/ru/measurement.md) |
| Polski | [Szybki start](wwb_scanner/manual/pl/quick-start.md) | [Jak i co mierzymy](wwb_scanner/manual/pl/measurement.md) |
| Українська | [Швидкий старт](wwb_scanner/manual/uk/quick-start.md) | [Як і що вимірюємо](wwb_scanner/manual/uk/measurement.md) |
| Беларуская | [Хуткі старт](wwb_scanner/manual/be/quick-start.md) | [Як і што вымяраем](wwb_scanner/manual/be/measurement.md) |

The same manuals are inside the program (**Help** menu, key F1), in the language chosen in **View → Language**.

Installing the driver and the program: [docs/INSTALL.md](docs/INSTALL.md). **macOS (Apple silicon
and Intel): a `.dmg` with the app (attached to releases from the next release on) or one command in Terminal:**
`curl -fsSL https://raw.githubusercontent.com/IharBild/rtlsdr-wwb-scanner/v4-fixes/install-macos.sh | bash`
(not checked with a dongle).

## Receivers (V23)

| | RTL-SDR Blog V4 | Airspy Mini |
|---|---|---|
| State | checked on a V4 (V23.1: 03.12.2026) | **Airspy Mini: first tests on one receiver** (08.12.2026) |
| ADC | 8 bit | 12 bit |
| Sample rate | 2.4 MS/s (default) | 6 or 3 MS/s |
| Frequencies in the program | up to 1766 MHz | 24-1700 MHz |
| Gain | dB, steps of the tuner | sensitivity gain index 0-21 |
| Library | `rtlsdr.dll` / `librtlsdr` | `libairspy` (not included) |

Choose the receiver in Device Settings. Each receiver keeps its own calibrations. With an
Airspy these functions are not available: auto gain (a clipped tile is only reported), the
peak check, gain per band, image removal, the gain step calibration, hiding the RTL-SDR's own
spurs and tile ripple, and its HF lines. The Airspy's own narrow lines are remembered by the
floor calibration (50 ohm terminator) and taken out by the clean scan. Values still to be measured on an Airspy are marked
`TODO-HW` in the code (settling after a retune, clipping level, scale of the samples, usable
bandwidth, tile step, default gain). Libraries: [drivers/README.md](drivers/README.md).

Русская часть — [в конце страницы](#по-русски).

## What is new compared to upstream

- **RTL-SDR Blog V4 support.** A scanner build of `rtlsdr.dll` with faster retuning and a
  PLL-lock check on every retune (`drivers/rtlsdr-scanner-v4`, sources and patches included).
  Stuck USB calls time out instead of freezing the program.
- **Speed.** About 78 ms per 2.4 MHz tile: 470–800 MHz in about 35 s, 31–1766 MHz in
  about 3 minutes (V4, 2.4 MS/s).
- **Clean scan.** Hides the dongle's own spurs (multiples of 14.4 MHz and 480 MHz, up to
  20 dB above the floor; stronger narrow carriers there are kept and marked) and the
  tile ripple, levels the noise floor with a calibration made without an antenna, and
  re-measures overloaded tiles at a lower gain (auto gain).
- **Strong signal next to the antenna** (own mic / IEM, auto gain on). The gain of a clipped
  tile goes down as far as needed (to 0 dB), so the carrier level is right; tiles up to
  4 MHz around it are read again at that gain too (the dongle clips inside there without
  showing it); both readings are merged so the false peaks and the raised floor around the
  carrier go away where the normal reading is usable. The status line names the band that
  lost sensitivity and by how many dB. All tiles of such a zone use one gain; products seen
  by one tile only are taken from the others; tiles made deaf up to 10 MHz away are raised by
  the loss; images of the carrier at +-2.4 MHz and +-28.8 MHz are marked on the graph and
  named in the status line (V20.9: left in the scan unless "Hide images of strong signals"
  is on). Points that no reading can measure show the flat
  floor of the zone instead of false spikes; the graph shades the bands that lost
  sensitivity ("-NN dB sens.") and marks the removed images. Images of a strong carrier
  are removed even when it does not clip (dips between TV channels are not counted as
  lost sensitivity). Both kinds of marks can be turned off in the View menu ("Lost
  sensitivity bands", "Removed image marks"); the choice is kept between runs.
  Where the dongle clips even at its lowest gain the graph marks the band "not
  measurable" (red; the data stays in the file, so WWB keeps away from it). Dips
  inside a TV multiplex or DAB block are not counted as lost sensitivity.
- **Real gain steps** (Scan settings > *Calibrate gain steps...*, antenna connected,
  about 2 minutes; survey 30-1200 MHz at the top gain, every tile read up and down, a USB error re-opens the dongle and
  skips a tile): the steps of the tuner's gain table are not the nominal ones and
  differ by frequency (on one V4: 49.6 -> 33.8 dB gave ~8 dB at 200 MHz, ~18 dB at
  900 MHz). The calibration measures them on FM / DAB / TV / mobile signals; auto gain
  then scales re-measured tiles by the real step. Without it the nominal steps are used.
- **Gain survey** (qa-kit `gain_survey.py --antenna` / `--no-antenna`, ~25 min each): every
  4 MHz the tile is read at all 29 gains, up and down; the data shows per band where the
  air noise rises over the dongle's own noise, where it overloads and where VHF compresses.
- **Suggest gain** (Scan settings, V20.6): sets the gain of Device Settings for the scan
  range and the overload switch from a gain profile - per band the sensitivity lost against
  the best step and the share of tiles that clip. With auto gain on it takes the most
  sensitive step (clipped tiles are re-measured); with it off, the most sensitive step where
  at most 5 % of the tiles clip. `gain_survey.py --analyze` makes the profile of your own site
  from the two surveys; without it a built-in one is used (one survey in Warsaw, 10.11.2026).
- **V20.7**: Scan settings > Clean scan shows each calibration on one line with a state dot
  (green / amber / grey) and an (i) with the details; (i) help next to the main switches and
  buttons. Scans in the list on the right can be renamed (double-click or the ⋮ menu) and
  deleted; a new scan is named with its range and start time. Gain step calibration no longer
  uses readings of a strong signal from two steps below the gain where it first clipped
  (compression made the 400-550 MHz steps 13.6 dB short on 10.11).
- **V20.7.3**: a calibration made while the dongle input is overloaded (floor far above
  the dongle's own -96 dB, or more than 10 % of the tiles clipping) is not saved and the
  previous one stays; every saved floor calibration keeps the previous one as `.prev.npz`.
  A scan where 80 % of the tiles clip even at the lowest gain says THE RESULT IS NOT VALID.
- **V20.8** (first fixes after the code audit of 11.11.2026):
  - Start or Calibrate without a dongle, or with the dongle busy in another program, says so
    ("No RTL-SDR dongle found", "dongle not found or busy") instead of a Python error; the
    error no longer comes back after every later scan, "Calibrate" pressed without a dongle
    no longer turns the next Start into a calibration scan, and the program closes cleanly.
    A dongle plugged in after the program started is found by the next Start (it needed a
    restart).
  - Start Freq at or above End Freq, or an empty field: a clear message, no scan.
  - sdb2 files are written as UTF-8 (their header always said so): exporting into a folder
    with Cyrillic, Polish or German letters gave a broken file or none. WSM CSV: a scan name
    with such letters no longer stops the export; UTF-8 files (with or without BOM) open.
  - A first start now has the settings the fork is tested with: 2400 kHz, gain 33.8 dB,
    window 96 (one point per 25 kHz, the grid of WWB), 2048 x 40 samples, overlap 0.65
    (tile step 0.775 MHz). Before: 2048 kHz, gain 0 dB (30-37 dB less sensitive in
    470-700 MHz), window 128, 8192 x 20, overlap 0.5. Settings that are still exactly the
    old six values are replaced once, with a line in the status bar; anything you changed
    stays. All of them remain adjustable in Device Settings and Scan settings.
  - Scan settings is never taller than the window, scrolls, and opens in the middle: on a
    1366x768 laptop the calibration buttons and "Suggest gain" were cut off.
- **V20.9** (second part of the audit, and the user's scans of 11-12.11.2026):
  - Own spurs: the dongle also makes carriers at the odd multiples of 14.4 MHz (475.2, 504.0,
    532.8, 561.6 ... MHz: +6.8 dB without antenna at 49.6 dB gain, up to +16.5 dB with the
    antenna). They are now in the list; before, they stayed in every scan.
  - "Hide dongle's own spurs" (Scan settings, was "Remove ...") hides a narrow carrier on that
    grid only while it is not more than 20 dB above the floor. A stronger one is kept and
    marked "on spur grid +NN dB: kept" on the graph and in the status line: it may be a
    transmitter. Before, any narrow carrier exactly on a multiple of 28.8 MHz was erased, up
    to +47 dB - a microphone there disappeared from the scan and from the files for WWB.
    A weak far transmitter exactly on the grid (below +20 dB) is still hidden; switch the
    option off to see everything.
  - Images of a strong signal (2.4 MHz and 28.8 MHz from it) are now only marked "image?" and
    stay in the scan and in the files: a real weak signal there looks the same. The new
    switch "Hide images of strong signals" (off by default) replaces them by the floor as
    before.
  - Floor calibration: transmitters that reach the dongle even without antenna (TV, GSM,
    423 MHz) are left out of the floor shape. The calibration of 12.11.2026 at 49.6 dB had
    TV channel 27 in it (+5.6 dB) and 423-424 MHz (+11 dB): every scan was lowered by that
    much there. Calibrations made before are corrected when they are used; no need to
    calibrate again.
  - A scan opened from the history shows what was hidden in it.
- **V21.0** (third part of the audit):
  - **Smoothing** and **Scaling** are gone from Scan settings. Both changed the levels after
    the scan had been saved, so the graph and the exported files differed from the history:
    Scaling stretched the dB axis (19.8 dB between two carriers became 36.7 dB), Smoothing
    averaged over a share of the scan (2.3 MHz for 470-700 MHz). Settings saved by an older
    version are ignored. `Spectrum.smooth()` / `Spectrum.scale()` stay for scripts.
  - **The level has its name: dBFS/Hz** - on the level axis, at the cursor, and in an
    explanation (i) next to it. It is the spectral density relative to the dongle's full
    scale at the current gain, not dBm: the same microphone reads about 34 dB higher at
    33.8 dB gain than at 0 dB, and a narrow carrier reads about 46 dB below its power in
    dBFS (25 kHz points, Hann window). The numbers and the files do not change; WWB still
    shows them as "dBm". Compare a level only with the floor of the same scan.
  - An export is confirmed in the status line, with what the numbers in the file are.
  - Level axis zoomed in below 1 dB per tick: labels with a decimal (they read
    "-98, -98, -99, -99").
- **V21.2** - **Check peaks with less gain** (Scan settings, on by default). Two strong
  carriers (own mics / IEMs near the antenna) make false peaks in the dongle's tuner at
  2 f1 - f2 and 2 f2 - f1, even when nothing clips. After the scan, narrow peaks that are
  at least 10 dB above the floor and 6 dB weaker than the second strongest carrier are
  read again: twice with about 10 dB less gain and once more with the scan gain. Scaled
  back by the real gain difference, a real signal keeps its level; a product of the
  dongle falls by about twice the gain drop. Such peaks get a pink mark "dongle product"
  (View > Dongle product marks) and are named in the status line. They are **not**
  removed: the scan and the exported files stay as measured. A peak whose level changed
  between the readings, or that is too weak to tell, is left unmarked. Nothing is read
  when there are fewer than two strong narrow carriers (30 dB above the floor); at most
  30 tiles are read again (about 0.2 s each, up to about 6 s per scan). Checked on the
  dongle simulator with a tuner nonlinearity model; not yet on the real V4.
- **V21.3** - **New Python and pip.** The scanner installs on Python 3.7 to 3.14 with
  current pip (`pyproject.toml`); pip picks the libraries by the Python version:
  - Python 3.7-3.9: as before (pyrtlsdr 0.3, PySide2, numpy 1.x). Nothing changes on a
    working PC.
  - Python 3.10: the window with PySide2 5.15, pyrtlsdr 0.5 and numpy 1.26 (numpy stays
    below 2 wherever PySide2 is installed: PySide2 warns that it may crash with numpy 2).
  - Python 3.11-3.14: the scanner core, the tests and the file export with numpy 2 and
    pyrtlsdr 0.5. **No window yet**: PySide2 has no packages there, the window moves to
    PySide6 in the next version. `wwb_scanner-ui` says so instead of a traceback.
  - pyrtlsdr 0.4+ needs `rtlsdr_set_dithering`, which no V4 driver exported. New driver
    **scanner-v7** (`drivers/rtlsdr-scanner-v7`) = v6 + that function and the GPIO
    functions of pyrtlsdr 0.4+; with pyrtlsdr 0.3 it works like v6. Its `install_dll.py`
    also sets it up in a new environment.
  - On Windows with Python 3.8+ a DLL in the `Scripts` folder of a virtual environment is
    not found by pyrtlsdr 0.4+ (Python no longer searches PATH for DLLs). The scanner now
    adds that folder itself.
  - Checked: all tests on Python 3.8, 3.10 and 3.13; the window check on 3.8 and 3.10;
    the real pyrtlsdr 0.5 with the v7 driver built for Linux against a USB model (a full
    scan); DLL loading with Windows Python 3.13 in Wine. **Not yet on the real V4.**
- **V21.3.1** - found on the real V4 (15.11.2026):
  - **Speed on Python 3.13.** scipy 1.16+ computes `welch` with one FFT call per
    segment from Python: one tile took 88 ms instead of 11-14 ms on the PC (a full scan
    would take twice as long). The scanner now has its own Welch with one batched FFT,
    the same result as scipy (tested to 1e-12). In the simulator: 21.5 -> 2.3 ms per tile
    on Python 3.13, 2.9 -> 2.6 ms on the old stack.
  - `install_dll.py` (v7) no longer replaces the DLL of another Python: in a venv of
    Python 3.13 pyrtlsdr 0.5 had found the `librtlsdr.dll` of Python 3.7 through PATH.
    The DLL now goes into the venv's `Scripts` folder.
  - On the V4 with V21.3 + v7 on Python 3.7: full scan 175 s (v6: 177 s), unplugging and
    plugging back during a scan: the scan goes on and loses nothing. On Python 3.13
    (pyrtlsdr 0.5): a 470-480 MHz scan with export works.
- **V21.4** - **The window on PySide6 (Qt 6).** On Python 3.11-3.15 pip now installs
  PySide6 (only PySide6-Essentials and PySide6-Addons, about 125 MB for Windows; the
  `PySide6` package would also pull WebEngine) and the window works there. Python 3.7-3.10
  keep PySide2 5.15 as before.
  - One code for both: `wwb_scanner/ui/pyside/qt.py` picks PySide2 or PySide6
    (`WWB_QT=pyside6` prefers PySide6 when both are installed).
  - File and colour dialogs and the saved settings differ between Qt 5 and Qt 6; the QML
    uses a small module `WwbCompat` with one version per Qt (`qml/compat/qt5|qt6`).
  - Signal handlers name their parameters (Qt 6 warned about every one).
  - The export/import dialogs keep their folder setting in a property: the Qt 5 dialog on
    Linux did not load main.qml before (the test tool had rewritten a copy for that).
  - Checked: the window check U1-U41 passes on PySide2 5.15 (Python 3.8) and PySide6 6.12
    (Python 3.13, also from a clean install with only Essentials + Addons); all tests on
    both. **Not yet on Windows with the dongle.**
- **V23.3** - **Window after the new design, shorter freezes, many fixes** (17.12.2026). Also the fixes of V23.2.1,
  which was never published as a release. Details in [CHANGELOG.md](CHANGELOG.md).
- **V23.2.1** - **Fix: export to Sennheiser WSM from the window** (13.12.2026). In V23.2 it wrote no
  file and said nothing; the other formats were fine. Details in [CHANGELOG.md](CHANGELOG.md).
- **V23.2** - **New window, free ranges, receivers swapped without a restart** (08.12.2026).
  Details in [CHANGELOG.md](CHANGELOG.md). Take the floor calibrations again after updating.
- **V23.1.1** - **Scans with gaps in every format, .sdb** (04.12.2026). Fix: "Scan these N ranges"
  no longer scans the whole span after a click in the Start/End field. A gap of a scan is
  written to the Shure CSV as -140.0 (the "no data" value of .sdb2; checked in WWB 7.9: hatched
  as not scanned) and read back as a gap; .sdb3 files that WWB re-saved (gap = -140) are read
  with the gap. New: .sdb (the XML file of WWB 7 without a frequency list), import and export.
  .sdb2 / .sdb are written the way WWB re-saves them (4 spaces, LF). The WSM export now says
  that WSM treats unscanned frequencies as free (checked in WSM 4.9 by the owner). Details:
  [CHANGELOG.md](CHANGELOG.md).
- **V23.1** - **Calibration levels the floor below 31 MHz, the window says what it does after
  the last tile, faster finish of overloaded scans** (03.12.2026). Install steps for the driver
  on Windows 10/11, macOS and Linux: [docs/INSTALL.md](docs/INSTALL.md). Checked on Windows 11
  with a Blog V4 and an antenna (full QA run 302 PASS, 0 FAIL; unplug in a scan; 30-minute load).
  **Not checked:** macOS and Linux with a dongle, an Airspy on a device, WWB 7.9 and WSM 4.9 with
  V23.1 files. Details: [CHANGELOG.md](CHANGELOG.md).
- **V23.0** - **Receiver profiles, Airspy Mini backend, faster tile handling** (02.12.2026).
  A tile is processed while the next one is received; processing engines `reference`
  (default), `opt64` and `f32`; Linux and macOS library build. Contains all of V22.15.
  Checked on Windows 11 with a Blog V4 and an antenna (full QA run with a 30-minute load,
  289 PASS, 0 FAIL; control scans 0.5-1766 MHz). **Not checked:** an Airspy on a device,
  a Mac (CI only), Stop in the middle of a scan on the dongle, WWB / WSM with V23 files. Details: [CHANGELOG.md](CHANGELOG.md).
- **V22.15** - **Dongle model, large imported scans, window fixes** (01.12.2026).
  - The program names the dongle model (Blog V3 / V4 / V4L) and keeps calibrations of different
    models apart. Only the V4 is checked on hardware.
  - Import: a scan from a file with more than about 30 000 points was drawn torn, with false
    gaps, and the window could stall (also in V22.14); now it is drawn as measured. Files of 4 MB
    and more are read in the background. A failed import names the file once, and the message is
    replaced after a good import.
  - Fixed known issues of V22.14: the first value typed into Start or End Freq with several Bands
    ranges is kept; the WSM "written as occupied" warning is shown in the status line.
  - Fixed: a false "image of 0 MHz" mark; an error message of the Bands window.
  - Own transmitters near the antenna with "Overload: re-measure with less gain" off: false peaks
    made by the clipping (up to 1.5 MHz from the carriers) were left unmarked, because the peak
    check could not read the clipped tile again. Now they are checked with the low-gain readings
    (a tile that still clips with 11 dB less gain is read with 20, then 30 dB less) and marked as
    products of the dongle; peaks that clip even then are named in the status line as not checked. The overload line no longer shows zones below the scan start.
  - Documentation: no DC voltage on the coax.
  - Still open: WWB draws a straight line across a gap of the Shure CSV - use `.sdb3`.
  - Checked in the simulator under Linux and on Windows 11 with a Blog V4 and an antenna (01.12.2026: full run of the QA kit with a 30-minute load, 257 PASS, 0 FAIL; 2 WARN caused by the air: overload from own transmitters, an FM station on the 100 kHz grid). **Not yet checked:** that the new marks of false peaks appear on the real dongle (a repeat scan with transmitters on), WWB 7.9 and WSM 4.9 with V22.15 files, the portable build, GitHub CI.
- **V22.14** - **No false "free", settings checked, own HF lines** (27.11.2026).
  - Export. WWB files: a 25 kHz cell shows the highest point in it (a narrow carrier was lost
    with window sizes other than 96); `.sdb3` keeps a hole in the scan as "no data" up to its edges. WSM
    CSV: what was not measured is written as **occupied**, with a warning (it was "free"). A tile
    in which all samples are the same is a gap. Hidden images stay in the raw data.
  - Import: limits on size, points and passes; damaged and foreign files give an error that
    names the file.
  - Settings: sample rate, gain, window, samples per sweep, sweeps and overlap are checked in
    one place before the dongle is opened; number fields keep their limits and take a decimal
    comma. A scan without points is an error.
  - Own gain per band: a band is not raised over gain steps the calibration has not measured at
    its frequencies (the scan names it); the noise check reads more often.
  - **Calibrate dongle** now covers 0.5-1766 MHz and keeps the dongle's own lines below
    31 MHz; scans with that gain hide them (up to their level without antenna + 6 dB). Calibrate
    again to get this, once per gain.
  - A hanging dongle, the history and the dongle list: more robust; the chosen dongle in Device
    Settings is stored. Window: deleting an imported scan no longer closes the program; window
    function, zoom, Bands and number fields fixed; new program icon.
  - Bands: Belarus rules (SCRF decision No 12K/12, annex 10); Shure S8 is 823-832 MHz;
    Lithuania 733-757.5 MHz; Serbia 694-786 MHz.
  - Checked in the simulator, on a V4 under Windows 11, in WWB 7.9 (`.sdb3`, CSV) and in
    WSM 4.9 (27-29.11.2026).
  - **Known issues.** *Shure WWB CSV* has no rows for a hole in the scan, and WWB 7.9 draws a
    straight line across it, which looks like a measured free part: **export scans with holes
    as `.sdb3`**. The WSM "written as occupied" warning reaches only the log file (the status
    line is overwritten at once). With several Bands ranges chosen, the first value typed into
    Start or End Freq is lost: type it again (also in V22.13).
- **V22.13** - **Rest of the external audit** (23.11.2026). Chart: 15 001 points no longer drop to
  7 501 on the chart; one missing tile is drawn as a hole; the number of chart points follows the
  real spacing of the points (Window size other than 25 kHz). History and files: the weights of
  points measured again or marked as products are kept (history, .npz, JSON); an empty set of
  passes and a file without pass times are read; a damaged history index (bad arrays) is kept
  aside and a new one started, while a file that can not be read now is never replaced. .npz keeps
  the time of the scan. The bands of lost sensitivity use the tile keep ratio of the settings. A
  damaged sdb3 header names the file. On Windows, a dongle library that is not the scanner build
  is named in the status line (the PLL check is gone with it).
- **V22.12** - **Own gain per band on, driver v8** (23.11.2026, after qa_pc on the V4 with V22.11:
  0 FAIL). "Own gain per band" is on by default: on the V4 it lowered the floor of 470-560 MHz by
  about 4 dB and of 174-240 MHz by 7.9 dB with the levels of strong signals kept; a window that
  kept settings of an earlier version switches it on once (it can be switched off in Scan
  settings). The dongle library **scanner-v8** (libusb 1.0.30) passed on the V4 and is now the
  default: the portable build and the installation steps use it. qa_hw H13 compares with one-gain
  scans before and right after and checks levels only where the air stayed the same.
- **V22.11** - **Hardening after the external audits** (23.11.2026). Exported files are written to a
  temporary file and put in place in one step, during a scan from a snapshot of the points; a name
  Windows keeps for a device ("NUL.csv", "COM1.sdb2") is refused (it was "exported" and no file
  appeared). sdb3 and the WSM CSV carry the time of the scan (V22.9 did it for sdb2 only), and the
  time comes back on import (also for an sdb2 of WWB without the epoch: local time, not UTC). .npz
  export and import keep the values as measured and the passes. The CRC of every sdb3 sweep is
  checked on import (a wrong one is reported, the data are still read). Limits for imported files
  (512 MB, 20 million points in CSV and WSM too). A history record whose points file is missing or
  damaged gives a clear error. sdb2: res_bandwidth "0" instead of "TODO". An unknown key in stored
  settings is named in the log. Dongle library **scanner-v8** (v7 code,
  libusb 1.0.30: CVE-2026-47104, CVE-2026-23679) in `drivers/rtlsdr-scanner-v8` - not yet the
  default. Portable build: LICENSE and a GPL / source section in README_PORTABLE, SHA-256 of the zip
  next to it and in the release text. The old upstream workflows are gone; pytest collects only
  `test_*.py`.
- **V22.10** - **Noise check, IF filter, 25 kHz points, comb of the kit.** "Own gain per band" keeps
  a higher gain only when the floor referred to the input gets at least 1 dB lower (with the antenna
  on the air or compression of the tuner often sets the floor: more gain only raised it on the
  screen); of the gains within 0.5 dB of the best, the lowest is taken; every band is probed at the
  gain of the scan. The IF filter of the tuner is at most 2.4 MHz (above 2.43 MS/s the driver
  switched the tuner to its 6 MHz mode: 4-6 dB lower output; nothing changes at 2.4 MS/s and below).
  The window size of the settings is for 2.4 MS/s and follows the sample rate, so a point stays
  25 kHz wide (96 -> 128 at 3.2 MS/s). The 4.16 MHz comb of the own kit (laptop, its power or USB;
  lines n x 4.15996 MHz) is found in a scan and its lines up to +7 dB are hidden like the dongle's
  own spurs (same switch), stronger ones are kept and marked; the raw data stay untouched.
- **V22.9** - **Reliability 2** (external audit of V22.8, three passes, 22.11.2026). No dongle is
  closed under a running USB call (the audit crashed libusb this way from another thread); a call
  on a closed dongle gives an error instead of reaching the freed handle. Opening the dongle has a
  time limit (20 s). Own gain per band: after a USB error the next band uses the dongle opened
  anew, a band that can not be set up is "not measured" and the other bands are kept; a USB error
  in the gain probe opens the dongle anew. History: changes are made under a lock file (two
  programs on one data folder lost records), the file is replaced through an own temporary file
  and tried again while Windows holds it; a history that can not be written is a warning, the scan
  stays in the window. Gain (0-49.6 dB), sample rate (225-300 / 900-3200 kHz) and frequency
  correction (whole ppm, at most 300) are checked before the dongle is opened; above 2.56 MS/s a
  warning (the RTL2832U drops samples, levels lower). Import: limits for huge sdb3 grids and npz
  files, no NaN/Inf from CSV, DTD refused in any encoding, one clear error for a damaged npz, a
  damaged history record is left out; a gap in sdb2/sdb3 stays a gap. sdb2/sdb3 carry the time of
  the scan, not of the export. A scan stopped before its first tile leaves no empty entry in the
  list. The time report is in the order of time and covers all bands.
- **V22.8** - **Reliability** (external audit of 22.11.2026). A dongle whose set-up fails (for
  example an unsupported sample rate) is closed again and the scan ends with an error; the next
  scan no longer waits for ever. Stop pressed while the dongle is being opened (~1.6 s) ends the
  scan before its first tile. Closing the window during a scan stops it and waits for it (the
  program crashed). A watchdog writes the state of every thread to the log file when a scan has
  not moved for 60 s. A dongle with a USB call that hangs is not closed under that call. The gain
  that does not come back after the auto gain stops the scan with the reason (the next tiles were
  quietly lower). The peak check is limited by time (15 % of the scan, 10-60 s) instead of 30
  tiles. Scan ranges are checked against what the V4 tunes, 0.5-1766 MHz; a scan without a
  single point is an error; tiles without data are a warning. sdb3: gaps are written as
  NoDataValue (WWB read -140 as a level). The history keeps the marks of a scan (images,
  products, less sensitive and not measurable bands) and reads its raw values back; the points
  file is written before the index record.
- **V22.7** - **Own gain per band** (Scan settings > "Own gain per band", off until checked on
  the V4). A short probe before the scan (a few seconds) reads every band of the scan at the
  gain of the scan and raises the gain where the band is quiet enough (headroom of the strongest
  part minus 6 dB, the new gain checked once more), e.g. 560-700 MHz at 49.6 dB instead of
  33.8 dB. The gain never goes below the gain of the scan (Overload still re-measures clipped
  tiles). Only gains with a floor calibration are used. Each group of bands of one gain is
  scanned with its own gain and cleaned with its own calibration; levels are brought to the gain
  of the scan with the real gain steps, so carriers keep their level across band edges. The gains
  are named in the status line and saved with the scan (`gain_plan`).
- **V22.6** - **Three FFT windows** (Hann, Blackman-Harris, Flat-top), computed by the program
  itself - the same arrays as scipy to the last bit, so scans with Hann are unchanged. scipy is
  no longer needed (the portable version is ~70 MB smaller; the tests still use it). A window of
  an older version in the settings becomes Hann (said once). Portable build without software
  OpenGL and Qt's own OpenSSL.
- **V22.5** - **Portable Windows version** (no Python to install): a folder with
  `wwb_scanner.exe`, built by GitHub Actions (workflow *Portable Windows build*, PyInstaller,
  `tools/portable`) and attached to each published release as
  `WWB-Scanner-<version>-win64-portable.zip`. Everything the program writes stays in `data`
  next to the exe, so a USB stick keeps its scans, calibrations and settings from PC to PC;
  the settings of the PC are not taken over. `rtl-tools` holds `rtl_test.exe` and
  `rtl_eeprom.exe` (own serial number for a second dongle). The dongle still needs the WinUSB
  driver once per PC (Zadig, see `README_PORTABLE.txt`). New for both versions:
  `--version` and `--selftest` (window, every QML file, dongle library, data folder; report in
  `logs/selftest.txt`).
- **V22.4** - **Calibrations of each dongle.** Floor calibrations, the table of the real gain
  steps and the gain profile are kept per dongle, in `calibration\sn-<serial number>`; the
  calibrations of the dongle that is opened (or chosen in Device Settings) are used, and
  Scan settings names it. The calibrations made before V22.4 go to the first dongle seen after
  the update (copied: V22.3 still finds them). A second dongle starts uncalibrated instead of
  using the first one's floor and gain steps. Many dongles, the V4 too, leave the factory with
  the serial number 00000001: two such dongles can not be told apart - the program says so;
  give each its own serial number (`rtl_eeprom -s`). The serial number of the dongle is saved
  with each scan.
- **V22.0-V22.3** - **New foundation** (audit of the architecture of 16.11.2026). Nothing
  changes in what a scan measures; the code underneath is ready for the precise mode, the
  web interface and other receivers.
  - **Python 3.11 or newer, PySide6 only.** Python 3.7-3.10 and PySide2 are no longer
    supported (use V21.4.1 there). On Python 3.11 PySide6 stays below 6.12: 6.12.0 aborts
    there after a few hundred Qt messages (Python 3.12+ is not affected).
  - **One data folder** `%USERPROFILE%\wwb_scanner_data` (or the variable
    `WWB_SCANNER_DATA`): history of scans, calibrations, one log file (`logs\`), the time
    report and now also the **window settings** (an INI file instead of the Windows
    registry; the first start copies them from the registry, which is left as it is).
  - **One set of default settings in the core** = the tested configuration (2400 kHz,
    33.8 dB, Hann 96, 2048 x 40, overlap 0.65); a misspelt setting is an error.
  - No tinydb and no json-object-factory any more; the history files keep their layout.
  - Removed: Sample objects per point (13 MB per full scan), the empty `iq` field of the
    points, the matplotlib plot, the rtl_power scanner, the TCP dongle, the async reader,
    scaling / smoothing / interpolation.
  - **Scan service and events** (`wwb_scanner/service.py`, `wwb_scanner/events.py`): what
    a scan of each kind is (ordinary, floor calibration, gain step calibration), why it
    can not start, and the result in one object; the floor calibration is saved by the
    core. Status lines, console lines, progress and every tile are events.
  - **Several passes** (`scan_objects/passes.py`): a scan can keep N passes on one grid
    with views max-hold / average / last; the history keeps every pass. The base of the
    "Precise" mode; not yet in the window.
  - **Receiver interface** (`wwb_scanner/receivers`): the core reaches the dongle only
    through it; the RTL-SDR is one implementation.
  - Checked on the V4 18.11.2026 (Python 3.13.17, PySide6 6.12.0, driver v7): PC checks
    0 FAIL, 41/41 window checks; by hand: settings moved from the registry to the INI
    file and kept after a restart, scan 470-700 MHz in 24 s, Stop, export in 4 formats
    (WSM opens our file), floor calibration without antenna saved by the new core.
- **V21.4.1** - checked on the V4 (16-18.11.2026): the window on PySide6 (Python 3.13,
  41/41 window checks with the dongle, 12 manual checks, export in 4 formats; WSM opens our
  file) and on PySide2 (Python 3.7). Full scan 31-1766 MHz: 154 s on Python 3.13.
  - The console now gives the time of the peak check and every checked peak in one line
    (`peaks checked: 599.600 +19 dB product (+12); 601.500 +16 dB real (-2)`).
  - Tuner I2C counters are printed once more just before the dongle is closed, when
    there were retries (calibrations and the peak check are after the scan's report).
- **V21.1** (the small items left from the audit and from the tests on the PC):
  - **Stop** only asks the scan to end: the window no longer freezes while a USB read
    hangs (11 s measured). A stopped scan is finished like any other - cropped to the
    range, cleaned, saved to the history - and the status line says how far it got.
  - Pulling the dongle out no longer opens the "Problem" dialog with the raw text
    `set_center_freq(...) failed (attempt 1)` before the message that says what to do.
  - The status line shows two lines (long messages were cut); the full text is in its
    tooltip.
  - **Rename** reaches the scan itself, the history and the "Receiver;" line of a WSM file.
  - **Device Settings**: the sample rate field is kHz (the title said Msps) and also takes
    MHz ("2.4" was read as 2 kHz); the device list is wide enough; Cancel puts gain and
    sample rate back. Cancel in Scan settings puts back a suggested gain.
  - Empty check boxes are visible in the dark theme; the cursor reads the nearest point.
  - The window starts without setuptools (`pkg_resources` is gone); the package has a
    version (21.1.0).
  - Bands: Germany 470-608 and 614-698 MHz until 31.12.2030, professional productions only
    (BNetzA Vfg. 37/2026); Shure SLX-D S50 with 863-865 MHz, SLX-D P53 added.
- **Tuner I2C errors** (`i2c wr failed`, LIBUSB_ERROR_PIPE): the driver build scanner-v5
  (`drivers/rtlsdr-scanner-v5`, `python install_dll.py`) repeats a failed tuner transfer up
  to 3 times with the I2C repeater switched on again; the console prints how many were
  retried. The gain step calibration accepts steps up to 4 dB off nominal (real V4 steps
  measured 3.1-3.9 dB off).
- **USB errors**: after a USB error the dongle is opened again and the scan goes on
  (once per scan); a new scan waits up to 10 s for a dongle that is "not found or
  busy"; a tile that takes over 15 s (normally 0.1 s) stops the scan with a message.
  File > Export asks first while the scan in the graph is still running. On Windows the
  computer is kept from going to sleep while a scan runs.
- **Bands.** Band presets of Shure systems (PSM 200/300/900/1000, QLX-D, ULX-D, SLX-D,
  Axient Digital, UHF-R, BLX, SLX, PGX, GLX-D) and Sennheiser systems (ew 100 G3/G4,
  ew 300 G4). Scans only the bands of the chosen systems in one run. Each band is marked
  with what the chosen country allows for PMSE: 27 EU countries, Norway, Iceland,
  Switzerland, Liechtenstein, United Kingdom, Ukraine, Serbia (partial data) and Belarus.
- **WWB export.** CSV in the WWB layout (kHz), `.sdb2` and `.sdb3` (WWB 7). No values are
  invented for gaps in a scan; for a scan with gaps use `.sdb3` (WWB 7.9 draws a straight line
  across a gap of the CSV). The levels are dBFS/Hz at the gain of the scan (WWB shows
  them as dBm): set exclusion thresholds relative to the floor of the scan.
- **Sennheiser WSM.** *File > Export > Sennheiser WSM CSV* writes the layout of WSM's own
  receiver scans (EM 300-500 G3); WSM receiver scans can be imported and laid over an
  RTL-SDR scan. The level is dB above the floor x 1.3 (0..48), set from side-by-side scans
  with an EM 300 G3.
- **Window.** Dark theme, status line and error dialog, range presets, time left,
  spur marks, EU TV channel grid, regulation strip under the graph.
- **Safety and reliability.** Scan history stored without pickle, XML files with a DTD are
  refused, every uncaught error is shown in the window and written to the log, and the
  window never stays stuck in "scanning".
- **Tests.** A dongle simulator and about 1,950 automatic tests (no dongle needed), a window
  check and a test kit for a PC with a real dongle (`qa-kit` in the releases).

## Tested with

| | |
|---|---|
| Hardware | RTL-SDR Blog V4 (R828D tuner) |
| System | Windows 11, Python 3.13.17 64-bit |
| Libraries | numpy 2.5.4, pyrtlsdr 0.5.1, PySide6 6.12.0 |
| Driver | `rtlsdr-scanner-v8` = v7 on libusb 1.0.30 (checked on the V4 23.11.2026) |
| Automatic tests | GitHub Actions: Linux, Python 3.11, 3.13 and 3.15; Windows, Python 3.13 and 3.15; macOS, Python 3.15; simulator instead of the dongle |

Python 3.11 or newer; the window runs on PySide6. pyrtlsdr 0.4 and newer need the
`rtlsdr-scanner-v8` driver (or v7: the same driver code on libusb 1.0.29). V22.3 is checked on the V4 (18.11.2026, see the version list
above).

## Other dongles: Blog V3 and V4L (since V22.15, not checked on hardware)

The program names the model it opened (USB strings and tuner chip). **Only the V4 is checked on
hardware**; the others are checked on a USB model of the driver, without radio.

| Dongle | Shown as | Below 24 MHz |
|---|---|---|
| Blog V4 | `Blog V4` | upconverter |
| Blog V4L | `Blog V4L` | upconverter; not checked on hardware |
| Blog V3, other R820T | `R820T (V3 type)` | direct sampling: gain not used, mirror images above 14.4 MHz; the scan warns |
| R828D without the V4 strings | `R828D (not V4)` | warning: 16 MHz crystal is assumed - a V4 with erased strings is tuned wrong |

- Calibrations belong to the serial number **and the model**. Two dongles of one model with one
  serial number still share them: give each its own (`rtl_eeprom -s`).
- The built-in gain profile and the default tile ripple were measured on a V4. On another
  model run "Calibrate dongle", "Calibrate gain steps" and a gain survey of your own.
- The model is read only with the scanner library (`rtlsdr-scanner-v8`).

## Before you connect an antenna: no DC on the coax

**Never connect the dongle to a coax line that carries a DC voltage.** Wireless-mic
receivers and antenna distribution systems often put 10-15 V on their antenna lines to power
active antennas (the Shure UA874 needs exactly that) and in-line amplifiers. The dongle's
antenna input is not made for it and can be damaged.

- Antenna taken from a receiver or distribution system, or powered through a bias injector:
  switch that voltage off, or put a **DC block** between the powered side and the dongle.
- A DC block also cuts the power of the active antenna: the voltage must still be fed on the
  antenna side of the block.
- The dongle's own bias tee (4.5 V, never switched on by this program) is no substitute for
  10-15 V.

## Installation (Windows)

1. **Dongle driver.** Plug in the V4 and install the WinUSB driver with
   [Zadig](https://zadig.akeo.ie/) (standard RTL-SDR step).
2. **Python.** Install Python 3.15, 64-bit (or any of 3.11–3.15), then create a virtual
   environment:

   ```bat
   py -3.15 -m venv C:\wwb-scanner
   C:\wwb-scanner\Scripts\activate
   ```

3. **The scanner** from the source archive of this branch (no git needed):

   ```bat
   python -m pip install --upgrade pip
   python -m pip install ^
     -c https://raw.githubusercontent.com/IharBild/rtlsdr-wwb-scanner/v4-fixes/constraints.txt ^
     https://github.com/IharBild/rtlsdr-wwb-scanner/archive/refs/heads/v4-fixes.zip
   ```

   pip installs numpy, pyrtlsdr and PySide6 (Essentials + Addons) with it.

   For a fixed version use `.../archive/refs/tags/<tag>.zip` instead. Versions before
   V22.14 can show a part that was not measured as free in the exported file.

4. **rtlsdr.dll.** Unpack the same source archive, then with the environment active:
   `python drivers\rtlsdr-scanner-v8\install_dll.py` (puts the DLL into
   `C:\wwb-scanner\Scripts`; `... install_dll.py where` shows which DLL is loaded,
   `... install_dll.py rollback` restores the previous one).
5. **Start:** `C:\wwb-scanner\Scripts\wwb_scanner-window` (no console window; for a desktop shortcut)
   or `C:\wwb-scanner\Scripts\wwb_scanner-ui` (with the console: its lines are the log for a bug report).

No Python needed? Use the portable version from "Quick start" at the top.

### Updating

The same command with `--force-reinstall --no-deps` replaces the program files and keeps
your libraries, scans, calibrations and settings (they live in `%USERPROFILE%\wwb_scanner_data`,
or in the folder named by the variable `WWB_SCANNER_DATA`):

```bat
python -m pip install --force-reinstall --no-deps ^
  https://github.com/IharBild/rtlsdr-wwb-scanner/archive/refs/heads/v4-fixes.zip
```

### Switching from the original `pip install rtlsdr-wwb-scanner`

If the original package from PyPI is installed (maybe with files replaced by hand),
make a clean switch so no old or hand-made files stay behind:

```bat
rem 1. close the scanner; keep a copy of the old program folder
python -c "import wwb_scanner, os; print(os.path.dirname(wwb_scanner.__file__))"
xcopy /E /I /Y "<that folder>" "C:\wwb_backup\wwb_scanner"
python -m pip freeze > C:\wwb_backup\pip_freeze.txt
rem 2. remove the old program, then the files pip did not know about
python -m pip uninstall -y rtlsdr-wwb-scanner
rmdir /S /Q "<that folder>"
rem 3. install this fork without touching numpy / PySide6 / pyrtlsdr
python -m pip install --no-deps ^
  https://github.com/IharBild/rtlsdr-wwb-scanner/archive/refs/heads/v4-fixes.zip
```

Your `rtlsdr.dll` and the data folder are not touched. Going back: uninstall again and
copy the folder from `C:\wwb_backup` back.

## Usage in short

1. Antenna on (**no DC on the coax**, see above), close other SDR programs, start the scanner.
2. Pick a range preset or press **Bands...**: choose the country and tick the bands of the
   systems you bring. The next scan covers only those bands.
3. Once per gain setting: **Scan settings > Calibrate dongle...** with the antenna removed
   (levels the noise floor; below 31 MHz it hides the dongle's own lines).
4. Scan, then **File > Export**: `.sdb3` (WWB 7) or *Shure WWB CSV* for WWB (a scan of
   several ranges: `.sdb3` only), *Sennheiser WSM CSV* for WSM.

Sample rates above 2.4 MS/s: 2.56 MS/s gives a point step of 25.098 kHz, so neighbouring tiles
do not share bins and the scan has near-duplicate points (known, tested as an expected failure
in `test_qa_correctness`). The program warns above 2.56 MS/s; 2.4 MS/s is the checked default.

The country rules are a guide for planning, **not a legal document**. Rules change;
check with the national regulator before a show (Poland: UKE, Germany: BNetzA, UK: Ofcom).
Sources: CEPT ERC/REC 25-10 Annex 4 (EFIS, November 2026), BNetzA general allocation
(until 31.12.2032), ANCOM RO-IR MICRO 2025, NKEK resolution No 361 of 03.07.2024.

## Tests

No dongle is needed:

```bash
python -m pytest tests          # about 1,950 tests, dongle simulator
python tools/qa_ui.py           # opens the window offscreen, scans with the simulator
python tools/qa_sandbox.py      # all test types, report in Markdown
```

On a PC with a real dongle use `qa_pc.py` from the `qa-kit` archive of the release.

## License and credits

GNU General Public License v2 (see `LICENSE`). Original program by Matthew Reid
([nocarryr](https://github.com/nocarryr)). The V4 driver build is based on
[rtl-sdr-blog](https://github.com/rtlsdrblog/rtl-sdr-blog) and osmocom rtl-sdr
(GPL-2.0-or-later, libusb LGPL-2.1; sources in `drivers/rtlsdr-scanner-v4/source`).
Shure, Wireless Workbench and Sennheiser are trademarks of their owners; this project is
not affiliated with them.

## По-русски

Руководства на пяти языках — в разделе [Manuals / Руководства](#manuals--руководства);
по-русски: [Быстрый старт](wwb_scanner/manual/ru/quick-start.md), [Как и что измеряем](wwb_scanner/manual/ru/measurement.md).

**V23.3** (17.12.2026, ветка `v4-fixes`) — текущая версия, её ставят команды из раздела
«Installation»; установка драйвера для Windows 10/11, macOS и Linux — в [docs/INSTALL.md](docs/INSTALL.md).
Проверена автоматическими тестами на имитаторе; целиком на донгле ещё не проверялась. Последний полный
прогон на Windows 11 с V4 и антенной — V23.1 (03.12.2026: 302 PASS, 0 FAIL; выдёргивание донгла посреди
скана; нагрузка 30 мин, 63 скана без ошибок). На macOS и Linux с приёмником не проверялась.
**V22.15** — это тег `v22.15` (отдельной ветки V22 больше нет). Новое в V23.0 (V23.1: калибровка выравнивает пол и ниже 31 МГц, окно показывает, что делает программа после последней плитки): профили
приёмников и поддержка Airspy Mini (первые тесты на одном приёмнике — 08.12.2026), обработка
куска спектра одновременно с приёмом следующего, сборка библиотеки для Linux и macOS.
Подробно — [CHANGELOG.md](CHANGELOG.md).

Сканер радиоэфира для радиомикрофонов и in-ear-систем на недорогом донгле RTL-SDR Blog V4.
Скан экспортируется в Shure Wireless Workbench (`.sdb3`, `.sdb2`, `.csv`) для подбора частот.
Это форк программы nocarryr/rtlsdr-wwb-scanner, доработанный для RTL-SDR Blog V4 под
Windows: быстрее, без собственных помех донгла в скане, с автоусилением при перегрузке,
с диапазонами систем Shure/Sennheiser и правилами стран Европы.

- **Не подключайте донгл к коаксу с постоянным напряжением.** Приёмники и антенные
  дистрибьюторы часто подают 10–15 В на антенные линии для питания активных антенн
  (например, Shure UA874) и усилителей: вход донгла на это не рассчитан и может выйти из
  строя. Выключите питание на линии или поставьте **DC-блок** между стороной с питанием и
  донглом; активной антенне напряжение тогда нужно подавать со стороны антенны. Встроенный
  bias tee донгла (4,5 В, программа его не включает) эти 10–15 В не заменяет.
- Установка — шаги 1–5 выше (раздел «Installation»).
- Обновление — команда из раздела «Updating»; переход со старой версии из PyPI — раздел
  «Switching from the original…». Сканы, калибровки и настройки при этом сохраняются.
- Проверка на своём ПК с донглом — архив `qa-kit` из релиза, `python qa_pc.py --smoke`.
- Правила стран — подсказка для планирования, а не юридический документ: перед шоу
  сверяйтесь с регулятором (в Польше — UKE).
- V21.2: «Check peaks with less gain» — пики рядом с двумя сильными несущими (свои
  микрофоны у антенны) перечитываются с усилением на 10 дБ ниже. Продукт самого донгла
  при этом падает примерно вдвое сильнее, настоящий сигнал остаётся на месте. Продукты
  отмечаются розовой меткой «dongle product», из скана и файлов не удаляются.
- V21.3: установка на Python 3.7–3.14 современным pip; pip сам подбирает библиотеки под
  версию Python. Окно пока работает только на Python 3.7–3.10 (PySide2); на 3.11–3.14 —
  ядро, тесты и экспорт, окно появится с переходом на PySide6. Для pyrtlsdr 0.4+
  (Python 3.10+) нужен драйвер `rtlsdr-scanner-v7` — его ставит
  `drivers\rtlsdr-scanner-v7\install_dll.py`.
- V21.3.1: на Python 3.13 обработка плитки была в 6–8 раз медленнее (scipy 1.16+ считает
  welch по одному сегменту за раз); теперь своя функция Welch с тем же результатом.
  install_dll.py больше не трогает DLL другого Python, а ставит v7 в это окружение.
  v7 проверен на V4 15.11.2026: скорость как у v6, выдёргивание донгла посреди скана —
  скан продолжается без потерь.
- V21.4: окно работает и на PySide6 (Qt 6): на Python 3.11–3.15 pip ставит PySide6
  (только Essentials + Addons, около 125 МБ), на 3.7–3.10 остаётся PySide2. Один код для
  обоих; диалоги файлов и цвета и сохранённые настройки — через модуль WwbCompat.
  Проверено на V4 16–18.11.2026 (Python 3.13 и 3.7, ручные проверки, экспорт; WSM открыл наш файл).
- V21.4.1: в консоли — время проверки пиков и список проверенных пиков; счётчики I2C тюнера
  ещё раз перед закрытием донгла, если были повторы.
- V22.0–V22.3: новый фундамент по аудиту архитектуры 16.11.2026; что и как измеряется, не
  меняется. Нужен Python 3.11+ и PySide6 (для Python 3.7–3.10 — V21.4.1). Одна папка данных
  `%USERPROFILE%\wwb_scanner_data` (или переменная `WWB_SCANNER_DATA`): история, калибровки,
  один журнал, а теперь и настройки окна — INI-файл вместо реестра (при первом запуске они
  копируются из реестра). Настройки по умолчанию — в ядре; без tinydb. В ядре появились
  служба скана и события, сканы из нескольких проходов (основа режима «Точный») и
  интерфейс приёмника (основа для других приёмников). Проверено на V4 18.11.2026.
- V22.15 (01.12.2026): программа называет модель донгла (Blog V3 / V4 / V4L) и хранит
  калибровки разных моделей раздельно (на железе проверен только V4); импортированный скан больше
  примерно 30 000 точек рисуется без ложных разрывов и подвисаний окна (ошибка есть и в V22.14),
  файлы от 4 МБ читаются в фоне; первое значение Start / End при нескольких диапазонах Bands не
  теряется; предупреждение WSM «записано занято» видно в окне; убраны ложная копия «от 0 МГц» и
  ошибка окна Bands; предупреждение о DC на коаксе. Свои передатчики рядом с антенной при
  выключенном «Overload: re-measure with less gain»: ложные пики от перегрузки теперь проверяются
  с меньшим усилением (−11, при клипе −20 и −30 дБ) и помечаются как продукты донгла, непроверенные названы в строке состояния. По-прежнему: сканы с разрывами для WWB — только
  `.sdb3`. Проверено на имитаторе под Linux и на Windows 11 с V4 и антенной (01.12.2026: полный прогон набора проверок с нагрузкой 30 мин — 257 PASS, 0 FAIL, 2 WARN от радиообстановки). **Ещё не проверено:** новые пометки ложных пиков на настоящем донгле (повторный скан с включёнными передатчиками), WWB 7.9 и WSM 4.9 с файлами V22.15, portable-сборка, CI на GitHub.
- V22.14 (27.11.2026): неизмеренное не выглядит свободным (WWB: максимум в ячейке 25 кГц,
  в `.sdb3` разрыв — «нет данных»; WSM: разрыв = «занято» с предупреждением); пределы импорта; проверка
  настроек до открытия донгла; усиление по полосам не поднимается через неизмеренные ступени;
  калибровка донгла с 0,5 МГц и скрытие его собственных линий ниже 31 МГц (нужна повторная
  калибровка на каждом усилении); исправления окна, значок; Беларусь, S8, Литва, Сербия.
  Проверено на имитаторе, на V4 под Windows 11, в WWB 7.9 и WSM 4.9 (27–29.11.2026).
  **Известные проблемы.** В Shure CSV нет строк для разрыва скана, и WWB 7.9 рисует там
  прямую — участок выглядит измеренным и свободным: **сканы с разрывами экспортируйте в
  `.sdb3`**. Предупреждение о записи «занято» для WSM попадает только в журнал. При нескольких
  выбранных диапазонах Bands первое значение, введённое в Start или End Freq, теряется:
  введите ещё раз (так же в V22.13).
- V22.13: остаток внешнего аудита. График: 15 001 точка больше не превращается в 7 501, одна
  пропущенная плитка рисуется разрывом, число точек графика — по реальному шагу. История и файлы:
  веса перемеренных точек и продуктов сохраняются, пустые проходы читаются, испорченный индекс
  истории откладывается (а недоступный сейчас файл не заменяется пустым). .npz хранит время скана.
  Полосы потери чувствительности — по доле плитки из настроек. На Windows стандартная DLL вместо
  нашей называется в строке состояния.
- V22.12: «Own gain per band» включено по умолчанию (на V4 пол 470–560 МГц ниже примерно на
  4 дБ, 174–240 МГц — на 7,9 дБ, уровни сильных сигналов те же); у сохранённых настроек
  прошлых версий включается один раз, выключить можно в Scan settings. Драйвер scanner-v8
  проверен на V4 и стал драйвером по умолчанию (портативная сборка, установка). H13 в qa_hw
  сравнивает со сканами с одним усилением до и сразу после.
- V22.11: закалка по внешним аудитам. Экспорт пишется во временный файл и ставится на место
  одним шагом, во время скана — со снимка точек; имя, которое Windows держит за устройством
  («NUL.csv», «COM1.sdb2»), отклоняется. sdb3 и CSV для WSM несут время скана, при импорте оно
  восстанавливается. .npz хранит сырые уровни и проходы. CRC проходов sdb3 проверяется при
  импорте (неверный — предупреждение, данные читаются). Лимиты импорта (512 МБ, 20 млн точек и в
  CSV/WSM). Запись истории без файла точек — понятная ошибка. Драйвер **scanner-v8** (код v7 на
  libusb 1.0.30) в `drivers/rtlsdr-scanner-v8`, пока не по умолчанию. Портативная сборка: LICENSE,
  раздел о GPL и исходниках, SHA-256 архива.
- V22.10: шумовая проверка «Own gain per band» (более высокое усиление полосы — только если пол,
  приведённый ко входу, ниже хотя бы на 1 дБ; из усилений в пределах 0,5 дБ от лучшего берётся
  меньшее; каждая полоса проверяется на усилении скана). Фильтр ПЧ тюнера не шире 2,4 МГц (выше
  2,43 МС/с драйвер переключал тюнер в режим 6 МГц: выход ниже на 4–6 дБ; на 2,4 МС/с и ниже без
  изменений). Размер окна задан для 2,4 МС/с и следует за частотой: точка всегда 25 кГц (на
  3,2 МС/с окно 128). Гребёнка 4,16 МГц своего комплекта находится в скане, её линии до +7 дБ
  скрываются тем же переключателем, что и свои спуры; более сильные остаются и помечаются; сырые
  данные не меняются.
- V22.9: надёжность-2 (три прохода внешнего аудита V22.8). Донгл не закрывается под идущим
  вызовом USB; вызов на закрытом донгле — ошибка, а не обращение к освобождённому handle.
  Открытие донгла с тайм-аутом 20 с. «Own gain per band»: после сбоя USB следующая полоса идёт
  на заново открытом донгле, полоса, которую не удалось настроить, — «не измерена», остальные
  сохраняются; сбой в пробе — донгл открывается заново. История: изменения под файлом-блокировкой
  (две программы на одной папке теряли записи), замена файла через свой временный файл с повтором,
  пока Windows держит файл; не удалось сохранить — предупреждение, скан остаётся в окне.
  Усиление 0–49,6 дБ, частота 225–300 / 900–3200 кГц, поправка — целые ppm до 300 проверяются до
  открытия донгла; выше 2,56 МС/с — предупреждение. Импорт: лимиты sdb3 и npz, без NaN/Inf из
  CSV, DTD в любой кодировке отклоняется, разрыв sdb2/sdb3 остаётся разрывом. В sdb2/sdb3 — время
  скана, а не экспорта. Скан, остановленный до первой плитки, не оставляет пустую строку в списке.
- V22.8: надёжность (внешний аудит 22.11.2026). Донгл, который не принял настройки, закрывается,
  скан кончается ошибкой, следующий скан не зависает. Stop во время открытия донгла останавливает
  скан до первой плитки. Закрытие окна во время скана останавливает его и ждёт (программа падала).
  Сторож: скан стоит 60 с — стеки всех потоков в журнал. Донгл с зависшим вызовом USB не
  закрывается. Усиление не вернулось после автоусиления — скан останавливается с причиной.
  Проверка пиков ограничена временем, а не 30 плитками. Диапазон 0,5–1766 МГц; скан без точек —
  ошибка, плитки без данных — предупреждение. sdb3: разрывы = NoDataValue. В истории — метки
  скана и сырые уровни.
- V22.7: «Own gain per band» в Scan settings (пока выключено, до проверки на V4). Короткая проба
  перед сканом поднимает усиление в тихих полосах (например, 560–700 МГц на 49,6 дБ вместо 33,8),
  уровни приводятся к усилению скана по реальным шагам — несущие не «прыгают» на краях полос.
  Используются только ступени с калибровкой пола.
- V22.6: три окна БПФ (Hann, Blackman-Harris, Flat-top), считаются самой программой — те же
  значения, что у scipy; scipy больше не нужна, портативная версия меньше.
- V22.5: портативная версия для Windows без установки Python — папка с `wwb_scanner.exe`
  (zip в каждом релизе). Все данные — в папке `data` рядом с exe, флешка переносит их между ПК.
  Драйвер WinUSB (Zadig) нужен один раз на каждом ПК. Проверка без скана: `wwb_scanner.exe --selftest`.
- V22.4: калибровки у каждого донгла свои — в папке `calibration\sn-<серийный номер>`.
  Используются калибровки открытого (или выбранного в Device Settings) донгла, Scan settings
  показывает, чьи. Калибровки, сделанные до V22.4, достаются первому донглу после обновления
  (копируются: V22.3 их по-прежнему видит). У многих донглов, и у V4, заводской серийный номер
  00000001: два таких донгла не различить — программа предупредит; дайте каждому свой номер
  (`rtl_eeprom -s`).

[osmosdr-wiki]: https://osmocom.org/projects/rtl-sdr/wiki
