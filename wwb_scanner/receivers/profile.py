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
    settle_samples=9 * 65536,       # TODO-HW: from the libairspy code (8 queued buffers + 1)
    clip_level=0.999,               # TODO-HW: float IQ after a filter, not the raw ADC
    usable_bandwidth_ratio=0.8,     # TODO-HW
    if_bw_max_hz=None,
    default_gain=10,                # TODO-HW: linearity gain index
    gain_min=0,
    gain_max=21,
    gain_model='airspy_index',
    supports_gain_remeasure=False,
    has_ppm=False,
    has_bias_tee=True,
    has_hf_lines=False,
    has_rtl_artifacts=False,
    # TODO-HW: as the RTL-SDR; the roll-off at the edges of the band is not measured
    tile_step_ratio=RTL_SDR.tile_step_ratio,
    sample_format='f32',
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
