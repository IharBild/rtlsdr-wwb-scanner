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
3. **Python 3.13, 64-bit** (3.11 to 3.15 work), then an environment:

   ```bat
   py -3.13 -m venv C:\wwb-scanner
   C:\wwb-scanner\Scripts\activate
   ```

4. **The scanner** (use a tag for a fixed version, e.g. `.../tags/v23.1.zip`):

   ```bat
   python -m pip install --upgrade pip
   python -m pip install https://github.com/IharBild/rtlsdr-wwb-scanner/archive/refs/heads/v4-fixes.zip
   ```

5. **The scanner's `rtlsdr.dll`.** Unpack the same archive and run, with the environment active:

   ```bat
   python drivers\rtlsdr-scanner-v8\install_dll.py
   ```

   Expected: `OK - scanner-v8 installed`. `... install_dll.py where` shows which DLL is
   loaded; `... install_dll.py rollback` puts the previous one back.
6. **Check without a scan:** `wwb_scanner-ui --selftest` (first line `all right`),
   then start the program: `C:\wwb-scanner\Scripts\wwb_scanner-ui`.

The portable Windows build needs only step 2 (Zadig); it brings its own Python and DLL.

## macOS (not checked with a dongle)

No driver installation is needed: macOS gives the program USB access through libusb.

```bash
brew install cmake pkgconf libusb python@3.13
python3.13 -m venv ~/wwb-scanner && source ~/wwb-scanner/bin/activate
python -m pip install --upgrade pip
python -m pip install https://github.com/IharBild/rtlsdr-wwb-scanner/archive/refs/heads/v4-fixes.zip
# the library: from the same source archive (unpacked), in its folder
cmake -S drivers/rtlsdr-scanner-v8 -B build-driver
cmake --build build-driver
cmake --install build-driver --prefix "$VIRTUAL_ENV"
wwb_scanner-ui --selftest
```

- The library is linked to the Homebrew `libusb`; without it the program does not start.
- There is no `.app` and no signed build: start it from the terminal.
- Not verified on a Mac with a dongle: sleep during a scan is not prevented (code exists for
  Windows only), the Retina window, two dongles at once. See `docs/macos-todo.md`.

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
