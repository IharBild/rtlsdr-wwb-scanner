"""V23.1: the "i" hints are readable and the hint of "Reset to tested values"
is one of them.

Owner (03.12.2026, screenshots): a hint was one grey block of text, every
sentence run into the next; and the explanation of the reset button stood in
the dialog next to the button, not behind an "i" like all the others."""
from tests.test_v2215_window import _WINDOW, _child

_TIPS = _WINDOW + r'''
dlg = named('scanControlsDialog')[0]

def d(code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(dlg), dlg, code)
    value = qt.js_value(expr.evaluate())
    assert not expr.hasError(), expr.error().toString()
    return value.toVariant() if hasattr(value, 'toVariant') else value

d('open()')
pump(0.5)

# the explanation of the button is an "i" next to it, not a line of text
tips = named('resetInfoTip')
assert len(tips) == 1, tips
assert tips[0].property('text').startswith('Samples, sweeps'), tips[0].property('text')
lines = [o for o in win.findChildren(QtCore.QObject)
         if ('Label' in o.metaObject().className() or 'QQuickText' in o.metaObject().className())
         and o.parent() is not None and 'ToolTip' not in o.parent().metaObject().className()
         and str(o.property('text') or '').startswith('Samples, sweeps, overlap')]
assert not lines, 'the line is still in the dialog: %s' % lines

# every sentence on its own line; no break after "Off." before a bracket;
# "<", ">" and "&" of the text are not taken for markup
tip = tips[0]
def html(text):
    tip.setProperty('text', text)
    return str(tip.property('html'))

assert html('One. Two. Three.') == 'One.<br>Two.<br>Three.'
assert html('Off. (default): nothing. Next') == 'Off. (default): nothing.<br>Next'
assert html('a < b & c > d. Next') == 'a &lt; b &amp; c &gt; d.<br>Next'
assert html('Line one.\n\nLine two.') == 'Line one.<br><br>Line two.'
assert html('Level 0.5 dB. Next') == 'Level 0.5 dB.<br>Next'
assert html('Вкл.: копия. Выкл. Ничего.') == \
    'Вкл.: копия.<br>Выкл.<br>Ничего.'
print('child ok', flush=True)
'''


def test_info_tips_break_sentences_and_the_reset_hint_is_an_i(tmpdir):
    _child(_TIPS, tmpdir)
