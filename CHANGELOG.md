# Changelog

Versions up to V22.14 are described in [docs/HISTORY.md](docs/HISTORY.md).

## Unreleased (everything under GPL v2, branch `gpl2-clean`, 30.12.2026)
The program is under GPL v2 only. Two of its libraries were not: pyrtlsdr (GPL v3 or later) and Qt Charts (GPL v3 or
commercial). Both are gone.
- `wwb_scanner/receivers/librtlsdr.py` calls the dongle library itself. The samples are the same bit for bit and the
  tuner gets the same registers at every retune as with pyrtlsdr 0.5.2 (driver scanner-v7 on the USB model). A dongle
  just opened is tuned to 100 MHz (before: 80 MHz) and set to 2.4 MS/s until the settings are written. **Not checked on
  a dongle.**
- The graph is drawn by the program (`plot_item.py`, `PlotView.qml`): the same place, size and look, antialiased lines;
  each scan is an image of its own, so a running scan paints only its own curve. New scans take other colours than
  before. Speed and look on a real screen are not measured yet: `tools/qa_graph_bench.py`.
- PySide6-Addons is no longer needed.
- Portable builds: OpenSSL, the run-time hooks of PyInstaller (both Apache-2.0) and the parts of Qt under GPL v3 only are
  left out; the build stops when one of them is there (`tools/portable/contents.py`). Trial build on Linux: self-test
  passed. Windows and macOS: not built yet.
- The portable Windows build brings no libraries of Microsoft any more (GPL v2, section 3). It needs the
  [Microsoft Visual C++ Redistributable (x64)](https://aka.ms/vc14/vc_redist.x64.exe), once per PC; the program says so
  when a file is missing or too old, and a shortcut to the download is next to the exe (`tools/portable/msvc.py`).
- The .dmg is made with the Python of setup-python; the one of `install-macos.sh` has OpenSSL built in.
- New in the builds: `licenses/` with THIRD-PARTY-NOTICES.txt. New on the page of a release: the source code of the
  program and of its GPL and LGPL parts (`WWB-Scanner-<version>-sources.tar.gz`).
- `wwb_usb_driver.exe` is labelled GPL-2.0-or-later (it contains libwdi, LGPL v3 or later); only the label changed.
- Help > About WWB Scanner: authors, license, source code. The files of Matthew Reid say that and since when they were
  changed.
- Old driver builds v4 to v7 and the trial build v9 are gone from `drivers/` (they are in the tag v23.6).
- The full MIT text of wsm-wwb-bridge; arrays of the scan database are written by own code (same format).

## Unreleased (rare cases of the audit of 22.12.2026, 29.12.2026)
- A scan exported to `.npz` keeps its marks (overloaded, not measurable, less sensitive ...): after File > Import such
  a place looked like any other, and free.
- Linux and macOS: the dongle library has patches 0011 and 0012 of scanner-v10 (a failed USB read at open does not
  switch the bias tee on; failed register writes are counted).
- With two dongles of one serial number, a scan no longer goes on with the other one after its own drops out.
- A lost settings database no longer gives old scans the settings of new ones.
- The cursor follows a zoom made with the keys or buttons; the zoom stops at 50 kHz.
- A text that is not a number no longer sets a frequency to NaN.
- The default range is no longer shared between configurations; an export builds its file once.
- A new colour of a scan is kept in the history (and so in a saved session).

## Unreleased (fixes before the release, 29.12.2026)
- "Cancel" and Esc of View > Theme put back the theme and the TV plan.
- A second dongle with other gain steps no longer overwrites the saved gain: the scan takes the step nearest to the
  chosen value.
- A WWB `.sdb2` / `.sdb` with several data sets is read whole (the maximum of each frequency); before, only the first.
- An error while the marks of the graph are updated is written to the log.
- Before the first scan the window says that the antenna coax must carry no DC voltage.
- The manual says that the Airspy Mini reads a clipped tile again (it does since 24.12.2026).
- Window (audit of 27.12.2026): Free ranges opens beside the column of the scans and can be moved by its head; the
  fields have frames; the "i" marks work from the keyboard; the View menu is grouped; no "other scans" line in the
  legend; the presets are translated and "All" ends where the receiver ends; Free ranges, My frequencies and the
  manual have the head with the cross.

## Unreleased (airspy.dll from libairspy master and libusb 1.0.30, branch `airspy-dll-master`)
The `airspy.dll` of the portable Windows build is now libairspy master `fc61ab6` (was 1.0.10): a control request to a
hung Airspy ends after 500 ms, libusb 1.0.30 is linked in. The sample converters stay those of 1.0.10 (MIT). WinUSB
RAW_IO is in the file but off (`WWB_AIRSPY_RAW_IO=1` turns it on). On the owner's PC: no samples lost in 8 x 60 s,
one scan without antenna; the portable build with this file is not checked.

## Unreleased (the smaller items of the deep test of 27.12.2026, branch `audit-s4`)
From the keyboard: Tab reaches the scan cards (Space selects one) and leaves the list in My frequencies instead of
writing a tab into it. A screen reader now reads the names of the number fields, of the check boxes in Bands and on
the scan cards, and of the text areas (W-13). On the light theme the "Not understood" lines and the peak table are
readable (they were as faint as 1.5:1).

Export of a scan that is hidden on the graph says that it is hidden (W-14).

Stop pressed before a scan has started running is not lost (C-6). A tile calculation whose thread has died ends the
scan with an error instead of waiting for ever (C-5). Durations are measured with a clock that a change of the
system time does not move (C-8). A calibration or list that can not be written leaves no temporary file (CODE-1).

A damaged session file is refused with a message in two more cases (F-8). Control characters in a scan name no longer
spoil the files for WWB (F-9).

## Unreleased (window audit of 27.12.2026, D1 and D2: Free ranges)
With a country chosen, "free" in the row above the graph, the green bands and the sum of the list count only what its
rules allow. Ranges for which the country has no rule are listed after those, under their own heading, and painted
grey. A click on a range in the list puts the cursor of the graph there. The status "No data" is now "Rule unknown":
it read as "not measured". Not changed: the suggested threshold, and the files of "Save for WWB" (they still include
the ranges without a rule).

## Unreleased (fixes after the deep tests of 27.12.2026, branch `audit-fixes-2712`)
The window no longer stops for about a second after scans and calibrations with an Airspy Mini: joining the
own lines of two calibrations tests the receiver's grid only for lines that overlap.

Free frequencies of an imported scan: a frequency on a hole of the grid reads "not measured", not "below the
threshold" (F-2); next to a part with a finer grid a free range no longer runs over an occupied point (F-6).

A session or a list for WWB saved under a name typed without the extension no longer replaces a file that is
there: it gets "-2" in its name, as exports do (W-8).

The window asks before it closes while scans made in it are in no session and no exported file (W-11). In the
questions before an export the safe button has the keyboard focus: a space at once no longer exports (W-4).

Calibration at a large Window Size (Precise on the Airspy Mini) was refused with a terminator: "55 strong signals
are received". A line is now counted as strong by its power, not by its height over the floor in a narrow point.

A floor calibration made before V23.2 at a Window Size other than the standard one is used again (F-5).

`sampling.retune_settle_samples` can not be set below 4096 (it was 1024): a smaller value is ignored with a warning.

GitHub builds: only the jobs that attach the files to a release may write to the repository, and every action is
pinned to a commit (audit S-4).

View > Narrow check finds its candidates on a full scan about 10 times faster (audit P-3).

Bands > Free ranges with thousands of ranges (a threshold in the noise): the window lists the first 500 and paints
the 500 widest, so it keeps answering; Copy and Save for WWB have all of them (audit P-2).

File > Save session and Open session write and read in the background: the window says so and keeps answering on a
slow disk; an error is shown in a window (audit P-1).

With "Larger" text the Free ranges window is as wide as its buttons need, they no longer go past the edge of the
screen (audit W-12).

Many own frequencies close together (an imported show) no longer cover the curve: there they are short ticks at
the top of the graph, without names (audit W-10).

tools/airspy_tail_probe.py no longer lets the program drop the late buffers: on a slow computer it measured 0.

A dongle chosen while a scan runs: after the scan its calibrations are shown and used (D-3).

A small crafted show or own-frequencies file no longer freezes the window for many seconds (S-3).

Airspy Mini: after a pause of the program (a long export, "Changes since a scan") the buffers queued by the library
could hold the previous frequency and a whole tile was wrong without a word (C-2). A buffer that comes late now
means the queue may be full, and all of it is thrown away (9 buffers instead of 3).

An error in a step after the last tile no longer leaves a measured scan uncropped and out of the history: it is
kept without that step, with a warning (C-4).

A scan name, zone or venue of a foreign file is shown as plain text: "<img src=http://...>" in it made the program
contact the author of the file (S-1).

Free frequencies: a TV channel that holds a multiplex (nearly all of it above the quiet level of the TV band) is
never free, whatever the threshold - on recorded scans a weak faded multiplex had up to several MHz "free" (L-1).
A scan with no quiet part takes its threshold, and the zero of the WSM file, from the floor calibration when the
quiet part is 20 dB or more above it (M-3); a WSM file of a band with 7 of 8 channels taken no longer puts its zero
on a multiplex.

Floor calibration: a raised block in 470-960 MHz wider than 24 MHz (four TV multiplexes side by side, LTE 800) is
left out of the floor shape like a narrower one and named in the message; before, every later scan was lowered
there by the level of that block (M-4).

A point that one tile alone showed next to strong carriers is still taken from the other tiles on the screen, but
it is no longer called free (a slotted transmitter such as DMR looks the same), and the WWB/WSM files keep the
level that was seen (M-5).

Audit S-2: new driver rtlsdr-scanner-v10 (Windows x64). A failed USB read at open or in a GPIO function no longer switches the 4.5 V bias tee on, and a failed input switch of the V4 is reported and repeated. Default on Windows since 28.12.2026, after a run on a V4; the failure itself is checked on the USB model only. Linux and macOS stay on v8.

Audit E-4: a dongle with a failed register write at open or in its set-up is opened anew; when the write keeps failing the scan stops with an error. Before, one failed write could leave for example the spectrum inversion off for the whole scan, without a word. Needs driver scanner-v10 (the check of failed tuner transfers also works with v8).

Airspy Mini: an own line on a multiple of 6 MHz is hidden up to 9 dB over its calibrated level (6 dB before; L-2,
owner's decision). Without antenna such lines moved by up to 8.5 dB between scans and showed as occupied. The price:
a transmitter exactly on such a frequency and weaker than that is hidden too.

Occupied or unmeasured frequencies that could read as free:
- Free frequencies: a new scan gets its own threshold; a threshold typed without its minus is a level below zero.
- A list for WWB saved after a stopped scan excludes what was asked for and not read.
- Watch frequencies and Narrow check: a reading that measured nothing says "Not measured", not "Quiet".
- A coarse imported scan no longer calls an unmeasured own frequency "below the threshold"; changes between two
  scans count a hole of either scan as not compared.

Receiver:
- A dongle the driver set up wrong after a USB error (no tuner, a Blog V4 with the crystal of another tuner) is
  opened anew; one USB error while it is set up no longer ends the scan; a failed open leaves no open handle.
- Frequency error: above 50 ppm it is refused (before: "Saved", then not used); it is saved for the receiver that
  was measured, also when another one is chosen in the window meanwhile.

Window and files:
- Number boxes take what is typed ("3,5" was 35); "518 200" is not read as 518.
- Narrow check works on a scan made in the window.
- The level correction also acts on `.sdb2` and `.sdb`; a correction kept from the last export is said before the
  file is written.
- Settings are no longer reset on the second start after an update (Max hold, spur marks, TV plan).
- Portable program: a full or pulled out stick no longer ends a scan.
- A curly quote in a path no longer breaks the desktop shortcut; a broken character in a scan name no longer stops
  the WSM export.

Checked on the dongle simulator and the USB model of the driver only: no receiver, no Windows, no WWB or WSM.

Watch keeps the computer awake, opens the receiver again after a USB error (3 tries), and when it gives up no row stays "Quiet": every row says "Not measured" (audit C-3).

## Unreleased (window audit, quick items D3-D6, branch `window-audit-quick`, 27.12.2026)
- Graph: a line left in the scan on a frequency of the dongle's own noise is marked with a tick at the bottom; the
  full line with its text comes when the view is 100 MHz or narrower. Before, up to 90 lines stood over the curve.
  The cursor names a kept line too.
- The switch of these marks moved from View > Theme to View, next to "Marks of hidden spurs". The two no longer depend
  on each other.
- Scan settings with an Airspy: "Hide images", "Remove tile ripple" and "Own gain per band" are greyed out and marked
  (RTL): a scan with this receiver skips them. The stored settings are kept for the RTL-SDR.
- Changes since a scan: about 15 times faster (133 000 points: 0.35 s -> 0.02 s in the sandbox), the same numbers.
- The status line after a scan, a calibration and an export is translated as a whole (it was partly English). A
  warning has the "Full scan report" button too.
- The legend over the list of scans wraps instead of running over the edge of the window.

## Unreleased (Scan settings: the calibrations can be read, branch `settings-calibration-layout`, 27.12.2026)
- "Dongle calibrations": five rows of one shape (floor, gain steps, frequency correction, frequency scale, gain): the
  state in full under the name, one button at the right edge. Before, the serial number and the result of "Suggest
  gain" ended in "...", and only one result was seen at a time.
- The row of the frequency correction shows the saved value and its date, not only the result of a measurement made
  just now.
- The window type and size are in the card of the sweep parameters (a profile sets the size too); the number fields
  of this window have an edge. With the largest text the window has one column.
- "index 18" of the Airspy Mini is translated.
- The buttons are now "Measure", "Check", "Suggest" next to the name of the row; screen readers get the full name.

## Unreleased (portable Windows build: drivers inside, 24.12.2026)
- The portable program carries `airspy.dll` (libairspy 1.0.10, built from source): an Airspy Mini needs no file of
  its own any more.
- When an RTL-SDR dongle is plugged in without a usable driver, the window offers "Install the driver": Windows asks
  for administrator rights and the WinUSB driver is set, as by hand in Zadig. A certificate made on the PC is added to
  its trusted certificates (`drivers/winusb-helper/README.md`).
- Not tried on a real Windows PC or with a receiver: the installation of the driver and this build of `airspy.dll`.

## Unreleased (ppm correction measured on 4G/5G cells, branch `ppm-lte-nr`, 24.12.2026)
- Fix (branch `ppm-weak-cells`, 27.12): weak false cells no longer outvote strong ones. Only cells with PSS z of 30
  or more vote; a weaker one can only confirm a strong one, and nothing is saved from weak cells alone.
- New: "Measure ppm (4G/5G)" in the settings window and `python tools/cell_ppm.py` (`--airspy` for the Airspy Mini).
  The frequency error of the receiver is measured on LTE cells (bands 20 and 8) and 5G NR cells (band n28) by their
  synchronisation signals. Two or more cells within 0.5 ppm give a correction that is saved for this receiver.
- One rule for the RTL-SDR and the Airspy Mini: when the receiver is opened, the program shifts every frequency it
  tunes to by the saved value (fractions of a ppm count). librtlsdr's own correction is not used for it, and the
  sample rate is not corrected.
- Without a saved measurement nothing changes.
- Limits: the error must be below 50 ppm (above that a wrong value can come out); a correction of the settings is not
  replaced by the saved one.
- Checked on synthetic signals, on the dongle simulator and on public recordings of other people's RTL-SDRs
  (two LTE cells at 796 and 806 MHz gave 61.68 and 61.52 ppm; their true error is not known).
- Run once on the owner's RTL-SDR Blog V4 (25.12.2026, Warsaw, console tool): 3 LTE and 3 NR cells, +0.22 ppm (spread
  0.29 ppm), correction 0. In the samples of that run two carriers with a clear PSS (803.5 and 927.5 MHz, same
  frequency error) were left out because their SSS score was below 0.25.
- The window button on the same PC the same night: +0.19 ppm from 4 cells (spread 0.36 ppm), correction 0. Its result
  was below the fold of "Scan settings"; fixed (checked on the simulator only).
- Not checked: a correction other than 0 on hardware, a dongle with a large error.
- The same night on the owner's Airspy Mini (console): -4.34 ppm from 5 cells (spread 0.17 ppm); no calibration is
  stored in that receiver. The shifted tuning has not been tried on a device.
- `tools/cell_ppm.py --check` (with `--airspy` for the Airspy Mini): measures with the saved correction on; about 0 ppm
  must be left. Nothing is saved.
- A scan made with a measured correction keeps it (`ppm_marks`, in the history and the session file).
- "Suggest gain" in Russian, Polish, Ukrainian and Belarusian showed "%%" for the percent of clipped tiles; one sign
  now.

## Unreleased (own frequencies from WWB and WSM files, intermodulation, a list for WWB, 25.12.2026)
- My frequencies: **From a WWB or WSM file...** reads a WWB show or workspace (.shw, .cws), a WWB coordination report
  (.csv), a WSM project (.wsm) or a "MHz name" list. Tried on the sample files of
  github.com/stoatworks-labs/RFutils only, not on files of the owner's WWB or WSM. The parsers follow
  stoatworks-labs/wsm-wwb-bridge (MIT, notice in `wwb_scanner/show_import.py`).
- My frequencies: **Check** looks for intermodulation between them (2T3O, 2T5O, 2T7O, 2T9O, 3T3O, carrier spacing).
  Own code. All listed frequencies count as sources; receiver filters are not modelled. The starting spacings are
  choices of the program. A show file brings its own spacings.
- Free ranges: **Save for WWB...** writes an inclusion list with ranges (`.ils`), exclusions (`.fxl`: the rest of the
  scanned range, unmeasured parts included) or frequencies every 25 kHz (`.txt`), each narrowed by 100 kHz. The
  layouts follow files of WWB 7.9. WWB 7.9 imported the written `.ils` and `.fxl` (owner's PC, 25.12.2026).
- Export: **Level correction for WWB, dB** (0 by default) is added to the levels of .sdb, .sdb2, .sdb3 and Shure CSV.
  Gaps stay gaps; WSM and NumPy files are not changed. It does not make the levels calibrated dBm.
- Bands: Shure SLX-D J52 is 558-602 and 614-616 MHz (was 558-616, spec sheet). Added Sennheiser EW-D, EW-DX and
  Digital 6000 (docs.cloud.sennheiser.com).

## Unreleased (RTL-SDR Blog V3 below 24 MHz, 23-24.12.2026)
- V3 below 24 MHz (direct sampling, the gain setting does not act): a clipped tile is no longer read again with less
  gain, neighbour tiles and peaks are not re-read, and a band that starts below 24 MHz has no own gain per band. The
  overload has its own card without advice about the gain (with translations).
- V4, V4L and an unknown dongle as before.
- Checked on the USB model and the simulator only, not on a V3 dongle.

## Unreleased (RTL-SDR Blog V3: Suggest gain below 24 MHz, 25.12.2026)
- "Suggest gain" chooses no step for the part of a scan below 24 MHz on a V3 (the gain does not act there) and
  says so. Other dongles as before. Checked with the profile only, not on a V3 dongle.

## Unreleased (Airspy Mini: overloaded tiles are read again, 24.12.2026)
- Airspy Mini: a clipped tile is read again with less gain (from index 15: 13, 12, 10, 8) and its level is put back by
  the steps of the gain table; peaks next to strong carriers are checked. Neighbour tiles, image removal and gain per
  band stay RTL-SDR only. RTL-SDR as before.
- Airspy Mini: the window names the built-in table for the gain steps (it said "nominal steps") and no longer
  speaks of an 8-bit converter or a step calibration beside them. The button of that calibration is hidden.
- Airspy Mini: overload level 0.45 of full scale (was 0.25); gain steps of the built-in profile from the survey of
  24.12.2026.
- Checked on one Airspy Mini with the signals on the air (24.12.2026, indices 19 and 21 against 15,
  `tools/qa_airspy_reread.py`): FM 100-108 MHz read -1.5 and -6.0 dB without the re-reading and +0.7 dB with it, GSM
  936-942 MHz -3.9 and -9.8 dB without and 0.0 dB with it. Not checked: a transmitter of one's own next to the antenna,
  a Mac.
- By the code (not tried): a transmitter that sends in bursts and is silent while the tile is read again can be lost
  from that tile, as with the RTL-SDR.

## Unreleased (dead code removed, 23.12.2026)
- No change in behaviour: unused imports, variables, functions, classes, commented-out lines and the old Eric IDE
  project file `Rtl WWB Scanner.e4p` are removed; in the QML files unused properties, functions and imports.

## V23.6 (23.12.2026)

Everything since V23.3; V23.5 was not released on its own and is part of it (below). The owner tried the new functions
(watch, changes, narrow check, profiles) with the RTL-SDR Blog V4 and reported on 23.12.2026 that they work; no numbers
were taken, so the `TODO-HW` limits named below stay.

- Airspy: the limit of 3 reopens after a USB stop counts the stops in a row (no tile measured between), not all stops of the scan. Four stops with good tiles between them ended a scan with the false "unplug and replug". The status line of a scan says "USB reopened N time(s)" when it happened. RTL-SDR as before.
- A line on the receiver's own grid that stays in the scan because it is louder than in the calibration is marked "own frequency, N dB louder than without antenna: pickup?" (with the antenna 480, 600 and 630 MHz read 13-21 dB over the terminator values: they come in through the antenna, they are not made in the dongle).
- Newest versions, the same on Windows and on the Mac (22.12.2026): Python 3.15.3, numpy 2.5.5, PySide6 6.12.1,
  pyrtlsdr 0.5.2, PyInstaller 6.22.3, uv 0.14.0. The new `constraints.txt` holds the tested versions; CI, the portable
  builds and `install-macos.sh` take them, so a later release of a library does not change a build. **macOS 14.4 or newer
  is needed now** (it was 12): Qt 6.12 is built for it; on macOS 12 and 13 the last version is V23.3. Python 3.11
  still installs (`setup.cfg` minimum unchanged). CI runs on Ubuntu 24.04 and 26.04, Windows Server 2025, macOS 15
  and 26; the Intel `.dmg` is built on `macos-26-intel` (GitHub ends `macos-15-intel` in 2027).
  The license is written as SPDX `GPL-2.0-only` (setuptools 77+). Not checked on a Windows PC, a Mac or a dongle.
- Fix for Python 3.15 (UTF-8 mode by default): a file in the code page of Windows (cp1251...) is read as before
  (`file_handlers/importers.code_page`), and `--make-shortcut` does not fail on PowerShell messages in cp866.
- The warnings about the sample rate (levels at 2.56 MS/s about 1.4 dB lower, points off the 25 kHz grid, rates above
  2.56 MS/s) are a card "Sample rate" of "To check", with "Receiver settings". In the status line the next message of the
  same scan replaced them (PC check of 22.12.2026, V4). The card is made from the settings stored with a scan, so a scan
  from the history gets it too. RTL-SDR only. Checked in the simulator; on the owner's V4 at 2.56 MS/s (23.12.2026) the card
  is shown and its button opens the receiver settings.
- The hint about the 25 kHz grid named a rate that did not help when Window Size was not 96: with 240 it promised 25 kHz
  points at 2.55 MS/s, where they are 10 kHz apart too (seen on the owner's V4, 23.12.2026). A rate is named only when
  the points fall on the 25 kHz grid there and do not at the chosen one; with Window Size 240 or 256 there is no hint.
- Fixes of the audit of 22.12.2026. Found in the simulator and on the owner's V4 (2.56 MS/s, and a range narrower than one tile
  step); the fixes are checked in the simulator only.
  - All tiles of a scan lie on one grid of whole FFT bins (step = whole number of bins, readings put on that grid). When the
    sample rate is not a whole multiple of the window (2.56 MS/s with 96 bins; 2.4 MS/s with 512) overlaps were not averaged bin
    for bin: pairs of points 10 Hz apart, more noise, a carrier at Start weak, a hole after a tile read again. The scan of
    470-500 MHz at 2.56 MS/s has 1196 points instead of 1230. At 2.4 MS/s with window 96, 192 and 384 and at 2.05 and 2.55 MS/s with 96
    the result is bit for bit as before (compared in the simulator). At 2.048 MS/s (bins of 18.79 kHz with the setting 96 or 128)
    it changes too. The bitwise reference of `uhf_rate_2560` is now taken on
    this code (`tests/bitwise_scenarios.py --write-changed`); the Windows one was measured on the owner's PC (22.12.2026).
  - A range narrower than one tile step (under about 0.8 MHz) reads a second tile: its first 50 kHz were the DC gap of the tile.
  - F5 and Start take a Start / End typed and not confirmed; before the old range was scanned. A field that was not typed in
    keeps a value finer than it shows.
  - A zoomed or scrolled graph follows new data: the level axis moves with it, the view stays inside the data. A new
    scan wholly outside the view (also one opened from a file or a session) is brought into view. A hidden scan is
    not part of the range of the graph.
  - A second scan a little wider than the first was cut off at the edge of the frequency axis.
  - The list at the cursor names only scans that measured that frequency.
  - File > Quit closes the window as the close button does.
- `tools/qa_rate_bench.py`: one command on the PC with an RTL-SDR compares the sample rates whose points lie exactly
  25 kHz apart (2400, 2550 and 2875 kHz; 2560 for contrast) on 470-560 MHz: scan time, point step, floor, lost tiles and
  the spread of two scans, order A B C D D C B A. Samples lost on USB can not be measured directly: a raised floor or lost
  tiles point at them. Checked on the simulator only (`--simulate`), not yet on a dongle; the limits are `TODO-HW`.
  No program setting changes: a rate can already be typed in Receiver settings and the window follows it.
- Airspy, Windows: the stream could stop right after a retune ("the Airspy stopped sending samples"): a USB
  transfer put back into the queue by the short-lived thread of the retune was cancelled when that thread ended.
  Every call that does USB I/O while the stream runs is now made by the thread that holds the stream (seen in a
  `LIBUSB_DEBUG=4` log of 22.12.2026, 3 of 3 stops). Checked on the stand-in; with the fix the owner saw no
  stops (23.12.2026, the length of the run was not noted).
- Trial driver **scanner-v9** (Windows x64, not the default): the LNA, mixer and VGA codes of the tuner can be set
  separately; `tools/vga_probe.py` measures what moving gain from LNA and mixer into the VGA changes (peaks, floor,
  clipping) against the gain step of the scanner. The scanner itself does not change the VGA; the 29 gain steps write
  the same registers as with v8. Whether it helps is not known. `TODO-HW`: DLL and tool not run on a dongle.
- Airspy: without a floor calibration for the settings of the scan its own lines (multiples of 6 MHz and others) were
  left in the scan without a word; the status line and a card under "To check" say it now. `TODO-HW`: not checked on an
  Airspy.
- View > **Watch frequencies** (Ctrl+L, asked by the owner 22.12.2026): the dongle listens to Bands > My frequencies and
  the markers in turn (40 at most, 0.1 s each) until Stop; per frequency: signal now, in how many rounds there was one,
  when it was seen last. An own spur is not counted as a signal. A signal shorter than a round can be missed; the window
  shows how long a round takes. Closing the window stops the watch. `TODO-HW`: round time and verdicts not measured.
- View > **Changes since a scan** (Ctrl+K): the scan chosen on the graph against another one: what appeared and what is
  gone by 3, 6 or 10 dB. The common shift of the levels is removed and named; what one of the two scans did not measure
  is counted apart, never as gone. Both scans are only read.
- Start while the dongle is busy with the narrow check or the watch now says so in the status line (before: nothing).
- View > **Narrow check** (Ctrl+R, asked by the owner 22.12.2026): the dongle reads again, with bins of at most 300 Hz,
  the markers, the spurs the clean scan hid or kept and weak narrow peaks of the chosen scan (20 at most, 0.1 s each,
  the gain of the settings). Each row says: narrow carrier, own spur of the dongle (likely), wide or modulated signal,
  or nothing over the floor, with the offset from the point or the spur. A hidden spur that reads as a carrier is named
  as occupied. The scan, the export and the history are not changed; a scan does not start while the check reads.
  A transmitter exactly on an own spur reads like the spur. `TODO-HW`: limits of the verdicts not measured on a dongle
  or in air.

- Scan profiles (decision of the owner, 22.12.2026): a profile now sets samples per sweep, sweeps per scan, overlap ratio
  and window size, not the sweeps only. Fast 2048 x 10, 0.65, window 96; Standard 2048 x 20, 0.65, 96 (the tested values);
  Precise 2048 x 40, 0.65, window **192** (12.5 kHz points; a narrow carrier stands up to 3 dB higher, the noise of a
  point as in Standard; wide signals look the same). The floor of a Precise scan is levelled only after a floor
  calibration at window 192. The button of the profile in use is now visibly filled (before, the mark could not be seen);
  it is marked when all four values are its own. The window type is not changed.
  `TODO-HW`: Fast and Precise not measured on a dongle. Changed expected values: `test_ux16_scan_profiles.py`
  (a profile is four values, not a number of sweeps).

- `tools/qa_v236_hw.py --record-iq` finds the own lines itself: with the terminator on it reads a few tiles on every multiple of 14.4 MHz
  in 470-790 at 49.6 dB (where the own lines of the V4 were measured; at 33.8 dB none were seen on 489.6-576 MHz, 21.12.2026) and
  records the long IQ on the strongest ones (3 dB or more over the floor); none found: the four old frequencies.

- View > "Intermittent signal marks" (off by default): short ticks on the plot where one tile read a signal 3 dB or
  more louder than the average of the tiles (`scan_objects/peak.py`), with a legend entry. Drawn only, the data and
  the export do not change. Neighbouring points within 75 kHz make one mark, at most 600 marks (the strongest).
- RTL-SDR: after the retune of a scan tile 4096 samples are dropped instead of 16384 (decision of the owner, 22.12.2026). Measured on
  one RTL-SDR Blog V4 (21.12.2026): 8.3 % faster (7.5 -> 6.9 s on 470-560 MHz), levels differ by 0.13 dB, within the noise between two
  scans (`TODO-HW`: one receiver). The reads after a change of the gain and the Airspy keep their numbers. The old behaviour:
  `sampling.retune_settle_samples` = 16384 (config; whole number 1024-16384). Tests: `test_sample_processing_retune_settle_setting.py`;
  changed expected values: `test_off_by_default` and `test_only_the_read_after_a_retune_changes` in `test_sample_processing_retune_discard.py`,
  `test_sync_read_gives_a_processed_tile` in `test_tile_processing.py` (the first read is 4096, not 16384); the bitwise scenario
  `overload_images` is pinned to `retune_settle_samples` = 16384 (its reference was made with it; expected values unchanged).

- `tools/qa_airspy_hw.py`: one command on the PC with an Airspy Mini checks listing time, scans at 6 and 3 MS/s, repeatability and
  the own lines after cleaning (A1-A6). Measured 21.12.2026: with a terminator the Airspy has own lines at multiples of 24 and 30 MHz;
  they are hidden only after a floor calibration (terminator, same gain and rate), as for the own lines of the grid.

- `tools/qa_airspy_hw.py`: the same for the Airspy Mini, no questions: time of the receiver listing, a short scan, 470-790 MHz
  at 6 and 3 MS/s (time, tiles, overload), repeatability of three scans, own lines at multiples of 6 MHz, and
  `tools/airspy_probe.py` with frequencies chosen from the scan. The gain per band (K-4) does not work on the
  Airspy and is not checked. Checked on the stand-in of libairspy (`--simulate`), not on an Airspy.
- `tools/qa_v236_hw.py`: one command on the PC with the dongle checks what V23.6 changed (memory after import, time
  of the receiver listing against the 10 s limit, gain step at band borders in off / log / on, settle 4096 against
  16384 with the repeat noise for comparison) and writes `qa_v236_report_<date>/report.md`; `--record-iq` records IQ
  tiles at the spur frequencies (terminator, antenna, microphone) for the DSP-1 check. Only reads the air; checked on
  the simulator only (`--simulate`), not yet run on a dongle.

- Fix (K-4, found on the owner's PC 21.12.2026): the step check at a band border took the noise floor from the border
  tile itself. A signal wider than the tile (a 7.8 MHz TV multiplex, tile 2.4 MHz) filled it, the floor was the signal,
  no bin stood 15 dB over it and the border stayed "not measured". The floor of each gain is now the quietest of the
  border tile and of four tiles at -6, -3, +3, +6 MHz (`STEP_FLOOR_OFFSETS_MHZ`, TODO-HW): about 1 s more per border,
  only with `band_gain_step_check` on or log. Test: `test_a_signal_wider_than_the_tile_is_measured` (red before).

- Less committed memory: the package sets `OPENBLAS_NUM_THREADS=1` before numpy is imported (a value the user sets stays).
  The program never calls BLAS, but numpy's OpenBLAS started one thread per logical CPU at import and reserved 32 MB
  for each. Measured on the owner's PC (12 logical CPUs, bare `import numpy`, Private Bytes): 370 MB before, 16-17 MB
  with one thread. This is committed memory, not RAM in use. Scan speed unchanged (qa_perf: 297 tiles 19.53 s against
  19.50 s). Not measured: the whole window, macOS.

- Portable build: 158 more unused Qt files left out (Qt Quick Shapes and Effects, StateMachine, XmlListModel, Sql,
  QuickTest, VectorImage, Qt.labs.* except folderlistmodel, QML debugger plugins). A full run of ``tools/qa_ui.py``
  (57 checks) loaded 27 of the 58 Qt libraries of the build; none of the removed ones. Linux build, measured: folder
  270 -> 264 MB, tar.xz 71.1 -> 69.7 MB; ``--selftest`` of both builds gives the same lines (its one FAIL, no
  librtlsdr in the sandbox, is the same in both). Windows and macOS: not measured; the spec filter names the Windows
  ``Qt6*.dll`` files and the macOS names are not checked, so on macOS the effect may be smaller.
  ``tests/test_portable_spec_unused_qt.py`` keeps the libraries the window loads and ``Qt.labs.folderlistmodel`` (the
  file dialog fallback imports it).

- The list of receivers (read in the window thread when the Receiver window opens, on "refresh" and at Start) has a
  time limit on every driver call (expert review ARCH-7): a dongle or driver that does not answer no longer freezes
  the window for good; the list stays as it was and the log says which dongle did not answer. The dongle is read in
  a helper thread and its entry is set in the window thread. The limit, 10 s, is a guess: the time of a real
  listing is not measured (`# TODO-HW`). Tests: `tests/test_ui_device_list_timeout.py`.

- Real gain step from the scan itself (expert review K-4), second stage: "Own gain per band" can now measure the
  step where two bands of different gain touch. Setting `sampling.band_gain_step_check` (config only, no switch in the
  window yet): `off` (default: nothing is read, scan and levels as before), `log` (at each such border one tile is
  read at both gains, twice; the measured step is logged next to the table step), `on` (the same, and when the
  measurement differs from the table by 2 dB or more the levels of the bands are corrected: the band whose gain is
  nearest to the scan gain keeps its table shift, the others follow along the chain of touching bands). Only
  signals count (bins 15 dB over the floor at both gains); two readings must agree within 1 dB, otherwise the border
  is "not measured" and the table is used. A failure while measuring never stops the scan. Cost: about 0.3 s per
  border. The 2 dB limit is a first guess, not measured on hardware (TODO-HW); on the simulator a real step 40 % under
  the table is found within 0.1 dB. The floor stitching of V23.2 is unchanged (it follows the corrected shift,
  so the displayed floor stays even). Tests: `tests/test_gain_plan_boundary_offsets.py`,
  `tests/test_scanner_band_gain_step_check.py`.
- Real gain step from the scan itself (expert review K-4), first stage: `gain_cal.overlap_step` takes one stretch
  read at two gains and gives the median level change of the bins that stand 15 dB over the floor in both readings
  (the rule of the calibration) and the number of bins used. The floor is never used: it does not follow the gain 1:1,
  so on the simulator it is 3-5 dB away from the real step while carriers are within 0.1 dB. NaN when a reading is
  clipped or fewer than 5 bins qualify. A pure function, not called by the scan yet: no level and no scan time change.
  `tools/experiment_gain_overlap.py` repeats the check on the simulator (no model of the tuner filter or of the real
  compression curve: a first answer only, recorded IQ or the dongle is still needed, TODO-HW).

- Colours of scans (UX-6): a scan that is not selected keeps its own colour, weaker (alpha 0.6 dark, 0.7 light), instead
  of one grey for all, so two of them can be told apart; the selected one stays the accent colour. The difference view
  (A minus B) is not made: the cursor plaque shows the levels of all scans and the markers show the delta (UX-2).
- One frame for every window (UX-8): `AppDialog.qml` (dimmed window behind it, one face and border, Esc closes); titles
  and labels of Scan settings in sentence case, the window name as "Hann".
- Scan profiles (UX-16): Fast, Standard, Precise in Scan settings set the sweeps per scan (10, 20, 40). Standard is the
  tested value, Precise the value of V23.0; Fast (10) was not measured on a dongle (TODO-HW). The 8 pt labels of the
  number fields are 9 pt now.
- Buttons that read as text (UX-15): Suggest gain, Check the frequency scale and Reset to tested values have the edge
  and fill of the other buttons.
- Scan card (UX-14): no separate colour dot; the box with the tick is in the colour of the curve (filled = shown).
- Empty plot (UX-12): before the first scan the axes show the planned range (Start - End of the toolbar, level
  -110...-40 dBFS/Hz) instead of a bare grid; the first scan replaces them.
- Scroll line (UX-10): the line that moves the view under the plot is shown only when the view is zoomed.
- Names for screen readers (UX-13): the remove cross in Bands, the gain box and the plot have an Accessible.name.
- Scan settings (UX-8, part): the resolution is told in kHz ("Resolution: 25 kHz"), not "0.025 MHz".
- Colour-blind-safe rule colours (UX-5): the six colours of the country rules were changed so that every pair stays
  apart for normal sight and for protan, deutan and tritan (CIEDE2000 >= 12 and >= 9; test `tests/colour_science.py`).
  A segment too narrow for its name shows one mark (tick, R, A, L, !, cross). Free stays green, not allowed stays red.
- Text size (UX-7): View > Text size (Normal, Large, Larger = 1.0, 1.15, 1.3), used after the next start; no text is
  smaller than 9 pt now (was 8 pt in 11 places). A Night theme is not planned. Texts in ru/pl/uk/be are not checked
  by native speakers.
- Control borders (UX-9): buttons, zoom pills and number fields have a border of their own (`Theme.controlBorder`,
  at least 3:1 against every background).

- Free ranges are easy to see (expert review UX-3): the green bands are twice as strong (0.12 -> 0.24), a solid track
  of 6 px runs along the foot of the plot above the strip of the country rules, the threshold has its own colour
  (teal, `Theme.threshold`) instead of one more green, and Ctrl+F shows the free ranges and hides them again.
- Legend of marks (UX-4): View > Legend of marks (off by default) lists the colours of the marks that are switched
  on: lost sensitivity, not measurable, image, dongle product, hidden spur, kept carrier, free range, threshold, own
  frequency. Texts in Russian, Polish, Ukrainian and Belarusian are not checked by native speakers.
- Peak per tile on the screen (expert review DSP-2): the cursor plaque adds a line "peak in one tile -70.0 dBFS/Hz
  (+3.0 dB)" when one tile read the point 3 dB or more above the average of the tiles. No second line is drawn on the
  chart (a second trace cost 0.6-0.9 s a redraw at 200 %, V23.4); the scan and the files are not changed. Texts in
  Russian, Polish, Ukrainian and Belarusian are not checked by native speakers.

- Markers and the peak table (expert review UX-2): `M` puts a marker (M1..M4, the fifth takes the place of the oldest)
  at the point under the cursor, the box in the plot's corner lists them and the delta of the last two (MHz and dB);
  View > Clear markers (Shift+M). `N` / Shift+N move the cursor to the next / previous peak, the arrows by a pixel
  (Shift: ten), all while the mouse is over the plot. The cursor plaque adds "N dB over the floor" and the level of
  every other visible scan at that frequency. View > Peak table (P): the ten strongest peaks (3 dB over the median,
  one peak per 0.2 MHz), a click on a row puts a marker, "Copy as CSV" copies it (`;` between the columns). Scan and
  files are not changed. Texts in Russian, Polish, Ukrainian and Belarusian are not checked by native speakers.
- One program icon everywhere, the antenna, brighter (owner decision 21.12): lighter blue tile, bolder rings, white mast,
  amber tip; separate bolder drawing for 16-48 px. The window, the portable `.exe`, the shortcut and the macOS app
  (`AppIcon.icns`) use it; the "bars" icon is gone (it was read as a rude gesture). Sources: `tools/portable/icons/antenna.svg`.
- A shortcut with the program icon on Windows: `wwb_scanner-ui --make-shortcut` (`--console` keeps a console window)
  makes "WWB Scanner" on the desktop and in the Start menu with the icon of the window. The `.exe` that pip makes
  in `Scripts` keeps the icon of Python. Not run on Windows: the PowerShell text is checked by tests only.

- `tools/qa_v236_pc_airspy.py`: the same two measurements for the Airspy Mini (profile `airspy_mini`, 6 MS/s, terminator):
  `dsp5` compares scans with Start shifted by 100 kHz (240-260 and 105-120 MHz); `dsp11` repeats a 470-490 MHz scan every 3 minutes from
  a cold start and reports the drift of the floor and of the own line at 480 MHz. The frequency offset of the line is not measured
  (no narrow-window probe for the Airspy, `TODO-HW`). Nothing in the program changes. Checked on the stand-in of libairspy
  (`--simulate`). Measured 22.12.2026 on an Airspy Mini with a terminator: `dsp5` 105-120 MHz no difference, 240-260 MHz one
  4-point region at 249.675-249.750 MHz (-2 dB, cause unknown); `dsp11` 45 min from a cold start: floor within 0.23 dB, line within
  0.4 dB, no drift, no warm-up needed. Tests: `tests/test_tools_qa_v236_pc_airspy.py`.
  `dsp5` now also saves every scan as `scan_<name>.csv` (MHz;dBFS/Hz) and prints A, repeat of A and B point by point in each
  difference region (to find out what the 4 points at 249.7 MHz were).
- Measurements for the PC, `tools/qa_v236_pc.py` (expert review DSP-5 and DSP-11, TODO-HW, not run on a dongle):
  `dsp5` scans 240-260 and 105-120 MHz on the terminator with Start shifted by 100 kHz and names the ranges where the
  floor differs more than the noise between two repeats (the V4 driver switching its input or notch filters inside a
  tile); `dsp11` repeats a terminator scan and a narrow-window look at 489.6 MHz every 3 minutes from a cold start and
  reports the drift of the floor (dB) and of the spur (Hz, ppm). Nothing in the program changes.

## V23.5 (20.12.2026, not released on its own, part of V23.6)

- A second row of the scan, "peak per tile" (expert review DSP-2): tiles that cover one frequency are averaged, so a
  signal seen by one of two tiles reads 3 dB lower; the highest single reading of every point is kept and saved with the
  scan (history, .npz). The scan, the exports to WWB / WSM and the screen are not changed. The log names the points
  where one tile read 6 dB or more above the average. Nothing shows the row in the window yet.
- Hidden spurs in the export files (expert review DSP-1): the clean scan hides the dongle's own spurs, lines and comb
  on the screen AND in the files for WWB / WSM (decision of the owner, 20.12.2026: otherwise the calibration of the
  dongle loses its point). Behind the switch `export_spurs_raw` (processing config, default OFF) the files can carry
  the levels the screen hides (ripple and floor shape still corrected, a level is never lowered): a muted
  microphone exactly on a spur frequency would otherwise show as free. Tools for telling a spur from a transmitter:
  `tools/spur_probe.py` (see below).
- Warning about little headroom (expert review DSP-9): until now only clipping of the output samples counted as
  overload. Every tile now also records its RMS in dBFS and the share of samples above 70 % of full scale; tiles
  with 1 % or more of such samples (and no clipping, no re-reading with less gain) are named in the last line
  of the scan and in the log ("N tile(s) with little headroom"). Only a note: no level changes. The 1 % limit is
  a first guess, not measured on hardware (TODO-HW).
- Hint for sample rates off the 25 kHz grid (expert review DSP-3): at 2.56, 2.048 or 2.88 MS/s the bins of a tile are
  25.098, 24.98 or 25.04 kHz wide, so neighbouring tiles do not line up bin for bin. The scan settings now say so
  and name the nearest rate with exact 25 kHz bins (2.55, 2.05, 2.875 MS/s). Only a warning: the scan and the
  merging of tiles are not changed (merging by bin index is left for later).
- The cut around the DC spike of a tile follows the window (expert review DSP-4): it was always 30 kHz, but a window
  with a wider main lobe or wider bins spreads the spike over more bins (bumps at the tile centres). It is now
  0.8 x bin x (half main lobe in bins - 0.5), never below 30 kHz: hann at 25 kHz bins stays exactly 30 kHz (no
  change for the factory settings), blackmanharris 70 kHz, flattop 90 kHz, 50 kHz bins 60 kHz. A cut set by hand
  (`tile_center_gap_hz`) is used as it is. The level of the DC spike of the V4 is not measured (TODO-HW).
- The first tile is centred on the 25 kHz grid (expert review DSP-6): the points of a scan lie at the tile centre
  plus whole bins, and the first centre was the typed Start. At Start 470.010 every point sat 10 kHz off the grid of
  WWB (about -1 dB for a narrow carrier on the grid, up to -1.4 dB between two hann bins). When the bins are 25 kHz
  wide the first centre is moved down to the grid; a Start on the grid (470.000) changes nothing, other bin widths
  are left alone.
- Measurement for the PC, `tools/spur_probe.py` (expert review DSP-1 B, TODO-HW, not run on a dongle): reads a narrow
  window (293 Hz bins) at given frequencies and prints how many Hz the highest peak stands from the nominal
  frequency and how far it is above the noise. A spur of the dongle stands exactly on k x 14.4 MHz on the
  receiver's own scale, a transmitter is shifted by the crystal error. Nothing in the scan uses it yet.
- `tools/qa_v235_pc.py` (TODO-HW partly confirmed on the owner's PC, 21.12.2026): one-run check of V23.5 on a PC with a
  dongle, terminator first, then antenna, no transmitters needed: 25 kHz grid and floor for Start 470.000 / 470.010,
  `spur_probe` twice, antenna scan 400-700 MHz exported to WWB csv, WSM csv, sdb2, sdb3 and read back. Writes a report
  folder next to the script; changes nothing in the program or its data. `--simulate` runs it without a dongle.

## V23.4 (18.12.2026, not released on its own, part of the release V23.3)

- Removed: the comparison trace B (second of the other scans, violet and dashed). All scans that are not selected are
  slate and solid; a colour can still be chosen for each scan. The dashed line cost 0.6-0.9 s a redraw at 200 %.
- The cursor lines are two rectangles, not a canvas painted on the CPU at every mouse move.
- The live curve is redrawn less often when one redraw is expensive (the pause is four times the cost, 0.1-1 s).
- `--graphics=d3d11|opengl|software|warp` (or `WWB_GRAPHICS`) chooses the graphics back end; nothing changes without it.
- The console lines of the core (dongle model, repeats, export) are in `logs/wwb_scanner.log` with the time.
- Calibration files are flushed to the disk and renamed with retries (Windows security programs hold a file for a moment).
- Only one copy of the program runs; a second one says so in the log and ends (lock file `wwb_scanner.lock` in the data
  folder, a lock of a dead process is taken over).
- Opening a session is all or nothing: a failure on the second scan leaves nothing of the session in the history.
- CSV with a tab between the columns or with quotes round the numbers is read.
- Export to .sdb2 / .sdb writes the long lists as text: the same bytes, about twice as fast.
- The log says which folder the dongle library is taken from.
- Tests: `tools/check.py --full` runs the window checks too (`--no-ui` leaves them out); the CI prints the skipped
  tests and the slowest ones, stops a hung test with a stack and runs the window checks after a red pytest; the test of
  a stopped scan no longer races the scan; a test checks that the manifest is the tree.

## V23.3 (17.12.2026, published 18.12.2026)

Everything since V23.2.1: the window after the Stitch mockups, shorter freezes, the fixes of 14.-17.12 (the
"Unreleased" parts below), and the checks before this release:

- Fix: **the export window fell apart in Russian, Ukrainian, Belarusian and Polish**: the cards of the formats lay on
  one another and left the window. The width of a card followed its content and the content followed the card.
- Fix: the window could freeze for ever when its language had no texts of Qt's own (Belarusian; every language in the
  portable builds): Qt asks for translations from its loader thread, and the translator was Python code. Qt reads the
  translations itself now. Seen in the tests; with a real click on Start it did not show.
- Fix: the buttons of dialogs (OK, Cancel, Close, Yes) speak the language of the window, also in Belarusian, in the
  portable builds and after a change of the language. dB and MHz too (the receiver chip, the axis, the cursor).
- Window: the day and time of a scan stay readable in the narrow list; the zoom buttons let the peaks behind them show;
  the label of a rule and the number of a TV channel stand in the visible part; the threshold text, the key hints and the
  first-scan card are not cut; the selected system in Bands is readable in the light theme; a scan from 0.5 MHz is not
  called "1-"; a second click on the chosen language or number of passes does not take its mark off.
- Damaged files: one impossible frequency made the plot run to 1e14 MHz (in a CSV it changed the unit of all others);
  a damaged session, .npz or an unknown XML encoding gave a raw error. All say "the file is damaged" now.
- **macOS:** the menu stays inside the window (in the menu bar of macOS the receiver chip would not be there); no idle
  sleep during a scan; the app says that it needs macOS 14.4 (it said 11 and would have crashed); the one-command install
  needs macOS 12; key hints with Cmd.
- **Builds:** a job for which GitHub has no free Mac is started again by itself (retry-macos.yml; V23.2 has no .dmg for
  Apple silicon because of that); the files of a published release can be built again by hand (Run workflow with its
  tag); the tests were red since 15.12 because of an old check (U39) and a test that depended on the speed of the
  computer.
- The list of free ranges names the rules of the country and kHz in the language of the window.
- Manuals in five languages brought up to this version: portable version and Mac first, the new window, Airspy Mini.
- **Poland (bands):** the table follows the regulation of 12.11.2026 (Dz.U. 2026 poz. 1500, in force 17.11.2026, annex 15)
  and Decision (EU) 2025/105: 29.7-47 MHz is added, 174-216 and 821.5-832 MHz are "Licence-free" (no radio licence),
  821.5-823 MHz is no longer taken for the guard band of the mobile networks; 1350-1400 and 1518-1525 MHz stay
  "Not allowed" (they are not in the annex). The power limits are not in the act and are marked "not re-checked".
  Other countries were not checked again.
- Fix: the hatching of regulation, "lost sensitivity" and "not measurable" bands was painted over the whole width of a
  band, up to 585 000 px when the axis started at 0-1 MHz (the pause before the first scan drew). Only the visible part
  is made now.
- Fix: the plate at the cursor shows the level of the scan chosen now, not the one chosen before, until the mouse moves.
- Fix: "Opened <file>" is translated; the notes of a file (warnings) in front of it too.
- Fix: a scan thread that failed with an error now ends the scan in the window (it stayed "running").
- A crash inside a driver or Qt leaves the stacks of the threads in `logs/crash.txt`; after a run that did not end
  normally the next start says so in the log. Errors that Python could not raise (destructors, callbacks) are logged.
- The render probe (Python code in the render thread) is off unless `WWB_RENDER_PROBE=1`; the graphics API is logged
  from the window thread.
- The portable builds keep the texts of Qt in Russian, Polish and Ukrainian (`qtbase_*.qm`, about 0.5 MB).
- Faster max-hold thinning of a long scan (`decimate_max`: about 12 ms less on a plot update).
- Tests: the XXE test of the importers could not fail (it swallowed every error); retry-macos.yml starts again only the
  jobs that got no Mac, not every failed job.

## Unreleased (Airspy own lines, 17.12.2026)
- "Hide dongle's own spurs": a line at a multiple of 6 MHz is hidden up to the higher level of the last two calibrations plus 6 dB (before: the last calibration plus 4 dB; other lines still so). Such a line read 5 dB apart in two calibrations and stayed in the scans. A transmitter exactly there and under that level is hidden with the line.
- Lines off that grid in 791-821 and 925-960 MHz are no longer taken for own lines: a calibration without antenna had learned base stations, and they were hidden.
- Nothing to recalibrate; the calibration files are not changed.

## Unreleased (Airspy own lines beside a signal, 17.12.2026)
- A narrow own line at a multiple of 6 MHz is remembered, compared and hidden by its own three points. Before, a signal close to it (GSM on 959.8 MHz beside 960.0) was remembered as part of the line: the line stayed in the scan when the signal grew, and the signal was hidden with the line when it did not. Calibrations made before are cut when they are read; a line that was not remembered at all comes with the next calibration.

## Unreleased (status line, 17.12.2026)
- The pauses of the window found by the stall watch ("GUI thread did not answer ...") are written to the log only; they no longer replace the messages in the status line. Errors of the watch still show.

## Unreleased (fix, overloaded bands are not free ranges, 16.12.2026)
- Free ranges and "your frequencies": a band where the receiver clipped (`overload_bands`) counts as not reliable, like an unmeasurable band. The levels are still kept as measured; a level under the threshold there no longer makes the range free.

## Unreleased (window after the Stitch mockups, stage 10; overload in the verdict, 16.12.2026)

- The name and the version are no longer repeated in the menu bar (the title bar has them).
- Tool bar: Export, Max hold (a list), Start last. The threshold stands in the row of the verdict where there is
  room. The zoom buttons stand under the strip of the TV channels. In every dialog Cancel is left of the action.
- While a scan runs: progress as a line over the plot, the fields of the range are off, the scan that is taken is
  marked in the list. The legend of the curves and the count of scans are in the Scans column.
- Receiver and Scan settings: one window of 920 x 650, scan settings in two columns, the calibrations in a block
  of their own, "Reset to tested values" in the footer, rate and gain side by side.
- Before the first scan: a card with Start and Bands on the empty plot.
- Bands: the chosen blocks as cards, a warning on a block the country does not allow, the plan as tall as its text.
- Export: the button names the format it will write.
- Fix: a scan of a receiver without a second reading (Airspy Mini) with overloaded tiles got the verdict "Scan
  done, no remarks"; the tiles were named in the status line only. They are kept with the scan now (also in the
  history and over the passes of Max hold) and shown as an Overload remark. Scans saved before this have no mark.
  Tested on the simulator, not on an Airspy. The RTL-SDR is not touched.

## Unreleased (fix, shorter freezes at the start and the end of a scan, 16.12.2026)
- Curves are drawn with flat line ends (`Qt.FlatCap`): cheaper to stroke, the same on a 1-2 px line.
- Both ends of an axis move in one change (`QValueAxis.setRange`): one rebuild of the curves instead of two per axis.
- The chart keeps its place and size when the progress bar and the verdict bar appear (a band of 72 px is reserved above it): no resize, no rebuild of every curve.
- Lab (the real window, scale x2, software rendering, simulator): pauses at the start and the end of a scan 1.2-1.4 s -> 0.55-0.8 s. Not measured on a PC with a real display.

## Unreleased (fix, freezes while scanning, points per curve follow the chart width, 16.12.2026)

- QtCharts strokes every curve on the CPU with antialiasing, and a frame took as long as the curves are long:
  the owner's 4K screen at 200 % with three or four curves of 15 000 points gave pauses of 1.1-1.3 s about
  every 1.2 s from the third scan on (py-spy: 57 % of the GUI thread in the chart's own rendering). A curve now
  has about one point per logical pixel of the plot (at least 800); the strongest point of each group is drawn,
  so a peak stays, and a hole of the scan is still a hole. Zoomed in, every point of the shown range is drawn
  again. Antialiasing stays on. Only what is drawn: the scan data, the history and the exports keep every point.
  Bench (chart_bench_big, 1920 x 1080 at scale 2, three curves, software rendering in the sandbox, not the
  owner's PC): median frame 952 ms with 15 000 points, 268 ms with 1 700.
- tools/qa_ui.py U7 expected 15 001 points on the chart (the old limit); it now expects about the plot width.

## Unreleased (fix, freezes while scanning, small axis changes, 16.12.2026)

- A scan moved the ends of the level axis by hundredths of a dB with every tile (simulator: about two axis
  changes per tile) and each change made QtCharts rebuild every curve. A change below 0.5 % of the span (a few
  pixels, less than the headroom above and below the data) now leaves the axis where it is; the comparison is
  with the axis itself, so the lag never adds up. Only the view. Not yet measured on the owner's PC.

## Unreleased (fix, minimum window size, 16.12.2026)

- The window can not be made smaller than 960 x 600 (video of 16.12: dragged small, the texts overlapped and
  parts of the toolbar and the graph were hidden wrongly). A new window opens at 1100 x 680; a small place
  stored by an earlier version comes back at the minimum (never beyond the screen).

## Unreleased (fix, freezes while scanning, axis ranges, 16.12.2026)

- py-spy of the GUI thread during a scan: 26 % of its time went to rebuilding the outline of every curve
  after axis range changes. One new set of data extents changed the axes up to eight times (min and max of both
  axes, twice over). The extents now arrive together and an axis value is set only when it differs. Only the
  view; no level, no point and no export changes. Not yet measured on the owner's PC.

## Unreleased (fix, white window, second part, 16.12.2026)

- The window no longer stays white over the whole screen for about 1.2 s before the first frame (video of
  15.12 on Windows): it starts transparent and the first drawn frame makes it opaque (a timer after 3 s is a
  safety net). Only on the real Windows window; other platforms have no window opacity.
- Qt no longer warns "Conflicting properties 'visible' and 'visibility'" at the start: ``visible`` is not set
  in main.qml any more (the window is hidden until it is shown anyway).

## Unreleased (fix, white window at the start, 15.12.2026)

- No white 800x600 window in the top left corner at the start. The window used to be shown at once
  (`visible: true`) and restored its saved place and state about a second later. It is now shown after the
  place and the state are set, so a window closed maximized appears maximized. The first start of the
  program has no wait for the window, only the time Qt needs to load it.

## Unreleased (fix, freeze at the first scan, 15.12.2026)

- The window no longer freezes for 30-40 s at the first scan after the start (owner's PC, Windows,
  Direct3D 11, Airspy Mini). Cause: the hatching of V23.2 (unread part of the scan, loss bands, overload
  marks) was drawn with a QML Canvas that stroked the whole area on the CPU; py-spy showed the GUI thread in
  `QPainter::strokePath`, and a build with a flat fill instead of the hatching had no pause. The hatching is
  now drawn by `HatchPaint` (`hatch_item.py`): one small tile of lines, repeated. The lines are antialiased,
  so they look a little softer than before. The data and the exports are not touched.

## Unreleased (diagnostics 2, 14.12.2026)

- The log gets the graphics API of the window (Direct3D, OpenGL, software) and a line for every frame phase
  (synchronisation, rendering, swap) that takes longer than 0.3 s. Reason: the first scan after the start
  freezes the window for 7-35 s on the owner's PC, and the stack ends inside Qt. Nothing else changes.

## Unreleased (fix, window state, 14.12.2026)

- A window closed maximized opens maximized again. The saved state was right (`maximized=true`), but
  `main.run()` called `win.show()` after the window had restored it, and that put the window back to the
  ordinary state, so it always opened small. `show_window()` now shows the window only if it is not shown yet.

## Unreleased (diagnostics, 14.12.2026)

- The window writes a warning to the log when its GUI thread does not answer for more than 0.5 s, with the
  line it is stuck in (`wwb_scanner.ui.stall`), and a line when it answers again. Reason: on the owner's
  PC (Airspy Mini, Windows) the window did not redraw for a while during the first scan; the simulator
  shows no such pause, so the place has to be found on the PC. Nothing else changes.

## Unreleased (fix, 14.12.2026)

- The reading of the cursor over the plot (the highest point near the mouse) did not work since V23.2:
  `SpectrumGraph.qml` and `LiveSpectrumGraph.qml` did not pass `get_peak_near` on, so every mouse move over
  the plot raised a TypeError that went to the log (3800 lines in the log of the owner of 11-14.12) and the
  crosshair showed no value. Found in the log of the owner. Not checked on the PC; whether it was the reason
  of the slow window during the first scan is not known.

## Unreleased (Stitch mockups, stage 9, 14.12.2026)

Sizes of the main screen, measured in the mockup (`wwb_scanner_1`) with the browser, 1600 x 1280. The owner
decided that the mockup wins over the 8 px grid. **Not checked** on the PC, macOS, Windows scaling or with a
screen reader; the dialogs are not compared yet (the next stages).

- Top bar 35 px (was 43): the name 14 px bold, the version in JetBrains Mono, menu buttons 24 high with a
  gap of 4; the receiver chip 26 high on the "container" surface with 4 px corners, its text in JetBrains Mono.
- Tool bar 53 px: controls 26 px high (was 32), Start / Stop 116 x 36 (was 136 x 40), a gap of 4 (was 8), the
  edge 12 (was 16); the widths of the buttons follow their text, no rounding to 8 px.
- Status bar 25 px (was 40) and one line; a longer message is cut and stays whole in the tip and in the
  report. Before it had two lines.
- The frame of the plot reaches 12 px above the status bar and holds the scroll line.
- Tests of the grid are changed to these values (listed in the report of the stage).

## Unreleased (Stitch mockups, stage 8, 13.12.2026)

Look of the tool bar and the scan cards only. **Not checked** on the PC, macOS, Windows scaling or with a screen reader.

- Tool bar on the "low" surface with a line under it; its buttons are on the "high" surface with the quiet
  line and 6 px corners; a switch that is on is the secondary container with the accent line.
- Scan cards: 8 px corners, the selected one on the "high" surface with the accent line, the others on the
  "container" surface with the quiet line; 4 px between cards.
- Kept from before (differs from the mockups): the gap between the tool buttons is 8 px (mockup 4 px) and
  the buttons are 32 px high (mockup about 26 px), for the 8 px grid of the window and the size of the target.

## Unreleased (Stitch mockups, stage 7, 13.12.2026)

Layout of the window only. **Not checked** on the PC, macOS, Windows scaling or with a screen reader.

- Top bar as in the mockups: the name and version, the menu, and the receiver chip at the right edge (the chip
  left the status bar); a line under the bar. The status bar has a line above it and the keys that work on the
  right (F5, Ctrl +/-, Ctrl+0).
- The buttons of the view (left, right, zoom in, out, Reset) are a pill in the top right corner of the plot;
  only the thin line that moves the view stays under the plot. The plot gets the height of the old button row.
- The Scans column is 304 px wide (256 px in a window narrower than 1200 px) on the card surface, with a line on
  its left edge, from the tool bar to the status bar; the scan bar, the verdict and the threshold row stand beside it.
- The plot has a card frame (1 px line, 8 px corners).
- Changed expectations of existing tests: `test_layout_grid.py` (the buttons are in the pill, five
  ToolButtons of 32 px, the Scans column), `test_window_audit_v232.py` (the screen-reader names are checked in
  `ZoomPill.qml`).

## Unreleased (Stitch mockups, stage 6, 13.12.2026)

Window colours only. **Not checked** on the PC, macOS, Windows scaling or with a screen reader.

- Only the dark and the light window theme remain. The "Graph" list of the Theme window (Studio and the
  eight Qt chart themes) is removed; the plot always follows the window.
- Both themes use the surfaces of the design system: light shell `#f5faff` (was `#eff4f9`), cards `#eff4f9`
  (were white), dark borders `#3e484f` (were `#252b2e`), dark secondary text `#bdc8d1`.
- Removed 10 translation strings of the chart-theme list.
- **Fixed a crash:** switching the window to the light theme ended the program with a segmentation fault
  (since V23.1.1 + the manuals: the manual window read `palette.window` in a binding). The manual window now takes
  the dark/light flag from the window. A test switches the theme in a real window and back.

## Unreleased (Stitch mockups, stage 5, 13.12.2026)

Display only; no change of scanning, levels or files. **Not checked** on the PC, with WWB or WSM, macOS,
Windows scaling or with a screen reader.

- The threshold of Bands > Free ranges stays on the graph after the window is closed: a green line with its
  level on the left and a row above the graph "Threshold -90 dBFS/Hz · free: N MHz". Edit opens the window
  again, the cross takes the threshold off. While a scan runs the free width is not shown.
- The crosshair plaque shows the TV channel of the frequency (8 MHz channels from 470 MHz in the EU plan,
  6 MHz in the US plan, nothing when the grid is off).
- Changed expectation of an existing test: `test_window_scan_aids.py` no longer expects the threshold line to
  vanish when the window is closed (it expects it to stay until `hideThreshold()`).

## Unreleased (Stitch mockups, stage 4, 13.12.2026)

Colours and type of the window only; no change of scanning, levels, files or the colours of the country rules
(bands.py). **Not checked** on the PC, with WWB or WSM, macOS, Windows scaling, the light theme on a real
screen, or with a screen reader.

- The window uses the colours of the design system of the mockups ("RF Spectrum Precision"): window `#0f1418`,
  plot `#0a0f12`, cards `#171c20`, text `#dee3e8`, the selected scan and the accent `#38bdf8` (light theme
  `#00668a`), amber `#f59e0b` for warnings, Start `#2563eb`, Stop `#dc2626`. The tokens are in `Theme.qml`.
- Other scans: the first is slate (`#64748b`), the second is violet and dashed (`#a78bfa`, comparison trace B),
  so two scans next to the selected one can be told apart by more than a shade of grey.
- The numbers on the axes use the monospaced font, as in the mockups.
- The light theme took the blue-grey surfaces of the design system; its green is a little darker (4.5:1 on the
  window).
- Existing tests that held the old colours were changed to the new ones (listed in the work log): the colour of the
  selected and other traces, the amber of the status line, the contrast checks of the dark theme and the panel
  colours of the outline check.
- Not taken over: glow and the filled area under the trace (every redraw of a 24 000-point trace would cost more),
  the three-colour strip of the rules (the program shows seven statuses of the country rules), the bundled fonts.

## Unreleased (Stitch mockups, stage 3, 13.12.2026)

Window only; no change of scanning, levels or files. **Not checked** on the PC, with WWB or WSM, macOS,
Windows scaling, the light theme or with a screen reader.

- A scan that did not measure the whole range (stopped, or lost the receiver) now shows what it did not
  measure on the graph: the same neutral hatch a running scan shows for the part it has not read yet, with a
  grey line where the measured part ends. It is not red: red is for "Not allowed" by the rules of the country.
  The points are not changed and nothing is filled in; the card "Not measured" still says to treat these
  parts as occupied.
- The line above the graph tells how much of the asked range was measured ("6% of the range measured"). The
  number comes from the points and the asked ranges only; for a file without its asked ranges it is not shown,
  and a scan with holes never reads 100 %.
- A stopped scan was already kept in the list and the history, so the mockup's "not saved, repeat would lose
  it" case does not exist in the program; nothing was added for it.

## Unreleased (Stitch mockups, stage 2, 13.12.2026)

Window only; no change of scanning or levels. **Not checked** on the PC, with WWB or WSM, macOS, Windows scaling,
the light theme or with a screen reader.

- **Fix: the export to Sennheiser WSM from the window wrote no file** (also in the published V23.2). The wrapper of
  the graph did not pass `wsmGapSummary` on, QML failed with a TypeError and nothing told the user. Export to the
  WWB formats was not affected. Found in the simulator; not checked with a real WSM.
- Export: a window before the file dialog with the formats as cards (the recommended `.sdb3` marked, the raw data
  apart) and what the scan is (range, step, points). The file dialog then holds the chosen format only. The last
  format is remembered. Not taken over from the mockups: "only what the country allows" and "without hidden
  spurs" (the export has no such options; they would change the data of the file) and a file size (not known).
- Errors: one banner above the graph instead of a modal window; for a receiver problem the buttons are "Device
  settings" and "Look for the receiver again", for a file that was not written "Export again...". The modal window
  stays for a refused action (a session cannot be saved while a scan runs).

## Unreleased (Stitch mockups, stage 1, 13.12.2026)

Window only; no change of scanning, levels or export files. **Not checked** on the PC, macOS, Windows scaling
or with a screen reader.

- Status bar: a receiver chip with the name, the sample rate and the gain in the unit of that receiver (an index
  for the Airspy, dB for the RTL-SDR). A click opens the device settings. The mockups' "+45 dB" for index 21 is not
  taken over: an index is not a dB value.
- "To check": a count beside the heading; the card "Overload" has a button "Gain settings".

## Unreleased (design audit, 09.12.2026)

Window only; no change of scanning, levels or export files. **Not checked** on the PC, macOS, Windows scaling,
the light theme or with a screen reader.

- Graph: the level axis leaves room for the TV channel numbers and the rule strip, so they no longer cover the
  floor or the tops of the peaks. "MHz" is the title of the frequency axis (twice as many labels, none cut off).
  A hidden spur is a tick; its name shows beside the cursor. The cursor reads the highest point within 3 px
  (with **Alt**: the nearest point). An empty window says what to do.
- Contrast: rule badges, outlines of check boxes and "i", the handle of the view line, field hints, the
  resolution note in Scan settings.
- Top bar: buttons have edges; in a narrow window what does not fit is in a **...** menu.
- Scan settings: check boxes in three groups instead of switches; both setting windows are modal, OK is filled.
- Export file window has its own title; the legend of Bands is translated. Names for screen readers on the
  buttons with a symbol only.

## V23.2.1 (13.12.2026)

- Fix: **export to Sennheiser WSM from the window wrote no file** (V23.2). The export window asks the scan
  for the gaps it will write before it saves; the two objects that stand between the window and the scan
  (`SpectrumGraph.qml`, `LiveSpectrumGraph.qml`) did not pass that question on, QML raised a TypeError, the
  program caught it and wrote only to the console: no file and no message. The export to WWB (.sdb, .sdb2,
  .sdb3, CSV) was not affected. `LiveSpectrumGraph.qml` also lacked `freeExportName`. Found 13.12.2026 while
  working on the export window. Test: `tests/test_window_wsm_export_wrapper.py`. **Not checked** with a real
  Sennheiser WSM (the file is made as before and checked by the tests), nor on the PC.
- Nothing else changed: scanning, levels and the other export formats are as in V23.2.

## V23.2 (08.12.2026)

- Fix: a receiver plugged in or swapped while the program runs is found without a restart. The
  list is read again when **Receiver** or its list is opened and at **Start** (before: only at
  program start, and at Start when there was no receiver at all). If the chosen receiver was
  pulled out and another one is connected, that one is chosen and the status line says so.
  Nothing is read during a scan. **Not checked** with the receivers on the PC.

- Window place. A window closed MAXIMIZED came back as an ordinary window the size of the screen, 8 px above it
  (y = -8): the top of the Windows title bar was cut off and its text and icon sat too high. Now the ordinary
  place and the maximized state are stored apart (the place never while maximized), and a stored place is pulled
  back into the screen. The old stored place is not read; the first start after the update opens 800 x 600.
- Window, view line (owner's remarks of 08.12.2026, evening): the line that moves the view is as wide as the plot
  and the arrow, + / - and Reset buttons stand under it on the plot edges (left arrow on the left edge, Reset on the
  right edge), 32 px high; "not measured yet" is gone from the hatched part (the hatching says it); the legend
  "selected scan / other scans" shows again with two scans or more (it hid itself); **View > Layout grid** is
  removed from the menu, the grid stays on Ctrl+Shift+G.
- Window, spacing polish (owner's remarks of 08.12.2026): frequency digits and the "Start Freq" / "End Freq"
  placeholder are centred in the fields; Preset text starts 8 px from the edge like the other fields; the
  legend "selected scan / other scans" starts on the left edge of the Scans cards; the verdict bar is
  32 px high with 16 px edges; the right panel keeps 16 px at the bottom; the first-steps card is hidden.
- Window, layout grid. Sizes and gaps of the top bar and the graph row stand on an 8 px grid
  (4 px inside a control; Material 8/4 dp, Fluent 4 px units, Azure DevOps 4 px): controls are 32
  high (they were 23, 24, 27 and 32), Start / Stop 40, gaps 8, edges 16, widths of text buttons
  rounded up to a multiple of 8; Start / End fields and buttons stand on one line, with the labels
  above. The tokens are in `Theme.qml` (`half`, `unit`, `gap`, `margin`, `ctl`, `ctlLarge`, `bar`).
  **View > Layout grid** (Ctrl+Shift+G) draws the 8 px grid over the window (off by default, not
  stored). Not yet on the grid: the right panel, the status row, the footer and the dialogs.
  Owner's remarks of 08.12.2026: **Country rules** and **Hidden spurs** moved from above the graph
  to the top bar, next to Bands (they go first when the window is narrow); the Start / End fields
  show "MHz" inside, and their labels have a gap to the field; the menu words, the fields, the
  graph row and the "i" in the footer start on the same 16 px line. The scan bar is as long as the
  plot (lowest to highest frequency) and does not change with the text, which stands right of it.
  **Hot keys**: F5 start / stop, Ctrl+B Bands, Ctrl+D Receiver, Ctrl+, Scan settings, Ctrl+E
  export, Ctrl+I import, Ctrl+S / Ctrl+O session, Ctrl+1 country rules, Ctrl+2 hidden spurs,
  Ctrl+= / Ctrl+- zoom, Ctrl+Left / Right scroll, Ctrl+0 reset the view, Ctrl+Shift+G grid, F1 help.

- Window, UX research of 07-08.12.2026. **Export** of a scan with remarks, gaps or older than a day
  first shows them and asks "Export anyway / Back to the scan"; the "scan not finished" question has
  buttons that say what they do; **Ctrl+E** exports. **Start / Stop** keep their colour in every
  style (white text at least 4.5:1; Fusion had lightened it to 2.1-3.4:1) and Export is set apart
  from Start. Graph labels are 9 pt, with a halo and darker colours on the light theme; the rule
  strip picks dark or white text by the colour under it; the crosshair uses the accent colour and
  goes with the mouse. **Free ranges** are painted on the graph as green bands. The plan time in
  **Bands** counts the Max hold passes, and says what the "one range" time means; rule names and
  units of the Bands lines follow the language of the window. Max hold ends with a status line
  with the total time. The light theme has its own warning and error colours. `wwb_scanner-window`
  starts the window without a console (pip, Windows).

- Window, the rest of the redesign. **Bands**: "Scan these ranges" now starts the scan. A long scan
  report is behind **Full scan report** instead of being cut at two lines. Frequency, level and rule
  are shown beside the cursor. While a scan runs: a progress row and the unread part of the range
  hatched as "not measured yet". The TV channel grid follows the country (a grid stored earlier is
  matched once).
- Graph: switches **Country rules** and **Hidden spurs** above it, no rule shading over the plot,
  hatched forbidden and overload parts, hidden spurs as short ticks, drag to move a zoomed graph.
- The fonts Inter and JetBrains Mono (SIL OFL 1.1) travel with the program.
- Window: fixed in narrow windows Stop leaving the screen during a scan, the Polish scan settings
  being wider than the window, cut axis labels and menu dots; the gain on **Receiver** shows only
  where it does not push the toolbar buttons away (it did on Windows).
- Colours of the mockups, monospace numbers, preset save/delete in a menu, translated rule names,
  marks in the Bands list, the gain on **Receiver**, the scan time and "outdated" (older than 24 h)
  in the verdict.
- Window, redesign step 3. **Bands**: the systems on the left (with the number of chosen bands),
  the bands of one system in the middle, the chosen bands and the scan plan on the right. The
  filter searches all systems.
- Window: the **scan list** has a title, a bar of the scan's graph colour instead of the round
  button and the colour square, and **Colour** in the row menu next to Rename and Delete.
- Window: **Receiver** and **Scan settings** are two tabs of one window; OK keeps and Cancel drops
  the changes of both.
- The time left is counted from the first tile, not from the press of Start (a 14 s scan read
  "~1 min 13 s left"). The preset list shows a name only while the range is that preset. The mouse
  wheel zooms the graph around the frequency under the cursor. The export dialog suggests a file
  name; a name typed without extension no longer overwrites a file, it gets "-2", "-3".
- Fixed: a scan from 0.5 MHz could report an image "at 0.000 MHz" (the copy of a 28.8 MHz line,
  below the range of the dongle); the cards of the verdict list only places inside the scan (an image up to 0.15 MHz past it).
- Fix: the **hump of the floor below 2.2 MHz** (6-10 dB, 50 ohm terminator) is gone (decision of
  07.12.2026). The tile that holds the leak of the dongle's oscillator at 0 MHz clips on its own;
  it is no longer measured again with less gain and is named apart from the real overloads (no
  advice about the antenna; its data and marks stay). The **floor calibration** is taken with the
  same "Overload: re-measure with less gain" setting as the scans, before it was always without.
  **Take the floor calibrations again.** Not checked on the dongle.
- **Own gain per band**: the floor of a raised band is stitched to the floor of the scan gain
  (decision of 07.12.2026). The band is moved up by the difference of the two floor calibrations, so
  the floor stays even and the weak signals the extra gain shows stay visible; levels there read that
  much higher, on the graph and in exported files. Raw values keep the true levels. The card "To
  check" names the bands and the shift; without a floor calibration of the scan gain a band is not
  moved ("Floor step").
- **Own gain per band** is off by default again (decision of 07.12.2026): the floor of the bands it
  raises is lower, and the steps at their edges read as a fault. Settings saved by an earlier
  version get it switched off once (a status note says so); switching it on again stays.
- Fix: a scan of several ranges no longer drops what is below 24 MHz. With **Own gain per band** a
  scan of 0.5-1766 MHz started at 24 MHz.
- New: **Bands -> Free ranges**: a threshold line on the graph and the ranges below it (suggested
  10 dB above the quiet part of the scan), with your own frequencies checked. Never listed as free:
  gaps and points without data, bands that lost 10 dB of sensitivity or more or clipped, and parts
  the chosen country does not allow. Not an intermodulation calculation.
- New: **Bands -> My frequencies**: own transmitters as lines on the graph.
- New: **Max hold** in the window: 2-10 passes, the highest level of every point; every pass is kept
  with the scan. Stop ends all passes and keeps what was measured.
- New: **USA**: FCC rules for wireless microphones (47 CFR 15.236, Part 74) and the Shure bands
  sold there; choosing US switches the TV channel numbers to the US plan. A guide, not a legal
  document. Not checked with US hardware.
- Fix: marks (lost sensitivity, not measurable ...) of every pass are kept on a multi-pass scan,
  not only those of the first; an error in a later pass no longer drops the earlier ones from the
  history.
- Window, redesign step 1. One **Start / Stop** button. **Receiver, Scan settings, Export** on the
  toolbar of a wide window (also still in File). A click on the status line opens the **whole
  report** instead of erasing it. The selected scan is blue, the others grey (View > Highlight the
  selected scan; a colour you pick for a scan stays). Spurs and lines already hidden from the data
  are no longer marked (View > Marks of hidden spurs); lines kept in the data are marked as before.
- Fixed: with the selected scan hidden every line was grey; menu items with long translations were
  cut off; spur marks appeared during a scan and vanished at its end; the window opened from the
  status line is now called **Last message**, whatever the message is about.
- Window, redesign step 2. Above the graph a **verdict** of the selected scan (parts not
  measured / things to check / nothing to check) with its age; beside the graph a **card** for each
  thing to check, with **Show on graph** or **Scan settings**. A scan opened from a file is never
  called clean: only gaps can be checked there. The scan list shows how old each scan is. An empty
  window shows the **three steps** of the first scan. No data of a scan is changed.
- Fixed: Scan settings showed a floor calibration made with another Overlap Ratio as good, although
  the scan did not use it.
- macOS: `install-macos.sh` takes a **ready-made dongle library** for Apple silicon and Intel
  (`drivers/rtlsdr-scanner-v8/macos-*`, built by CI, libusb 1.0.30 inside, checksum checked), so
  no compiler or Command Line Tools are needed; building from the sources stays as the fallback
  (`WWB_BUILD_DRIVER=1`).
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
- Fix: the clean scan works at any Window Size, not only at 96 (25 kHz points). Before, the own
  spurs and the 4.16 MHz comb were hidden only at 25 and 18.75 kHz points (Window Size 96, 128) and
  not at 15 kHz and finer; the tile ripple was removed only where 25 kHz x its period happened to be
  a multiple of the tile step (96, 192, 384 ... but not 128, 160, 240, 1280), and the status line
  said "tile ripple" even when it was not removed. Hardware check of 06.12.2026 (V23.1.1, RTL-SDR Blog
  V4, Window Size 96 to 1920): the spurs and the comb stood up to +16 dB in the files for WWB/WSM.
  Now the point width is read from the scan; the tone is looked for as 3 points wide, the distances
  around it are kept in kHz, the limits ("not more than 20 dB / 7 dB over the floor") keep the power of
  the tone (10 dB and 24 dB at 10 kHz points, 16 dB and 30 dB at 2.5 kHz), the ripple wave is measured
  and removed at the real tile step (up to 250 cells). Points wider than 35 kHz: nothing is hidden and
  the status line says so. At 25 kHz everything is as before. Checked on the recorded scans of the owner
  (12 Window Sizes, 470-700 MHz with antenna; 150-300 MHz without): the comb 55 lines at +2...+11 dB
  before, +0...+1 dB after; the ripple 0.43 dB p-p before, 0.01-0.07 after (Window Size 1536 0.34: part
  of it is not tied to the tiles). **Not checked:** on the dongle with this code (the PC runs V23.1.1),
  the floor calibration is still one file per gain (a calibration at one Window Size is
  not used at another: "calibration was made with another tile step"). A calibration made before this fix
  at a Window Size other than 96 keeps its floor; its stored ripple is not used (it counted its cells in 25 kHz).
- Fix: the floor calibration is kept **per Window Size**. The file of the standard window (96 at
  2.4 MS/s) keeps its name (`dongle_gain33.8_fs2400k.npz`), any other window gets its own
  (`..._w480.npz`), with its own backup; a calibration of one window is never applied at another
  (before: "calibration was made with another tile step", the floor not levelled). The scan
  settings and the status line name the window and the windows that are calibrated. A calibration
  made before this change at a Window Size other than 96 sits under the standard name: it is used
  only at the window its file says, otherwise "calibration was made at Window Size N". The
  status texts have translations (RU, PL, UK, BE). **Not checked** on the dongle: a calibration
  at a Window Size other than 96 (a scan without antenna, 0.5-1766 MHz, 3 to 20 minutes).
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
