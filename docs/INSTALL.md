# Installing the dongle driver and the scanner

Two things are needed on every computer: access to the USB dongle (an operating-system
step) and the scanner's own `librtlsdr` (the patched RTL-SDR Blog V4 library, `drivers/`).
Status: **Windows 10/11 is checked on a real RTL-SDR Blog V4. macOS and Linux are checked in
CI only (simulator, library build); no scan with a dongle was made there.**

## Windows 10 / 11 (checked on Windows 11)

1. **Plug in the dongle.** Close every other SDR program: only one program can use the dongle.
2. **WinUSB driver with Zadig** (once per PC and USB port type):
   - Download Zadig from <https://zadig.akeo.ie/> and run it.
   - Menu *Options* -> *List All Devices*.
   - In the list choose **"Bulk-In, Interface (Interface 0)"**. It must be Interface **0**
     (zero), not 1. On some PCs the entry is called `RTL2832U`, `RTL2832UHIDIR` or `Blog V4`.
   - The driver on the right must be **WinUSB**; press *Replace Driver* (or *Install Driver*)
     and accept the "publisher cannot be verified" warning.
   - If Interface 1 was changed by mistake, the dongle may give `usb_open error -12`:
     remove that driver in Device Manager and repeat on Interface 0.
   - If Windows reports the WinUSB driver as incompatible right after the installation,
     see the "Troubleshooting" part of the RTL-SDR Blog quick start guide
     (<https://www.rtl-sdr.com/qsg>): it names the Memory Integrity setting.
3. **Python 3.15, 64-bit** (3.11 to 3.15 work), then an environment:

   ```bat
   py -3.15 -m venv C:\wwb-scanner
   C:\wwb-scanner\Scripts\activate
   ```

4. **The scanner** (use a tag for a fixed version, e.g. `.../tags/v23.6.zip`):

   ```bat
   python -m pip install --upgrade pip
   python -m pip install -c https://raw.githubusercontent.com/IharBild/rtlsdr-wwb-scanner/v4-fixes/constraints.txt https://github.com/IharBild/rtlsdr-wwb-scanner/archive/refs/heads/v4-fixes.zip
   ```

   `-c …/constraints.txt` takes the tested package versions: the same on Windows, on the Mac
   (macOS 14.4 and newer) and in the ready-made builds.

5. **The scanner's `rtlsdr.dll`.** Unpack the same archive and run, with the environment active:

   ```bat
   python drivers\rtlsdr-scanner-v10\install_dll.py
   ```

   Expected: `OK - scanner-v10 installed`. `... install_dll.py where` shows which DLL is
   loaded; `... install_dll.py rollback` puts the previous one back.
6. **Check without a scan:** `wwb_scanner-ui --selftest` (first line `all right`),
   then start the program: `C:\wwb-scanner\Scripts\wwb_scanner-ui`.
7. **A shortcut with the program icon** (the `.exe` files that pip makes in `Scripts` show the icon of
   Python and that cannot be changed): `wwb_scanner-ui --make-shortcut` puts "WWB Scanner" on the desktop and
   in the Start menu (add `--console` for one that keeps a console window for the messages). The portable build
   and the macOS app have the icon in the program.

The portable Windows build needs only step 2 (Zadig) and the
[Microsoft Visual C++ Redistributable (x64)](https://aka.ms/vc14/vc_redist.x64.exe), which many PCs have already; it
brings its own Python and dongle DLL. The files of Microsoft are not in it because of GPL v2.

## macOS, Apple silicon and Intel (not checked with a dongle)

**Ready app, macOS 14.4 or newer:** download `WWB-Scanner-<version>-mac-arm64.dmg` (M1 and newer) or
`...-mac-intel.dmg` from the release page (or from the artifacts of a run of the workflow
"Portable builds"), open it, drag *WWB Scanner* onto *Applications*. The app is signed only ad
hoc and not notarized, so macOS asks once: see `READ ME FIRST.txt` in the disk image
(`xattr -dr com.apple.quarantine "/Applications/WWB Scanner.app"`, or System Settings >
Privacy & Security > Open Anyway). Scans and settings are in `~/wwb_scanner_data`, not in the
app. The app was built and self-tested by CI, **not run on a Mac with a dongle**.

**Or one command**, macOS 14.4 or newer, in Terminal (no Homebrew, no administrator password; the same command on both kinds of Mac):

```bash
curl -fsSL https://raw.githubusercontent.com/IharBild/rtlsdr-wwb-scanner/v4-fixes/install-macos.sh | bash
```

It takes about 5-10 minutes (the Qt libraries are about 200 MB) and ends with the self-test.
Then start **WWB Scanner** from the `Applications` folder in your home folder (Spotlight finds it).

- The dongle library comes ready-made (built by CI, checked against its checksum), so no
  compiler is needed. Only if that file is missing, or with `WWB_BUILD_DRIVER=1`, the library is
  built on your Mac: then Apple's Command Line Tools are needed (a window from Apple opens:
  press Install, wait, run the same command again).
- Everything is in `~/WWB-Scanner` (Python, library, program) and `~/Applications/WWB Scanner.app`.
  Scans and settings stay in `~/wwb_scanner_data`.
- **Update:** run the same command again. **Fixed version:** `WWB_REF=v23.6` before `bash`
  (`... | WWB_REF=v23.6 bash`). **Remove:** `... | bash -s -- --uninstall` (data are kept).
- No dongle driver is needed on a Mac. The dongle library is made from the same patched
  sources as the Windows DLL of scanner-v10, with libusb 1.0.30 inside it (`drivers/rtlsdr-scanner-v8/macos-*`).
- The icon is made on your Mac, so Gatekeeper does not ask anything. There is no downloaded,
  signed `.app` yet. The program keeps the Mac from idle sleep while it runs (`caffeinate`);
  closing the lid still sleeps it.
- Not verified on a Mac with a dongle: the Retina window, two dongles, sleep during a scan.
  See `docs/macos-todo.md`.
- By hand instead (as before, with Homebrew): `brew install cmake pkgconf libusb python@3.15`,
  then the pip and CMake steps of the Linux section below with `~/wwb-scanner` as the environment.

**macOS 12 or 13:** the last version that installs there is V23.3 (not checked on such a Mac):

```bash
curl -fsSL https://raw.githubusercontent.com/IharBild/rtlsdr-wwb-scanner/v23.3/install-macos.sh | WWB_REF=v23.3 bash
```

## Linux (not checked with a dongle)

```bash
sudo apt install build-essential cmake git pkg-config libusb-1.0-0-dev python3-venv
python3 -m venv ~/wwb-scanner && . ~/wwb-scanner/bin/activate
python -m pip install https://github.com/IharBild/rtlsdr-wwb-scanner/archive/refs/heads/v4-fixes.zip
cmake -S drivers/rtlsdr-scanner-v8 -B build-driver && cmake --build build-driver
cmake --install build-driver --prefix "$VIRTUAL_ENV"
```

- **Take the dongle away from the TV driver:** create `/etc/modprobe.d/blacklist-rtl.conf`
  with the line `blacklist dvb_usb_rtl28xxu`, then reboot (steps from
  <https://www.rtl-sdr.com/V4>).
- **Access without root (udev).** The rule below follows the `rtl-sdr.rules` file of the
  RTL-SDR Blog driver for USB ID `0bda:2838` (read 03.12.2026; the rule was not tried on a
  Linux machine with a dongle). The RTL-SDR Blog guide gets the same file by building the
  library with `-DINSTALL_UDEV_RULES=ON`.

  ```
  SUBSYSTEMS=="usb", ATTRS{idVendor}=="0bda", ATTRS{idProduct}=="2838", ENV{ID_SOFTWARE_RADIO}="1", MODE="0660", GROUP="plugdev"
  ```

  Save it as `/etc/udev/rules.d/20-rtlsdr.rules`, add yourself to the group
  (`sudo usermod -aG plugdev $USER`), unplug and plug in the dongle, log in again.
- The libusb of the distribution may be older than 1.0.30 (CMake warns).

## If the dongle is not found

- "not found or busy": another program holds the dongle, or the dongle was unplugged a few
  seconds ago; wait and try again.
- Windows: the driver is not on Interface 0 (see above). Linux: the DVB module is loaded
  (`lsmod | grep rtl28xxu`) or the udev rule is missing.
- The window shows the dongle model ("RTL-SDR Blog V4") when the driver is right.
