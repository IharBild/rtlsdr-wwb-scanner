"""The window: My frequencies from a WWB show, the intermodulation check and the
list of free frequencies (25.12.2026)."""
from tests.test_v2214_window import _child as _window_child
from tests.test_v2215_window import _child, _WINDOW
from tests.test_window_scan_aids import _WINDOW_AIDS

_CODE = _WINDOW + r'''
def items(name):
    # delegates of a Repeater are children of the item tree only
    return [o for o in below(win.contentItem()) if o.objectName() == name]

def one(name):
    got = named(name) or items(name)
    assert got, name
    return got[0]

def run(obj, code):
    expr = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(obj), obj, code)
    value = expr.evaluate()
    assert not expr.hasError(), expr.error().toString()
    value = qt.js_value(value[0] if isinstance(value, tuple) else value)
    return value.toVariant() if hasattr(value, 'toVariant') else value

own = [o for o in win.findChildren(QtCore.QObject) if o.property('title') == 'My frequencies'
       and o.metaObject().indexOfMethod('checkNow()') >= 0][0]
show = os.path.abspath('demo.shw')
with open(show, 'w') as f:
    f.write('<show><inventory><device><channel><channel_name>A</channel_name><frequency>500000</frequency>'
            '</channel><channel><channel_name>B</channel_name><frequency>501000</frequency></channel></device>'
            '</inventory><coordinated_data_root><mic_channels><freq_entry><value>499000</value>'
            '<context_role>7</context_role></freq_entry></mic_channels><compatibility_profile_settings>'
            '<profile><compat_profile><spacing freq_units="KHz"><ch_ch>300</ch_ch><imd_2t3o>100</imd_2t3o>'
            '</spacing></compat_profile></profile></compatibility_profile_settings></coordinated_data_root></show>')

run(own, 'settings.own = ""; settings.imSpacing = ""; open()')
pump(0.8)
# the program's own starting values
assert run(own, 'limits.ch_ch') == 350 and run(own, 'limits.imd_2t3o') == 200
boxes = dict((o.objectName(), o.property('value')) for o in below(win.contentItem())
             if o.objectName().startswith('spacing_'))
assert boxes == {'spacing_ch_ch': 350, 'spacing_imd_2t3o': 200, 'spacing_imd_2t5o': 0,
                 'spacing_imd_2t7o': 0, 'spacing_imd_2t9o': 0, 'spacing_imd_3t3o': 100}, boxes

run(own, 'importFile(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(show).toString()))
pump(0.8)
picker = one('ownPicker')
assert picker.property('opened'), one('ownNote').property('text')
assert one('ownGroup0').property('text') == 'Channels on the devices: 2'
assert one('ownGroup0').property('checked') and not one('ownGroup1').property('checked')
run(picker, 'setChecked(1, true)')
run(picker, 'accept()')
pump(0.5)
assert one('ownText').property('text') == '500.000 A\n501.000 B\n499.000\n'
assert one('ownNote').property('text') == 'Added: 3, already in the list: 0'
# the file brought its spacings
assert run(own, 'limits.ch_ch') == 300 and run(own, 'limits.imd_2t3o') == 100
assert one('spacing_imd_3t3o').property('value') == 0

run(own, 'checkNow()')
pump(0.3)
text = one('ownResult').property('text')
assert '499.000: 2T3O of 500.000 A and 501.000 B, 0 kHz' in text, text

# Cancel keeps nothing, OK keeps both
run(own, 'reject()')
pump(0.3)
assert run(own, 'settings.own') == '' and run(own, 'settings.imSpacing') == ''
run(own, 'open()')
pump(0.5)
run(own, 'addGroups([{items: [[600.0, "X"]]}], {})')
run(own, 'accept()')
pump(0.3)
assert run(own, 'settings.own') == '600.000 X\n'
assert json.loads(run(own, 'settings.imSpacing'))['ch_ch'] == 350
print('child ok', flush=True)
'''


def test_frequencies_from_a_show_and_their_intermodulation(tmpdir):
    _child(_CODE, tmpdir)


_SAVE = _WINDOW_AIDS[:_WINDOW_AIDS.index('# a scan 500-510 MHz')] + r'''
with open('scan.csv', 'w') as f:
    for i in range(41):
        mhz = 500 + 0.025 * i
        f.write('%.3f,%.1f\n' % (mhz, -50 if abs(mhz - 500.5) < 0.001 else -100))
js('chartWrapper.loadFromFile(%s)' % json.dumps(
    QtCore.QUrl.fromLocalFile(os.path.abspath('scan.csv')).toString()))
pump(1.0)
js('bandSettings.country = ""')
js('freeDialog.open()'); pump(0.5)
js('freeDialog.setThreshold(-80)'); pump(0.5)
button = [o for o in win.findChildren(QtCore.QObject) if o.objectName() == 'saveFree'][0]
assert button.property('enabled') and button.property('text') == 'Save for WWB...'
js('freeDialog.save(%s)' % json.dumps(QtCore.QUrl.fromLocalFile(os.path.abspath('free')).toString()))
pump(0.3)
with open('free.txt', 'rb') as f:
    got = f.read().decode('ascii').split('\n')
# 100 kHz of free air on both sides of each: 500.000-500.475 and 500.525-501.000 are free
assert got[0] == '500.100' and got[-2] == '500.900' and got[-1] == '', got
assert not [v for v in got if v and 500.375 < float(v) < 500.625], got
note = [o for o in win.findChildren(QtCore.QObject) if o.objectName() == 'saveNote'][0]
assert note.property('text') == '%d frequencies written to free.txt' % (len(got) - 1), note.property('text')
print('save ok', flush=True)
'''


def test_the_free_ranges_are_saved_as_a_list_for_wwb(tmpdir):
    r = _window_child(_SAVE, tmpdir)
    assert r.returncode == 0 and 'save ok' in r.stdout, (r.returncode, r.stdout[-2000:], r.stderr[-3000:])
