# Quick start

Program version: **23.7.0** (31.12.2026). The **RTL-SDR Blog V4** and the **Airspy Mini** were tried on
Windows 11, one receiver of each. The Blog V3 and V4L are recognised but were not tried.
macOS and Linux were not checked with a receiver.

More about what a scan shows: [How and what we measure](measurement.md).
The window language is chosen in **View → Language** (applies at once).

## Warning: no DC voltage on the coax

**Never connect the dongle to a coax line that carries DC.** Receivers and antenna distribution
systems often put 10–15 V on antenna lines for active antennas (e.g. Shure UA874) and amplifiers:
the dongle can be damaged. Switch the voltage off or put a **DC block** between the powered side
and the dongle; an active antenna then needs its power on the antenna side of the block. The
dongle's bias tee (4.5 V, never switched on by this program) is no substitute for 10–15 V.

## What you need

- An RTL-SDR Blog V4 dongle and an antenna for your range.
- A Windows 10/11 PC (64-bit), preferably with a short USB extension for the dongle.
- A 50 ohm SMA load is helpful for the floor calibration.

## 1. Installation (once)

**The simplest way is the portable version:** the zip on the
[releases page](https://github.com/IharBild/rtlsdr-wwb-scanner/releases). It needs no Python, only step 1
(driver); unpack it and start `wwb_scanner.exe`.
If it does not start, install the free [Microsoft Visual C++ Redistributable (x64)](https://aka.ms/vc14/vc_redist.x64.exe), once per PC.
**Mac:** the `.dmg` on the same page (macOS 14.4 or newer)
or one command in Terminal, see [INSTALL.md](https://github.com/IharBild/rtlsdr-wwb-scanner/blob/v4-fixes/docs/INSTALL.md).
The steps 2–5 are for an installation with Python.

1. **Driver:** plug in the dongle and install WinUSB with [Zadig](https://zadig.akeo.ie/) on
   **Interface 0**.
2. **Python 3.15, 64-bit** (3.11–3.15 work):

   ```bat
   py -3.15 -m venv C:\wwb-scanner
   C:\wwb-scanner\Scripts\activate
   ```

3. **The program:**

   ```bat
   python -m pip install --upgrade pip
   python -m pip install -c https://raw.githubusercontent.com/IharBild/rtlsdr-wwb-scanner/v23.7/constraints.txt https://github.com/IharBild/rtlsdr-wwb-scanner/archive/refs/tags/v23.7.zip
   ```

4. **Dongle library:** unpack [the same archive](https://github.com/IharBild/rtlsdr-wwb-scanner/archive/refs/tags/v23.7.zip)
   and, with the environment active, run in its folder:

   ```bat
   python drivers\rtlsdr-scanner-v10\install_dll.py
   ```

5. **Check and start:** `wwb_scanner-ui --selftest`, then `C:\wwb-scanner\Scripts\wwb_scanner-ui`.

Updating, Linux: [INSTALL.md](https://github.com/IharBild/rtlsdr-wwb-scanner/blob/v4-fixes/docs/INSTALL.md).
Library for the Airspy Mini: [drivers/README.md](https://github.com/IharBild/rtlsdr-wwb-scanner/blob/v4-fixes/drivers/README.md).

## 2. Two calibrations (for each dongle)

**File → Scan Settings**, block **Dongle calibrations**. The dot of a calibration: green — good,
yellow — better repeat it (the tooltip says why), grey — none.

**A. Floor calibration → Calibrate...** (about 3 minutes)

1. Unscrew the antenna; better, fit a 50 ohm load.
2. Switch your own transmitters off if you can.
3. OK. A scan of 0.5–1766 MHz at the current gain.

It is valid only for its gain and sample rate. "Own gain per band" uses only calibrated gains,
so also calibrate the higher steps you want it to use. Repeat after changing the dongle or DLL.

**B. Gain steps → Calibrate...** (about 2 minutes)

1. Antenna **connected**: the steps are measured on signals on air (FM, DAB, TV, mobile).
2. Keep your own transmitters away from the antenna.
3. OK.

Calibrations belong to the serial number and model. Many dongles have `00000001`: give two
identical ones different numbers (`rtl_eeprom -s`).

## 3. Scan

1. **Antenna:** where the receiver antennas will be.
2. **Range:** **Start Freq** / **End Freq** or the preset list (the **⋮** button
   beside it saves the range as your own preset or deletes one). Only the bands of your systems: **Bands...** → country and systems → **Scan these ranges**: the scan
   starts at once.
   Back: **Bands → Scan one range again**.
3. **Gain:** 33.8 dB by default (**Device Settings**). **Suggest gain** in Scan Settings picks a
   step for the range.
4. **Start.** **Stop** ends the scan; the measured part is kept. After the last tile the program
   still re-measures, checks and cleans — wait for it to finish.

Leave the other **Clean scan** switches as they are. **Reset to tested values** restores the sweep
and window parameters.

## 4. The graph

- **Levels are dBFS/Hz, not dBm.** Compare a signal with the noise floor of the same scan.
- **Level correction for WWB, dB** (export window, 0 at first): added to the levels of `.sdb`, `.sdb2`, `.sdb3` and Shure CSV. WSM and NumPy files and the screen do not change, "not scanned" stays. The result is still not true dBm; choose the threshold in WWB again.
- Marks (some can be switched off in the **View** menu):
  - `image?` — possibly a copy of a strong signal;
  - `dongle product` — a false peak made by the dongle;
  - `-NN dB sens.` — sensitivity lowered by a strong signal: weak ones may be missing;
  - `not measurable` — overload even at the lowest gain;
  - `on spur grid: kept` — a strong signal on a dongle spur frequency, not hidden.
- **Above the graph** stands the verdict of the scan, and on the right the cards **To check**: overload, parts that
  were not measured, copies of strong signals. Look at them before you export.
- **Status line** at the bottom: result and warnings (click it, or **Full scan report**, for the whole report).
- **View → Regulation strip** — the rules of the country. A guide, not a legal document (check
  with the national regulator).
- Dark window: **View → Theme**.
- **Max hold** (left of Start): scans the range 2–10 times and keeps the highest level of every
  point, for transmitters that are not on all the time. It takes as many times longer.
- **Bands → My frequencies...**: your transmitters, one per line (`518.200 Vocal 1`), drawn on the
  graph.
- **Bands → Free ranges...**: a threshold line (suggested 10 dB above the noise floor, change it by
  eye) and the ranges below it, with your frequencies checked. What was not scanned or lost 10 dB
  of sensitivity or more is not listed as free. A transmitter that was off during the scan is not
  seen. **Save for WWB...** writes the free ranges: `.ils` — an inclusion list with ranges; `.fxl` — everything else in the scanned range as exclusions, parts that were not measured included (nothing outside the scan is excluded); `.txt` — frequencies every 25 kHz. Free ranges are narrowed by 100 kHz on both sides. With a country chosen, the sum and the green bands count only what its rules allow; ranges without a rule are listed after those, painted grey and not in the sum (the saved files still include them). A click on a range in the list puts the cursor there.
  A TV multiplex (a whole TV channel above the quiet level) is never counted as free, whatever the threshold, and is named in the report. If the scan has no quiet part and a floor calibration was applied, the threshold comes from the calibration.
- **My frequencies → From a WWB or WSM file...**: takes frequencies from a WWB show, workspace or
  coordination report, a WSM project or a text list. **Check** looks for intermodulation between your
  own frequencies (2T3O, 2T5O, 2T7O, 2T9O, 3T3O, spacings in kHz). All of them count as switched on
  at once and receiver filters are not modelled. The starting spacings are the program's own, not a
  maker's rule. It does not coordinate new frequencies: do that in WWB or WSM.

- **Keys:** F5 start and stop, Ctrl + and Ctrl − zoom, Ctrl+0 whole range, F1 this manual. On a Mac: Cmd
  instead of Ctrl, and fn+F5.

## 5. Scans, sessions, export

Scans in the list on the right can be renamed and deleted (⋮ or double-click).
**File → Save session...** puts all scans now on the graph, with venue and notes, into one
`.wwbsession` file you can move to another PC; **Open session...** adds them to the history.

**File → Export:**

| Type in the dialog | For | Gaps |
|---|---|---|
| Shure WWB 7 (`.sdb3`) | WWB 7 | "no data", 0.1 dB resolution |
| Shure WWB CSV (`.csv`) | WWB | −140, WWB 7.9 hatches it as not scanned |
| Shure WWB native (`.sdb2`) | WWB | "no data" |
| Shure WWB XML (`.sdb`) | WWB 7 | "no data" |
| Sennheiser WSM CSV (`.csv`) | WSM | written as "occupied", **see below** |
| Numpy Files (`.npz`) | the full scan for this program | kept |

- **WSM has no "not scanned" mark** and may place a microphone in a part you did not scan (the
  program warns about it). For WSM, scan the whole range you need.
- WWB accepts 30–2000 MHz; anything outside is not written.
- The Calculate step in WWB with the new CSV (−140) has not been checked.
- **File → Import:** `.csv` (WWB and WSM), `.sdb`, `.sdb2`, `.sdb3`, `.npz`.

## 6. Data

`%USERPROFILE%\wwb_scanner_data` (portable version: the `data` folder next to the exe; Mac:
`wwb_scanner_data` in the home folder): history,
calibrations (`calibration\`), log `logs\wwb_scanner.log`, window settings. An update does not
touch them.

## 7. Troubleshooting

- **Dongle not found or busy:** replug it, close SDR#, SDR++ and the like, press Start.
- **USB error next to a strong transmitter:** wait a few seconds and try again.
- **"THE RESULT IS NOT VALID":** the input is overloaded everywhere — replug the dongle without a
  hub and check what is connected to the antenna input.
- **Need help:** [GitHub Issues](https://github.com/IharBild/rtlsdr-wwb-scanner/issues), attach
  `logs\wwb_scanner.log` and a screenshot.
