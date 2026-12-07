"""Redesign stage 3: the Bands window has the systems on the left, the bands of
one system in the middle and the chosen bands with the plan on the right."""
from test_v2215_window import _child, _WINDOW

_CODE = _WINDOW + r'''
dialog = [o for o in win.findChildren(QtCore.QObject)
          if o.property('title') == 'Bands: your systems and the country'][0]

def run(code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(dialog), dialog, code)
    value = expr.evaluate()
    assert not expr.hasError(), expr.error().toString()
    return qt.js_value(value[0] if isinstance(value, tuple) else value)

from wwb_scanner import bands
families = []
for s in bands.SYSTEMS:
    name = '%s %s' % (s['maker'], s['system'])
    if name not in families:
        families.append(name)

run('settings.country = "PL"; settings.selected = "[]"')
run('open()')
pump(0.8)
# nothing chosen: the first system is shown, only its bands
assert run('rowCount') == len(bands.SYSTEMS)
assert run('families.count') == len(families)
assert run('family') == families[0]
first = sum(1 for s in bands.SYSTEMS if '%s %s' % (s['maker'], s['system']) == families[0])
assert run('shownBands.count') == first
assert run('pickedBands.count') == 0

run('showFamily("Shure BLX")')
pump(0.3)
assert run('shownBands.count') == 12 and run('shownBands.get(0).section') == 'Shure BLX'

run('setChosen("Shure|BLX|K3E", true)')
run('setChosen("Shure|PSM 300|S8", true)')
pump(0.3)
assert run('pickedBands.count') == 2 and run('info.count') == 2
counts = dict(run('(function(){var o = []; for (var i = 0; i < families.count; i++) '
                  'o.push([families.get(i).name, families.get(i).chosen]); return o;})()'))
assert counts['Shure BLX'] == 1 and counts['Shure PSM 300'] == 1 and counts['Shure PSM 900'] == 0

# the filter searches all systems and keeps the left list out of the way
run('filterText = "K3E"; fill()')
pump(0.3)
shown = run('(function(){var o = []; for (var i = 0; i < shownBands.count; i++) '
            'o.push(shownBands.get(i).band); return o;})()')
assert shown and all(b == 'K3E' for b in shown), shown
run('filterText = ""; fill()')
assert run('shownBands.count') == 12

# removing a band in the plan unticks it
run('setChosen(pickedBands.get(0).id, false)')
pump(0.3)
assert run('pickedBands.count') == 1 and run('info.count') == 1

# opened again: the first system that has a chosen band
run('setChosen("Shure|BLX|K3E", false); setChosen("Shure|PSM 300|S8", true)')
run('close()')
pump(0.3)
run('open()')
pump(0.8)
assert run('family') == 'Shure PSM 300'
run('close()')
print('child ok', flush=True)
'''


def test_stage3_bands_window(tmpdir):
    _child(_CODE, tmpdir)
