"""V22.15: which dongle model is open (RTL-SDR Blog V3 / V4 / V4L).

The driver (rtl-sdr-blog aed0ea1) tells the Blog models apart by the two USB
strings of the EEPROM, compared exactly, and by the tuner chip it finds:

* ``RTLSDRBlog`` / ``Blog V4``  with an R828D: upconverter below 28.8 MHz,
  28.8 MHz crystal. Any other R828D is tuned with a 16 MHz crystal.
* ``RTLSDRBlog`` / ``Blog V4L`` (its R828S answers as an R820T):
  upconverter below 28.8 MHz.
* any other R820T (the Blog V3 among them): below 24 MHz the driver switches
  to direct sampling - the tuner and its gain are not in the signal path.

A V3 usually reports the Realtek default strings, so it can not be told from
another R820T stick: both are the model ``r820t``.
"""
from collections import namedtuple

# pyrtlsdr / librtlsdr: enum rtlsdr_tuner
TUNER_R820T = 5
TUNER_R828D = 6

# below this the driver uses direct sampling on an R820T that is not a V4L
DIRECT_SAMPLING_BELOW_MHZ = 24.

V4 = 'v4'
V4L = 'v4l'
R820T = 'r820t'
R828D = 'r828d'
OTHER = 'other'

NAMES = {
    V4: 'RTL-SDR Blog V4',
    V4L: 'RTL-SDR Blog V4L',
    R820T: 'R820T dongle (RTL-SDR Blog V3 or compatible)',
    R828D: 'R828D dongle (not recognised as RTL-SDR Blog V4)',
    OTHER: 'dongle with another tuner',
}

# the tuner chip of a model: used for calibrations recorded without a model
TUNER_OF = {V4: 'R828D', R828D: 'R828D', V4L: 'R820T', R820T: 'R820T'}

# the built-in gain profile and tile ripple were measured on this model
REFERENCE_MODEL = V4

# the line of the dongle list in Device Settings
SHORT_NAMES = {
    V4: 'Blog V4',
    V4L: 'Blog V4L',
    R820T: 'R820T (V3 type)',
    R828D: 'R828D (not V4)',
}

Model = namedtuple('Model', 'key name manufacturer product')


def classify(tuner, manufacturer, product):
    """The Model for what the library reports, or None when it does not say
    (no tuner type, or the USB strings could not be read)."""
    if tuner is None or manufacturer is None or product is None:
        return None
    blog = manufacturer == 'RTLSDRBlog'
    if tuner == TUNER_R828D:
        key = V4 if blog and product == 'Blog V4' else R828D
    elif tuner == TUNER_R820T:
        key = V4L if blog and product == 'Blog V4L' else R820T
    elif tuner > 0:
        key = OTHER
    else:
        return None
    return Model(key, NAMES[key], manufacturer, product)


def open_warnings(model):
    """Texts to show when a dongle of this model is opened."""
    if model is None:
        return []
    strings = '"%s" / "%s"' % (model.manufacturer, model.product)
    if model.key == R828D:
        return ['This R828D dongle does not report the USB strings of the RTL-SDR Blog V4 (it '
                'reports %s): the driver tunes it with a 16 MHz crystal. If it is a Blog V4, ALL '
                'FREQUENCIES ARE WRONG - restore its strings with rtl_eeprom before you scan.'
                % strings]
    if model.key == OTHER:
        return ['This tuner is not an R820T or R828D: the scanner was not made for it, and tuning '
                'errors are not checked.']
    if model.manufacturer == 'RTLSDRBlog' and model.product in ('Blog V4', 'Blog V4L') \
            and model.key == R820T:
        return ['The USB strings say %s, but the tuner is an R820T: the HF upconverter of a V4 is '
                'not used. Check the strings with rtl_eeprom.' % strings]
    return []


def direct_sampling(model, freq_hz):
    """True when the driver reads ``freq_hz`` past the tuner (direct sampling): the gain setting does nothing
    there, so no reading with another gain can be taken or converted."""
    return model is not None and model.key == R820T and freq_hz < DIRECT_SAMPLING_BELOW_MHZ * 1e6


def scan_warnings(model, ranges):
    """Texts for a scan of ``ranges`` [(lo_mhz, hi_mhz), ...] with this model."""
    if model is None or not ranges:
        return []
    lo = min(float(r[0]) for r in ranges)
    out = []
    if model.key == R820T and lo < DIRECT_SAMPLING_BELOW_MHZ:
        out.append('Below %.0f MHz this dongle works in direct sampling: the tuner and the gain '
                   'setting are not used, levels do not compare with the rest of the scan, and above '
                   '%.1f MHz mirror images of other frequencies appear. Do not rely on that part.'
                   % (DIRECT_SAMPLING_BELOW_MHZ, 14.4))
    if model.key == R828D and lo < DIRECT_SAMPLING_BELOW_MHZ:
        out.append('This R828D dongle has no known HF path: below %.0f MHz do not rely on the scan.'
                   % DIRECT_SAMPLING_BELOW_MHZ)
    return out


def result_note(model, ranges):
    """The short form for the last line of a scan ('' when nothing to say):
    the warning at the start is soon overwritten in the status line."""
    if not scan_warnings(model, ranges):
        return ''
    return '; below %.0f MHz NOT RELIABLE on this dongle (%s)' % (
        DIRECT_SAMPLING_BELOW_MHZ,
        'direct sampling' if model.key == R820T else 'no known HF path')
