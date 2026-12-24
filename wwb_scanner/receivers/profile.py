"""What each kind of receiver can do, in one place (V23, stage 2).

A profile only describes; it does not open or control a receiver. The values
of the RTL-SDR profile are the constants the program already used - they are
defined where they were, this module takes them from there. The Airspy Mini
profile has no backend yet (stage 7) and was never tried on a device.

Import it inside a function in ``scanner/config.py``,
``scanner/sample_processing.py`` and ``receivers``: this module imports them.
"""
from dataclasses import dataclass

from wwb_scanner.receivers.rtlsdr import IF_BW_MAX_HZ
from wwb_scanner.scanner import config as _config
from wwb_scanner.scanner import sample_processing as _sp

GAIN_UNITS = {'db_steps': 'dB', 'airspy_index': 'index'}

# V23 stage 8c: what a receiver to come could do by itself. No receiver of the
# program has one and nothing in the program asks for them yet.
CAPABILITIES = frozenset({'hw_sweep', 'timestamps', 'onboard_psd'})


@dataclass(frozen=True)
class DeviceProfile:
    key: str                        # stored with the settings
    name: str                       # shown to the user
    bits: int                       # of the ADC
    sample_rates: tuple             # Hz; empty: any rate inside sample_rate_ranges
    sample_rate_ranges: tuple       # ((lo, hi), ...) Hz; empty: only sample_rates
    default_sample_rate: float      # Hz
    freq_min_hz: int
    freq_max_hz: int
    settle_samples: int             # thrown away after a retune
    clip_level: float               # of full scale 1.0
    usable_bandwidth_ratio: float   # of the sample rate
    if_bw_max_hz: object            # Hz, None: no filter to set
    default_gain: float             # in gain_unit
    gain_min: float
    gain_max: float
    gain_model: str                 # 'db_steps' or 'airspy_index'
    supports_gain_remeasure: bool
    has_ppm: bool
    has_bias_tee: bool              # the program can switch it
    has_hf_lines: bool              # calibration of the own HF lines below 31 MHz
    has_rtl_artifacts: bool         # own spurs, comb and tile ripple (scanner/cleanup.py)
    tile_step_ratio: float          # step of the tiles / sample rate, before rounding to bins
    sample_format: str = ''         # of the samples the receiver sends ('u8', 'f32')
    capabilities: frozenset = frozenset()   # of CAPABILITIES
    gain_mode: str = ''             # which gain table of the library the index sets
    own_line_grid_mhz: float = 0.   # own lines of the receiver: in a scan named, see below
    # own lines at multiples of this are surely the receiver's clocks (scanner/cleanup.py)
    own_line_fixed_grid_mhz: float = 0.
    # a spike at the tuning frequency: the centre of a tile is left to its neighbours
    has_dc_spike: bool = True
    # a clipped tile is read again with less gain, and narrow peaks next to strong carriers
    # are checked with less gain (by the level table of the gain index); nothing else of
    # supports_gain_remeasure (neighbour tiles, image removal, gain per band, step calibration)
    rereads_clipped: bool = False

    def gain_text(self, gain):
        """A gain for the window and the messages, with its unit."""
        if self.gain_unit == 'dB':
            return '%.1f dB' % float(gain)
        return '%s %d' % (self.gain_unit, round(float(gain)))

    @property
    def gain_unit(self):
        return GAIN_UNITS[self.gain_model]


RTL_SDR = DeviceProfile(
    key='rtlsdr',
    name='RTL-SDR',
    bits=8,
    sample_rates=(),
    sample_rate_ranges=_config.SAMPLE_RATE_RANGES_HZ,
    default_sample_rate=_config.TESTED['sample_rate'],
    freq_min_hz=int(_config.RTL_RANGE_MHZ[0] * 1000000),
    freq_max_hz=int(_config.RTL_RANGE_MHZ[1] * 1000000),
    settle_samples=_sp.NUM_SAMPLES_DISCARDED,
    clip_level=_sp.CLIP_LEVEL,
    usable_bandwidth_ratio=2 * _sp.DEFAULT_TILE_KEEP_RATIO,
    if_bw_max_hz=IF_BW_MAX_HZ,
    default_gain=_config.TESTED['gain'],
    gain_min=_config.MIN_GAIN_DB,
    gain_max=_config.MAX_GAIN_DB,
    gain_model='db_steps',
    supports_gain_remeasure=True,
    has_ppm=True,
    has_bias_tee=False,
    has_hf_lines=True,
    has_rtl_artifacts=True,
    # half the Overlap Ratio of the tested settings: 0.775 MHz at 2.4 MS/s
    tile_step_ratio=_config.TESTED['sweep_overlap_ratio'] / 2,
    sample_format='u8',
)

AIRSPY_MINI = DeviceProfile(
    key='airspy_mini',
    name='Airspy Mini',
    bits=12,
    sample_rates=(3000000, 6000000),
    sample_rate_ranges=(),
    default_sample_rate=6000000,
    freq_min_hz=24000000,           # airspy.com/airspy-mini; other sources: up to 1800 MHz
    freq_max_hz=1700000000,
    # Buffers of 65536 samples. Measured 17.12.2026, one Airspy Mini, Windows: samples of the
    # old frequency last at most 1.38 buffers at 6 MS/s and 0.75 at 3 MS/s (240 retunes each,
    # tools/airspy_tail_probe.py), and none beyond 3 in 1500 retunes onto its own 480 MHz
    # line at each rate. Before: 9, from the libairspy code.
    settle_samples=3 * 65536,       # TODO-HW: one receiver, one computer
    # Of full scale 1.0, |I| or |Q| of libairspy's float samples. Gain survey of 24.12.2026: the
    # steps of strong signals were whole up to a peak of 0.5, shorter above it (-3 dB from 0.6),
    # no peak above 0.69. Before: 0.25, from the converter's codes of 08.12.2026.
    clip_level=0.45,                # TODO-HW: one receiver, no transmitter of our own nearby
    # 08.12.2026, 6 MS/s: a carrier read the same (+-0.2 dB) from -2.5 to +2.0 MHz of the
    # tuning frequency and 5 dB low at +2.5; noise flat within +0.6/-0.2 dB to +-2 MHz.
    usable_bandwidth_ratio=0.68,    # TODO-HW: one receiver; 3 MS/s only partly measured
    if_bw_max_hz=None,
    # 08.12.2026: sensitivity 15 gave 1-6 dB better signal to own noise than linearity 15
    default_gain=15,                # TODO-HW: one receiver, one antenna, indoors
    gain_min=0,
    gain_max=21,
    gain_model='airspy_index',
    supports_gain_remeasure=False,
    rereads_clipped=True,           # TODO-HW: never run on a device
    has_ppm=False,
    has_bias_tee=True,
    has_hf_lines=False,
    has_rtl_artifacts=False,
    # TODO-HW: as the RTL-SDR; the roll-off at the edges of the band is not measured
    tile_step_ratio=RTL_SDR.tile_step_ratio,
    sample_format='f32',
    gain_mode='sensitivity',
    # lines at multiples of 12 MHz (those of 24 MHz stronger), fixed in RF (08.12.2026)
    own_line_grid_mhz=12.0,
    own_line_fixed_grid_mhz=6.0,    # with the weaker lines at odd multiples of 6 MHz
    # no line at the tuning frequency was seen (libairspy removes DC before the shift),
    # so the tiles are twice as far apart: 3.9 MHz at 6 MS/s
    has_dc_spike=False,
)

PROFILES = {p.key: p for p in (RTL_SDR, AIRSPY_MINI)}


class UnknownProfile(ValueError):
    """Settings or a caller name a receiver the program does not know."""


def get_profile(key=None):
    """The profile of ``key``; None (settings made before V23): the RTL-SDR."""
    if key is None:
        return RTL_SDR
    p = PROFILES.get(key) if isinstance(key, str) else None
    if p is None:
        raise UnknownProfile('Unknown receiver %r (known: %s).'
                             % (key, ', '.join(sorted(PROFILES))))
    return p
