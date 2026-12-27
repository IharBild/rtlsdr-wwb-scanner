"""27.12.2026 (owner: "Dongle calibrations" is crowded, part of the text is not seen): five rows of one shape, no text
is cut, the buttons make one column, the saved frequency correction is shown, in every language of the window."""
import datetime

import pytest

from test_v2215_window import _child, _WINDOW

_CODE = _WINDOW.replace('engine = QtQml.QQmlApplicationEngine()', '''from wwb_scanner.ui.pyside import i18n
i18n.install(app, %r)
engine = QtQml.QQmlApplicationEngine()''') + r'''
from wwb_scanner.scanner import cell_ppm
win.setWidth(1920); win.setHeight(1030); pump(0.8)
si = [o for o in win.findChildren(QtCore.QObject)
      if o.metaObject().indexOfMethod('measureFrequencyError()') >= 0][0]
t = i18n.translate_message
js('scanControlsDialog.open()'); pump(1.2)
ppm = named('ppmLabel')[0]
assert ppm.property('text') == t('not measured - frequencies are not corrected')
note = t('index 18: 0.4 dB under the best sensitivity, 2 %% of tiles clip \u00b7 '
         'built-in profile of the Airspy Mini, Warsaw, own transmitters off')
js('scanControlsDialog.suggestNote = ' + json.dumps(note))
result = t('Frequency error -4.20 ppm from 4 cells (spread 0.28 ppm). Saved for this receiver: correction -4.20 ppm.')
si._scale_kind = 'ppm'; si._set_scale_text(result, False); pump(0.6)
labels = [named(n)[0] for n in ('calDongleLbl', 'calibrationLabel', 'gainStepsLabel', 'ppmLabel', 'checkScaleLabel',
                                'suggestGainLabel')]
assert all(l.isVisible() and l.property('text') and not l.property('truncated') for l in labels), [
    (l.property('text'), l.property('truncated')) for l in labels]
assert ppm.property('text') == result and result not in named('checkScaleLabel')[0].property('text')
def box(o):
    p = o.mapToScene(QtCore.QPointF(0, 0)); return [round(v) for v in (p.x(), p.y(), o.width(), o.height())]
buttons = [box(named(n)[0]) for n in ('calibrateButton', 'calibrateGainsButton', 'measurePpmButton', 'checkScaleButton',
                                      'suggestGainButton')]
assert len({(b[0], b[2], b[3]) for b in buttons}) == 1 and buttons[0][3] >= 26, buttons
card = box(named('calibrationCard')[0])
assert all(b[0] + b[2] <= card[0] + card[2] - 8 for b in buttons), (buttons, card)
s = named('scanSettingsScroller')[0]
assert s.property('contentHeight') <= s.property('height') + 1, (s.property('contentHeight'), s.property('height'))
# the result of the FM check goes to its own row; the row of the correction says what is saved
cell_ppm.save(-4.15, [])
si._scale_kind = 'fm'; si._set_scale_text('FM result', False); pump(0.5)
assert named('checkScaleLabel')[0].property('text') == 'FM result'
assert ppm.property('text') == '%s \u00b7 -4.15 ppm', ppm.property('text')
print('child ok', flush=True)
'''


@pytest.mark.parametrize('code', ['eng', 'rus', 'pol', 'ukr', 'bel'])
def test_no_text_of_the_calibrations_is_cut(tmpdir, code):
    _child(_CODE % (code, datetime.date.today().strftime('%d.%m.%Y')), tmpdir)
