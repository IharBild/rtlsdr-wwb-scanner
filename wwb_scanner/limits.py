"""The frequency range of the dongle, MHz (V22.14, audit AUD23-12: the
number was written in four modules).

RTL-SDR Blog V4 datasheet: 500 kHz to 1.766 GHz (below 28.8 MHz through its
built-in upconverter; the R828D tuner itself: 24-1766 MHz)."""

MIN_FREQ_MHZ = 0.5
MAX_FREQ_MHZ = 1766.
