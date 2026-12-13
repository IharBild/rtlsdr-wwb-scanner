"""Modernisation of the window after the Stitch mockups (13.12.2026), stage 1.

Three things the mockups show and the window did not:
  * the card "Overload" has a way on: a button that opens the gain settings;
  * the heading "To check" says how many cards there are;
  * the receiver, its sample rate and its gain (with the unit of that receiver:
    an index for the Airspy, dB for the RTL-SDR) are always in the status bar.
The mockups' "+45 dB" for index 21 is NOT taken over: the gain index of the Airspy
is not a dB value (audit v5, E1).
"""
import os
import re

from test_v2215_window import _child, _WINDOW

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QML = os.path.join(ROOT, 'wwb_scanner', 'ui', 'pyside', 'qml')


def _text(name):
    with open(os.path.join(QML, name), encoding='utf-8') as f:
        return f.read()


def test_the_receiver_chip_never_shows_a_gain_in_db_for_an_index():
    chip = _text('ReceiverChip.qml')
    # the text of the gain comes ready from the profile of the receiver (unit included):
    # the chip only shows it, main.qml asks the scanner for it
    assert not re.search(r'\bdB\b', re.sub(r'//.*', '', chip).replace('qsTr', '')), \
        'a unit written by hand would be wrong for one of the receivers'
    main = _text('main.qml')
    assert 'ReceiverChip' in main and 'scanner.gainText(' in main


_CODE = _WINDOW + r'''
d = str(ui_main.QML_PATH)
comp = QtQml.QQmlComponent(engine)
comp.setData(b"""
import QtQuick 2.12
Item {
    id: host
    property alias remarks: r
    property int deviceOpened: 0
    property int shown: 0
    ScanRemarks {
        id: r
        width: 300
        summary: ({state: 'remarks', when: 0, remarks: [
            {kind: 'unmeasurable', level: 'error', spans: [[470.0, 472.0]], freqs: [], db: 0, count: 0, text: ''},
            {kind: 'one_tile', level: 'warning', spans: [], freqs: [421.425], db: 0, count: 1, text: ''}]})
        onOpenDevice: host.deviceOpened += 1
        onShowSpan: host.shown += 1
    }
}
""", QtCore.QUrl.fromLocalFile(d + '/probe.qml'))
host = comp.create()
assert host is not None, comp.errors()
pump(0.5)
# items of a Repeater are children of the drawn tree, not of the objects
find = lambda n: [i for i in below(host) if i.objectName() == n] or host.findChildren(QtCore.QObject, n)

# the heading counts the cards
badge = find('remarksCount')
assert badge and badge[0].property('text') == '2', badge and badge[0].property('text')

# only the card about the overload has the way on: the gain settings
gain = find('remarkGain_unmeasurable')
assert gain and gain[0].property('visible'), 'no gain button on the Overload card'
other = find('remarkGain_one_tile')
assert not other or not other[0].property('visible'), 'a card without a gain cause got the gain button'
gain[0].clicked.emit()
pump(0.2)
assert host.property('deviceOpened') == 1, host.property('deviceOpened')
assert host.property('shown') == 0

# the receiver chip: name, rate, gain of the receiver in its own unit; a click opens the device settings
chip = named('receiverChip')
assert chip, 'no receiver chip in the status bar'
chip = chip[0]
chip.setProperty('name', 'Airspy Mini')
chip.setProperty('rateKhz', 6000)
chip.setProperty('gain', 'index 21')
pump(0.2)
text = chip.property('text')
assert text == 'Airspy Mini · 6000 kHz · index 21', text
chip.setProperty('name', '')
pump(0.2)
assert chip.property('text') == 'No receiver found yet', chip.property('text')
print('child ok', flush=True)
'''


def test_overload_card_action_count_and_receiver_chip(tmpdir):
    _child(_CODE, tmpdir)
