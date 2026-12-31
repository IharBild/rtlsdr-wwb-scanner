# WWB Scanner: free RF spectrum scanner for wireless microphones and IEM

**Scan the venue with an RTL-SDR dongle and load the scan into Shure Wireless Workbench or Sennheiser WSM.**

For live sound engineers, venue technicians and RF coordinators. Free and open source (GPL-2.0).
Windows 10/11; macOS app available.

**[Download](https://github.com/IharBild/rtlsdr-wwb-scanner/releases/latest)** ·
[Quick start](#quick-start-windows) ·
[Which receiver to buy](#receivers-v23) ·
[FAQ](#faq) ·
[По-русски](#по-русски) ·
[Po polsku](#po-polsku)

> **Buying a dongle?** The program is tested on the RTL-SDR Blog V4, which is
> [no longer produced](https://www.rtl-sdr.com/rtl-sdr-blog-v4-end-of-line/) (May 2026).
> Read [Receivers](#receivers-v23) before you order.

![WWB Scanner: RF scan of 470-700 MHz with occupied TV channels, free frequency ranges, a threshold line and Polish wireless microphone rules](docs/images/scanner-window.png)

*A 470–700 MHz scan on an RTL-SDR Blog V4: free ranges in green, occupied TV channels between them, the
Polish rules along the bottom.*

## Contents

- [What it solves](#what-it-solves)
- [Why a cheap receiver](#why-a-cheap-receiver)
- [At a glance](#at-a-glance)
- [Quick start (Windows)](#quick-start-windows)
- [What you get](#what-you-get)
- [Receivers](#receivers-v23)
- [Limits](#limits)
- [FAQ](#faq)
- [Install with Python, update, macOS and Linux](#install-with-python-update-macos-and-linux)
- [Development version](#development-version)
- [Manuals](#manuals--руководства)
- [Help and contributing](#help-and-contributing)
- [License and credits](#license-and-credits)

## What it solves

Before a show you need to know which frequencies are free **in this room, today**: digital TV,
mobile networks, other productions and your own computers all occupy spectrum. In the EU the
700 MHz band has already gone to mobile networks, and so have the 600 and 700 MHz bands in the USA.

WWB Scanner turns a small USB receiver into a venue scanner:

1. it scans only the bands of the wireless systems you brought;
2. it shows what is occupied, what is free and what your country allows;
3. it exports the scan to **Shure Wireless Workbench (WWB)** or
   **Sennheiser Wireless Systems Manager (WSM)**, where you coordinate frequencies.

## Why a cheap receiver

Professional RF scanning tools are priced for large productions. Small venues, rental companies and
freelancers often work without a scan at all.

| Tool | Price (USA, December 2026) |
|---|---|
| Shure AD600 spectrum manager | [about $6,050](https://www.gothamsound.com/product/ad600-axient-spectrum-manager) |
| RF Venue RF Explorer Pro | [about $1,600](https://www.gothamsound.com/product/rf-explorer-pro) |
| Airspy Mini + WWB Scanner | [$99](https://itead.cc/product/airspy-mini-the-high-performance-miniature-sdr-dongle-us/) + free |
| RTL-SDR Blog V3 or V4L + WWB Scanner | [$35–50](https://www.rtl-sdr.com/store/) + free |

**The goal of this project: get everything possible out of a cheap receiver, and bring its scan as close
as we can to that of professional tools.** The hardware is simple, so the software does the work:
calibration of each dongle, removal of its own spurs, repeated measurement of overloaded parts and
checks for false peaks.

**How close is it?** Next to a Sennheiser EM 300 G3 receiver (626–668 MHz, November 2026, RTL-SDR Blog V4)
the shape of the scan matched well: correlation 0.92–0.99. It has not been compared side by side with an
AD600 or a laboratory analyzer. The professional tools also do more: real-time monitoring, frequency
coordination, better handling of strong signals. See [Limits](#limits).

## At a glance

| | |
|---|---|
| Purpose | RF scan for wireless microphone and in-ear monitor frequency coordination |
| Frequency range | 0.5–1766 MHz (RTL-SDR Blog V4), 24–1700 MHz (Airspy Mini) |
| Speed (V4, one PC) | 470–800 MHz in about 30 s, the whole range in about 3 min |
| Point spacing | 25 kHz (default), 12.5 kHz (profile Precise) |
| Export to WWB | `.sdb`, `.sdb2`, `.sdb3`, `.csv` (WWB accepts 30–2000 MHz) |
| Export to WSM | `.csv` |
| Tested with | Shure WWB 7.9, Sennheiser WSM 4.9 |
| Platforms | Windows 10/11 (tested with a dongle on Windows 11); macOS 14.4+ and Linux (not tested with a dongle) |
| Interface and manuals | English, Polish, Ukrainian, Belarusian, Russian |
| Price | Free, GPL-2.0 |

Current version: **V23.7** (31.12.2026) in the branch `v4-fixes`, published as the
[latest release](https://github.com/IharBild/rtlsdr-wwb-scanner/releases/latest). What changed:
[CHANGELOG.md](CHANGELOG.md).

## Quick start (Windows)

No Python needed.

1. **Download** `WWB-Scanner-<version>-win64-portable.zip` from the
   [latest release](https://github.com/IharBild/rtlsdr-wwb-scanner/releases/latest), unpack it
   (a USB stick works) and start `wwb_scanner.exe`. The exe is not signed: if Windows says
   "protected your PC", choose **More info > Run anyway**.
   If the program does not start or asks for it, install the free
   [Microsoft Visual C++ Redistributable (x64)](https://aka.ms/vc14/vc_redist.x64.exe), once per PC.
2. **Install the USB driver, once per PC.** Plug in the dongle, start
   [Zadig](https://zadig.akeo.ie/), choose *Options > List All Devices*, pick
   "Bulk-In, Interface (Interface 0)" (or "RTL2838UHIDIR"), driver **WinUSB**, *Replace Driver*.
   Skip this if SDR# or SDR++ already works.
3. **Connect the antenna.** Read the warning below first.
4. **Scan.** Press **Bands...**, choose the country and tick your systems, then scan.
5. **Export.** *File > Export*: `.sdb3` or *Shure WWB CSV* for WWB, *Sennheiser WSM CSV* for WSM.

For a flat noise floor, calibrate once per gain setting with the antenna removed
(*Scan settings > Calibrate dongle*).

> [!WARNING]
> **Antenna: no DC on the coax.** Receivers and antenna distribution systems often put 10–15 V on
> antenna lines to power active antennas (the Shure UA874 needs it). This can damage the dongle.
> Switch the voltage off or put a **DC block** between the powered side and the dongle; the active
> antenna then needs power on its own side of the block. The dongle's bias tee (4.5 V, never
> switched on by this program) is no substitute.

## What you get

**Find free frequencies**
- **Bands of your systems:** Shure PSM 200/300/900/1000, QLX-D, ULX-D, SLX-D, Axient Digital,
  UHF-R, BLX, SLX, PGX; Sennheiser ew 100 G3/G4, ew 300 G4, EW-D, EW-DX, Digital 6000.
- **Country rules** for 35 European countries and the USA, with a TV channel grid. Data of
  November–December 2026, a planning guide and not a legal document.
- **Free ranges** below a threshold line, checked against **your own frequencies**, saved as a list for WWB.
- **Own frequencies** from WWB and WSM files, with an intermodulation check between them.
- **Free ranges for WWB** as an inclusion list (`.ils`) or exclusions (`.fxl`), and an optional level correction of the
  exported scan.
- **Max hold:** 2–10 passes, for transmitters that are not on all the time.

![Bands window of WWB Scanner: Shure PSM 300 bands with their status in Poland and a scan plan for three ranges](docs/images/bands-window.png)

*Choose your systems and country: the program shows what is allowed and scans only those ranges.*

**Trust the picture**
- **Own spurs of the dongle** are hidden; a carrier more than 20 dB above the floor on the same
  frequency is kept and marked.
- **Overload near your transmitters:** clipped parts are measured again with less gain; bands
  that lost sensitivity are marked.
- **False peaks** made by the dongle itself are checked and marked.
- **Gaps stay visible in WWB:** what was not scanned is shown as "not scanned", not as free.
  Sennheiser WSM has no such mark, see [Limits](#limits).

- **Narrow check:** reads doubtful peaks again in fine detail and says what each one looks like.

**Work on site**
- **Watch frequencies:** listens to your frequencies in turn and shows where a signal appears.
- **Changes since a scan:** what appeared and what is gone since the soundcheck.
- **Markers and a peak table** on the graph; scan profiles **Fast**, **Standard** and **Precise**.
- Portable version: program, scans, calibrations and settings travel on a USB stick.
- Session files (`.wwbsession`) with venue name and notes; import of WWB and WSM scans to compare.

![WWB Scanner export opened in Shure Wireless Workbench 7.9, Scan data 470-800 MHz](docs/images/wwb-scan-data.png)

*The exported scan in Shure WWB 7.9 (WWB labels the levels dBm, see [Limits](#limits)).*

![WWB Scanner CSV opened in Sennheiser WSM RF Spectrum Analyzer](docs/images/wsm-rf-spectrum-analyzer.png)
![Frequency coordination in Sennheiser WSM using the scan](docs/images/wsm-coordination.png)

*The exported scan in Sennheiser WSM: spectrum analyzer and coordination.*

## Receivers (V23)

<p align="center">
  <img src="docs/images/receivers.jpg" width="600"
       alt="Airspy Mini and RTL-SDR Blog V4 USB receivers used with WWB Scanner for wireless mic and IEM frequency scanning">
  <br><em>Airspy Mini (top) and RTL-SDR Blog V4 (bottom)</em>
</p>

| Receiver | State | What to know |
|---|---|---|
| RTL-SDR Blog V4 | **Tested** | [Out of production](https://www.rtl-sdr.com/rtl-sdr-blog-v4-end-of-line/). Some official resellers may have stock; beware of clones |
| RTL-SDR Blog V4L | Recognised, not tested on hardware | [Successor of the V4](https://www.rtl-sdr.com/rtl-sdr-blog-v4l-lite-now-available-for-purchase/) |
| RTL-SDR Blog V3, other R820T | Recognised, not tested on hardware | Below 24 MHz: direct sampling with mirror images |
| Airspy Mini | Airspy Mini: first tests on one receiver | 12 bit, 24–1700 MHz, needs `libairspy` (not included, see [drivers](drivers/README.md)) |

Choose the receiver in *Device Settings*; each keeps its own calibrations. With an Airspy there is
no automatic re-measurement of overloaded parts, peak check, own gain per band, image removal or
gain step calibration.

**Not checked:** an Airspy on a device next to a strong transmitter; Blog V3 and V4L on real
hardware; macOS and Linux with any receiver.

Tried a V3 or V4L? [Tell us how it went](https://github.com/IharBild/rtlsdr-wwb-scanner/issues).

## Limits

- **Not a calibrated spectrum analyzer.** Levels are **dBFS/Hz** at the gain of the scan, not dBm,
  even where WWB labels them dBm. Compare a signal with the noise floor of the same scan.
- **No frequency coordination.** It checks your own frequencies for intermodulation; new ones are chosen in WWB or WSM.
- **A scan is a snapshot.** A transmitter that was off is not seen.
- **2.4 GHz and 1.8 GHz systems** (for example Shure GLX-D, Sennheiser 1G8) are above the range.
- **WSM may place a microphone in a part you did not scan.** The program writes gaps as occupied and
  warns you, but how WSM treats them is not verified: for WSM, scan the whole range you need.
- **A weak transmitter exactly on an own spur of the dongle can be hidden**, on the graph and in the
  exported file. To see everything, switch off *Scan settings > Hide dongle's own spurs*.

## FAQ

### How do I find free frequencies for wireless microphones without a spectrum analyzer?
Use a supported SDR dongle and this program: tick your systems in **Bands...**, scan, open
**Free ranges**, then coordinate in WWB or WSM.

### Can I import an RTL-SDR scan into Shure Wireless Workbench?
Yes. Export `.sdb3`, `.sdb2`, `.sdb` or CSV and open it in WWB as scan data.

### Does it work with Sennheiser Wireless Systems Manager?
Yes, through *Sennheiser WSM CSV*.

### Do I need a Shure or Sennheiser receiver to scan?
No. The dongle does the scanning.

### Can I use it for commercial events?
Yes. The program is free under GPL-2.0, rental companies and paid shows included. It comes
without warranty.

### Which antenna?
Any antenna for your band with a matching connector or adapter. Put it where the receiver
antennas will be. Mind the [DC warning](#quick-start-windows).

## Install with Python, update, macOS and Linux

Driver details for every system: [docs/INSTALL.md](docs/INSTALL.md).

**macOS 14.4 or newer** (Apple silicon or Intel): take the `.dmg` from the
[latest release](https://github.com/IharBild/rtlsdr-wwb-scanner/releases/latest). Not checked with
a receiver.

**Windows with Python** (3.11 or newer), released version:

```bat
py -3.15 -m venv C:\wwb-scanner
C:\wwb-scanner\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -c https://raw.githubusercontent.com/IharBild/rtlsdr-wwb-scanner/v23.7/constraints.txt https://github.com/IharBild/rtlsdr-wwb-scanner/archive/refs/tags/v23.7.zip
```

Then download the [same archive](https://github.com/IharBild/rtlsdr-wwb-scanner/archive/refs/tags/v23.7.zip),
unpack it, open the unpacked folder in the same console and install the scanner's `rtlsdr.dll`:

```bat
python drivers\rtlsdr-scanner-v10\install_dll.py
C:\wwb-scanner\Scripts\wwb_scanner-ui
```

**Update:** the same command with `--force-reinstall --no-deps`. Scans, calibrations and settings
stay in `%USERPROFILE%\wwb_scanner_data`.

<details>
<summary><b>Switching from the original <code>pip install rtlsdr-wwb-scanner</code></b></summary>

Close the scanner. The first command prints the old program folder; use it instead of
`<that folder>` below.

```bat
python -c "import wwb_scanner, os; print(os.path.dirname(wwb_scanner.__file__))"
xcopy /E /I /Y "<that folder>" "C:\wwb_backup\wwb_scanner"
python -m pip freeze > C:\wwb_backup\pip_freeze.txt
python -m pip uninstall -y rtlsdr-wwb-scanner
rmdir /S /Q "<that folder>"
python -m pip install -c https://raw.githubusercontent.com/IharBild/rtlsdr-wwb-scanner/v23.7/constraints.txt https://github.com/IharBild/rtlsdr-wwb-scanner/archive/refs/tags/v23.7.zip
```

Your data folder is not touched. To go back, uninstall and copy the folder from `C:\wwb_backup`.

</details>

## Development version

The branch `v4-fixes` can hold changes that are not released yet, see [CHANGELOG.md](CHANGELOG.md).
To try it (Python 3.15):

```bat
python -m pip install -c https://raw.githubusercontent.com/IharBild/rtlsdr-wwb-scanner/v4-fixes/constraints.txt https://github.com/IharBild/rtlsdr-wwb-scanner/archive/refs/heads/v4-fixes.zip
```

The one-command macOS installer (`install-macos.sh`, see [docs/INSTALL.md](docs/INSTALL.md)) also
installs this branch by default.

## Manuals / Руководства

| Language | Quick start | How and what we measure |
|---|---|---|
| English | [Quick start](wwb_scanner/manual/en/quick-start.md) | [Measurement](wwb_scanner/manual/en/measurement.md) |
| Русский | [Быстрый старт](wwb_scanner/manual/ru/quick-start.md) | [Как и что измеряем](wwb_scanner/manual/ru/measurement.md) |
| Polski | [Szybki start](wwb_scanner/manual/pl/quick-start.md) | [Jak i co mierzymy](wwb_scanner/manual/pl/measurement.md) |
| Українська | [Швидкий старт](wwb_scanner/manual/uk/quick-start.md) | [Як і що вимірюємо](wwb_scanner/manual/uk/measurement.md) |
| Беларуская | [Хуткі старт](wwb_scanner/manual/be/quick-start.md) | [Як і што вымяраем](wwb_scanner/manual/be/measurement.md) |

The same manuals open inside the program (**Help** menu, F1).

## Help and contributing

- **Bugs and requests** (a receiver, a country, a wireless system):
  [Issues](https://github.com/IharBild/rtlsdr-wwb-scanner/issues). Add the version, the dongle and
  the console text.
- **Testers wanted:** Blog V3 and V4L, macOS, Linux.
- **Developers:** [architecture](docs/ARCHITECTURE.md), [version history](docs/HISTORY.md).
  Tests need no dongle: `python -m pytest tests`.

## License and credits

GNU General Public License v2 ([LICENSE](LICENSE)). Maintained by
[IharBild](https://github.com/IharBild) for a rental company in Poland and for sound engineers
across Europe. Based on [rtlsdr-wwb-scanner](https://github.com/nocarryr/rtlsdr-wwb-scanner) by
Matthew Reid ([nocarryr](https://github.com/nocarryr)), copyright 2015-2023. This is a changed version: changed
since November 2026, see [CHANGELOG.md](CHANGELOG.md). Most of the newer code was written with
Claude (Anthropic). The V4 driver build is based on
[rtl-sdr-blog](https://github.com/rtlsdrblog/rtl-sdr-blog) and osmocom rtl-sdr
(GPL-2.0-or-later, libusb LGPL-2.1; patches and build scripts in `drivers/rtlsdr-scanner-v10/source`).
Everything inside the ready-made programs, with its licence:
[THIRD-PARTY-NOTICES.txt](tools/portable/licenses/THIRD-PARTY-NOTICES.txt).
Shure, Wireless Workbench and Sennheiser are trademarks of their owners; this project is not
affiliated with them.

## По-русски

**Бесплатный RF-сканер для радиомикрофонов и персонального мониторинга (in-ear, IEM).**
Для звукорежиссёров, техников площадок и RF-менеджеров: сканирует эфир на площадке недорогим
донглом RTL-SDR, показывает занятые и свободные частоты и экспортирует скан в Shure Wireless
Workbench или Sennheiser WSM для расчёта частот.

Профессиональные сканеры стоят примерно от 1600 до 6000 долларов и больше. Цель проекта — выжать максимум из
приёмника за 35–99 долларов и подойти к качеству их сканов как можно ближе ([цены и сравнение](#why-a-cheap-receiver)).

- [Скачать](https://github.com/IharBild/rtlsdr-wwb-scanner/releases/latest) (Windows без установки Python, macOS 14.4+).
- [Быстрый старт](wwb_scanner/manual/ru/quick-start.md) · [Как и что измеряем](wwb_scanner/manual/ru/measurement.md).
- Проверен на RTL-SDR Blog V4, который больше не выпускается: [что купить](#receivers-v23).
- **Не подключайте донгл к коаксу с постоянным напряжением:** выключите питание антенны или поставьте **DC-блок**.

## Po polsku

**Darmowy skaner RF dla mikrofonów bezprzewodowych i odsłuchów dousznych (IEM).**
Dla realizatorów dźwięku, techników obiektów i koordynatorów RF: skanuje pasmo na miejscu przy
pomocy taniego odbiornika RTL-SDR, pokazuje zajęte i wolne częstotliwości i eksportuje skan do
Shure Wireless Workbench lub Sennheiser WSM.

Profesjonalne skanery kosztują od około 1600 do ponad 6000 dolarów. Cel projektu: wycisnąć maksimum z odbiornika
za 35–99 dolarów i zbliżyć się do jakości ich skanów ([ceny i porównanie](#why-a-cheap-receiver)).

- [Pobierz](https://github.com/IharBild/rtlsdr-wwb-scanner/releases/latest) (Windows bez instalowania Pythona, macOS 14.4+).
- [Szybki start](wwb_scanner/manual/pl/quick-start.md) · [Jak i co mierzymy](wwb_scanner/manual/pl/measurement.md).
- Sprawdzony z RTL-SDR Blog V4, który nie jest już produkowany: [co kupić](#receivers-v23).
- **Nie podłączaj odbiornika do kabla z napięciem stałym:** wyłącz zasilanie anteny albo użyj blokady DC (DC block).
