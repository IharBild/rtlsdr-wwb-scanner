WWB Scanner for macOS (14.4 or newer; Apple silicon or Intel: use the file made for your Mac)
============================================================================================

macOS 14.3 or older: this app does not start there. Update macOS. On macOS 12 or 13 the last
version that installs is V23.3 (docs/INSTALL.md on the project page).

1. Drag "WWB Scanner" onto "Applications" (in this window).
2. First start: the app is signed only with an "ad hoc" signature, because the project has no
   paid Apple Developer account, so it is not notarized. macOS therefore refuses a plain
   double click ("can not be opened", "damaged" or "unidentified developer"). Do ONE of these, once:
   - Open Terminal and run:
         xattr -dr com.apple.quarantine "/Applications/WWB Scanner.app"
     then start the app normally. (Safe: it only removes the "downloaded from the internet" mark
     from this one app.)
   - Or start the app, close the message, open System Settings > Privacy & Security, scroll down
     to "WWB Scanner was blocked" and press "Open Anyway".
3. Plug in the RTL-SDR dongle. No driver is needed on a Mac. Only one program can use the
   dongle: close SDR++, GQRX and the like first.

WARNING: no DC voltage on the antenna cable
-------------------------------------------
Never connect the dongle to a coax line that carries DC. Wireless-mic receivers and antenna
distribution systems often put 10-15 V on antenna lines (to power active antennas such as the
Shure UA874, or amplifiers): this can damage the dongle. Switch that voltage off, or put a DC
block between the powered side and the dongle. The dongle's own 4.5 V bias tee is never
switched on by this program.

Keys
----
Start / Stop: F5 (on a MacBook: fn+F5). The other keys are with Cmd where the manual says Ctrl.
The Mac does not go to idle sleep while a scan runs; closing the lid still sleeps it.

Where the data are
------------------
Scans, calibrations, settings and logs are in the folder  wwb_scanner_data  in your home folder
(not inside the app), so updating means: drag the new app onto Applications and replace the old
one. To remove everything: drag the app to the Trash and delete that folder.

What is checked
---------------
Built and self-tested by an automatic build on a Mac (the window loads, the dongle library
loads). NOT checked with a dongle on a Mac yet. Windows is the checked platform (RTL-SDR Blog V4).

Program: https://github.com/IharBild/rtlsdr-wwb-scanner  (GPL-2.0, text in LICENSE).
Based on the program of Matthew Reid: https://github.com/nocarryr/rtlsdr-wwb-scanner
Source code of this version and of its GPL and LGPL parts: WWB-Scanner-<version>-sources.tar.gz
on the page of the release. Whose work is inside: licenses/THIRD-PARTY-NOTICES.txt
Questions and errors: the Issues page of the project.
