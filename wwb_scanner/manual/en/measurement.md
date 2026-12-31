# How and what we measure

Program version: **23.7.0**. Numbers refer to the default settings (table at the end) and the
RTL-SDR Blog V4. See also [Quick start](quick-start.md).

## In short

This is not a calibrated spectrum analyser. It answers the coordination question: **what is
occupied, what is free and how far a signal stands above the floor**. It does not show dBm.

The dongle has an 8-bit ADC, images, own tones and overloads near transmitters. What the program
is not sure about it **marks**; what it hides or replaces is listed below.

## 1. How a scan runs

- **Tiles.** The dongle sees 2.4 MHz at a time (2400 kHz sample rate).
- The middle ±0.94 MHz is used, without ±30 kHz at the centre (DC).
- **Tile step** 0.775 MHz, so each frequency is seen by 2–3 tiles on average.
  470–700 MHz is about 300 tiles.
- **Tile spectrum:** 2048 × 20 = 40,960 samples, about 17 ms of air; Welch method, 96-point Hann
  window, points every **25 kHz**.
- **One pass is a snapshot.** A transmitter switched on later, or silent while its tile was read,
  is not in the scan.

## 2. Level unit: dBFS/Hz

- Spectral density relative to the ADC full scale at the gain of the scan.
- It depends on gain: more gain, higher numbers.
- A narrow carrier reads about 46 dB below its power in dBFS: 10·log10(25,000 Hz) ≈ 44 dB plus
  ≈ 1.8 dB noise bandwidth of the Hann window.
- **Compare only with the floor of the same scan.**
- Exported files hold the same numbers; WWB labels them dBm, but they are not dBm.
- An imported scan of another instrument keeps that instrument's levels.

## 3. Overload

Switch **Overload: re-measure with less gain** (on).

- A tile with 0.1 % or more of its samples at the ADC limit is read again with less gain, down to
  0 dB, and scaled back by the real gain difference.
- Tiles within 4 MHz of a strong carrier are read again too: the dongle loses sensitivity there
  without showing clipping.
- A band that lost sensitivity is marked `-NN dB sens.`: a weak signal there may be missing.
- `not measurable` — overload even at 0 dB. The data stay in the file.
- If 80 % or more of the tiles clip at the lowest gain, the result is declared not valid.
- The **Airspy Mini** reads a clipped tile again with less gain too (the same switch) and scales it back by its gain
  table; the neighbouring tiles are not read again. A tile that still clips gets a card under **To check** and does
  not count as free.

## 4. Real gain steps

The tuner's nominal steps differ from the real ones and vary with frequency (on one V4,
49.6 → 33.8 dB gave about 8 dB at 200 MHz and about 18 dB at 900 MHz). The **Gain steps**
calibration measures them on signals on air in 30–1200 MHz. Without it the nominal steps are
used and re-measured parts may be off by several dB.

## 5. Own gain per band

Switch **Own gain per band** (off). A short probe before the scan raises the gain in quiet bands
when the input-referred floor gets at least 1 dB lower. It never goes below the gain of the scan.
Only steps with a floor calibration are used. The gains used are named in the status line.

The floor of a raised band is **stitched** to the floor of the scan gain: the band is moved up by
the difference of the two floors (from the floor calibrations of both gains). The floor stays
even, and the weak signals the extra gain shows stay visible. Levels in that band read that much
higher (typically 6 dB), on the graph and in exported files: a carrier there looks stronger, never
weaker. The card **To check** names the bands and the shift; the raw values keep the true levels.
Without a floor calibration of the scan gain a band is not moved: its floor is lower (card
**Floor step**).

## 6. The dongle's own tones and lines

Switch **Hide dongle's own spurs** (on). Replaced by the surrounding level, on the graph and in
the files:

- a narrow (up to 75 kHz) tone on multiples of 14.4 MHz and at 480 MHz, not more than 20 dB over
  the floor (or slightly above that tone's level in the calibration);
- weak lines every 4.16 MHz from a laptop or USB set-up (up to 7 dB);
- below 31 MHz, the lines recorded without antenna (up to their level there + 6 dB).

The tile that holds the leak of the dongle's oscillator at 0 MHz (a scan from 0.5 MHz) clips on its own. It is not measured again with less gain and the report names it apart, without advice about the antenna. The floor calibration is taken with the same "Overload: re-measure with less gain" setting as the scans; take it again after you change that setting.

A stronger or wider signal stays and is marked. **A weak real transmitter exactly on such a
frequency is hidden too** — switch it off if you need to see everything. With the flat-top window
the tones are wider and are not hidden.

**Other Window Sizes.** The same holds at any Window Size with points of up to 35 kHz (Window Size
down to about 69 at 2.4 MS/s; 25 kHz at 96, 5 kHz at 480, 1.25 kHz at 1920). A narrow tone is
looked for as 3 points wide and the distances around it are kept in kHz. The limits above are for a
25 kHz point; in finer points the same tone stands higher over the floor (the floor is per Hz, the
power of the tone does not change), so the limits grow with it: lines every 4.16 MHz 7 dB at
25 kHz, 10 dB at 10 kHz, 16 dB at 2.5 kHz; own tones 20 dB, 24 dB, 30 dB. With points wider than
35 kHz nothing is hidden and the status line says so. Tile ripple is removed at every Window Size.

**Airspy Mini.** The receiver's own lines come from the calibration with a 50 ohm load and are replaced by the level
around them: at multiples of 6 MHz up to the higher level of the last two calibrations + 9 dB, the others up to the
level in the calibration + 4 dB. Lines off the 6 MHz grid in 791–821 and 925–960 MHz are not taken for own lines: base
stations work there.

## 7. Tile ripple and a level floor

- **Remove tile ripple** (on): a repeating unevenness of about ±0.2 dB is measured from the scan
  itself and removed.
- **Level the floor** (on): uses the calibration made without antenna, for the same gain, dongle
  and sample rate. Since 23.1 the floor below 31 MHz is levelled too (needs a new calibration).
  Without a calibration the floor is not levelled. **A calibration belongs to one Window Size**
  (and gain, dongle, sample rate): after changing the Window Size the floor is not levelled until
  you calibrate again at the new one; calibrations of other windows are kept side by side.
- Repeat the calibration (yellow dot) if it is older than 30 days, holds outside transmitters or
  is broken. A calibration with an overloaded input is not saved.

## 8. Images of strong signals

Copies ±2.4 MHz and ±28.8 MHz from a strong carrier are marked `image?` and stay in the scan.
**Hide images of strong signals** (off) replaces them by the floor — together with any real weak
signal there.

**Mark peaks seen by one tile only** (off) names, in the log and the status line, peaks that one tile
shows and the other tiles covering the same frequency do not: a spur or image of the dongle itself.
Nothing in the scan changes. A packet transmitter that was on during one tile only is named too.

**Check the frequency scale** (a button in Scan settings) scans the FM band 87.5–108 MHz (about a minute, antenna connected, nothing is saved) and checks that the centres of the strong stations lie on the 100 kHz channel grid of Europe. It catches a gross error of the whole scale (for example a wrong crystal setting of the dongle), not a ppm drift, and says "not checked" when there are fewer than 6 stations. It changes no settings and no scans. Its limit (15 kHz) was chosen on the simulator, not measured on a dongle.

## 9. Products of two strong carriers

**Check peaks with less gain** (on). Two strong signals near the antenna make false peaks in the
tuner (2f1 − f2, 2f2 − f1), even without clipping. After the scan, suspicious narrow peaks are
read again with 10 dB less gain: a real signal keeps its level, a product falls further. These
are marked `dongle product` and are **not removed**. The check is limited in time (up to 15 % of
the scan time, within 10–60 s); unchecked does not mean real.

## 10. Choosing the gain

More gain means more sensitivity and earlier overload. Default 33.8 dB. **Suggest gain** uses a
profile: with Overload on it takes the most sensitive step, with it off the most sensitive step
where at most 5 % of the tiles clip. The built-in profile was measured at one site (Warsaw).

## 11. Gaps

Several ranges, a stopped scan or lost tiles leave gaps. They are never filled with invented
values: in `.sdb`, `.sdb2`, `.sdb3` they are "no data", in the Shure CSV −140. In the WSM CSV
they are written as "occupied", but WSM has no "not scanned" mark, so frequencies placed in a gap
cannot be reliably ruled out. In files for WWB and WSM a 25 kHz cell shows its highest point.

## 12. What the program does not do

- No dBm.
- No live monitoring during a show (waterfall, alarms).
- Tried on hardware: the RTL-SDR Blog V4 and the Airspy Mini, one receiver of each.
- Country rules are a planning guide, not a legal document.

## Default settings

| Setting | Value |
|---|---|
| Sample Rate | 2400 kHz |
| Gain | 33.8 dB |
| Samples per sweep × sweeps per scan | 2048 × 20 |
| Sweep overlap ratio | 0.65 |
| Window, size | hann, 96 |
| Spurs, ripple, level floor | on |
| Overload, peak check | on |
| Gain per band | off |
| Hide images | off |
