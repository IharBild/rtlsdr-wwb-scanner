import QtQuick 2.0
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12
import WwbCompat 1.0
import DeviceConfig 1.0

Dialog {
    id: root
    objectName: 'deviceConfigPopup'
    title: qsTr("Device Settings")
    modal: true
    dim: true
    closePolicy: Popup.CloseOnEscape
    anchors.centerIn: Overlay.overlay
    width: Math.min(peer ? Math.max(implicitWidth, peer.implicitWidth) : implicitWidth,
                    Overlay.overlay ? Overlay.overlay.width - 16 : 100000)
    // one window, one height: both tabs use the same rule
    height: Overlay.overlay ? Math.min(720, Overlay.overlay.height - 16) : implicitHeight
    property var device
    property real deviceIndex
    property string deviceSerial
    // V20.8: the tested configuration (see FACTORY in scanner.py);
    // before: 2048 and 0 dB (30-37 dB less sensitive in 470-700 MHz)
    property real sampleRate: 2400
    property real gain: 33.8
    // V23: the Airspy Mini has its own values (the gain is an index, not dB);
    // sampleRate and gain above stay those of the RTL-SDR
    property string deviceDriver: 'rtlsdr'
    property real airspySampleRate: 6000
    property real airspyGain: 10
    readonly property bool airspy: isAirspy(root.device)
    // what the next scan uses
    readonly property real scanSampleRate: root.airspy ? root.airspySampleRate : root.sampleRate
    readonly property real scanGain: root.airspy ? root.airspyGain : root.gain

    function isAirspy(d){
        return !!d && d.driver === 'airspy';
    }

    onDeviceChanged:{
        // V22.14 (INFRA2-01): was device_list.device, which does not exist -
        // the chosen dongle was never stored
        var device = root.device;
        gainSelect.updateChoices();
        if (device) {
            root.deviceIndex = device.device_index;
            root.deviceSerial = device.device_serial;
            root.deviceDriver = root.isAirspy(device) ? 'airspy' : 'rtlsdr';
        }
    }

    WwbSettings {
        category: 'Device Config'
        property alias deviceIndex: root.deviceIndex
        property alias deviceSerial: root.deviceSerial
        property alias sampleRate: root.sampleRate
        property alias gain: root.gain
        property alias deviceDriver: root.deviceDriver
        property alias airspySampleRate: root.airspySampleRate
        property alias airspyGain: root.airspyGain
    }

    DeviceInfoList {
        id: device_list
        onDevicesChanged: {
            updateDeviceList();
        }
    }

    // V21.1 (audit D2): what the field accepts. kHz as before; a value below
    // 100 is taken as MHz ("2.4" was read as 2 kHz). The RTL2832U runs at
    // 225-300 and 900-3200 kHz; anything else leaves the old value.
    function parseSampleRate(text){
        var v = parseFloat(String(text).replace(',', '.'));
        if (!(v > 0))
            return NaN;
        if (v < 100)
            v = v * 1000;
        v = Math.round(v);
        if ((v >= 225 && v <= 300) || (v >= 900 && v <= 3200))
            return v;
        return NaN;
    }

    // V21.1 (audit D2): Cancel puts back what was set when the dialog opened
    property var atOpen: ({})
    // The other tab of this window. While one is switched to the other they
    // are one session: OK and Cancel are for both.
    property var peer: null
    property bool shared: false     // the session has been on both tabs
    property bool origin: true      // the tab the session started on
    property bool switching: false  // being opened by the other tab
    function toPeer(){
        if (!root.peer)
            return;
        if (!root.shared) {
            root.shared = root.peer.shared = true;
            root.origin = true;
            root.peer.origin = false;
            root.peer.beginSession();
        }
        root.peer.switching = true;
        root.close();
        root.peer.open();
    }
    function aboutToShowTab(){
        settingsHead.show();
        root.refreshDevices();
        if (root.switching) {
            root.switching = false;
            return;
        }
        root.shared = false;
        root.origin = true;
        if (root.peer)
            root.peer.shared = false;
        root.beginSession();
    }
    header: SettingsHeader {
        id: settingsHead
        title: root.title
        page: 0
        onOtherTab: root.toPeer()
    }
    onAboutToShow: root.aboutToShowTab()
    function beginSession(){
        root.atOpen = {'gain': root.gain, 'sampleRate': root.sampleRate, 'device': root.device,
                       'airspyGain': root.airspyGain, 'airspySampleRate': root.airspySampleRate};
        sampleRateField.text = root.sampleRate.toString();
        sampleRateNote.text = '';
    }
    function restoreAtOpen(){
        var o = root.atOpen;
        if (o.sampleRate !== undefined)
            root.sampleRate = o.sampleRate;
        if (o.airspySampleRate !== undefined)
            root.airspySampleRate = o.airspySampleRate;
        if (o.airspyGain !== undefined)
            root.airspyGain = o.airspyGain;
        // a receiver pulled out meanwhile is not brought back
        if (o.device !== undefined && o.device !== root.device && root.listed(o.device)){
            root.device = o.device;
            if (root.device)
                root.showDevice();
        }
        if (o.gain !== undefined)
            root.setRtlGain(o.gain);
        gainSelect.updateChoices();
        sampleRateField.text = root.sampleRate.toString();
    }

    // A receiver plugged in or swapped while the program runs: the list is read
    // again when this window or its list is opened and at Start (main.qml).
    // Not while a receiver is in use: reading the list opens the devices.
    property bool busy: false

    function refreshDevices(){
        if (root.busy)
            return;
        device_list.update_devices();
        root.followDevices();       // after both kinds have been listed
    }

    function listed(d){
        var devices = device_list.devices;
        for (var i=0;i<devices.length;i++){
            if (devices[i] === d)
                return true;
        }
        return false;
    }

    // the chosen receiver was pulled out and another one is there: use that one
    function followDevices(){
        var old = root.device;
        var devices = device_list.devices;
        if (!old || !devices.length || root.listed(old))
            return;
        var wasName = old.text, wasSerial = old.device_serial, wasAirspy = root.isAirspy(old);
        root.device = root.storedDevice(devices);
        root.showDevice();
        if (root.device.device_serial !== wasSerial || root.isAirspy(root.device) !== wasAirspy)
            device_list.note_switch(wasName, root.device.text);
    }

    // V20.6: "Suggest gain" in Scan settings (a gain of the chosen receiver)
    function setGain(g){
        if (root.isAirspy(root.device))
            root.airspyGain = g;
        else
            root.gain = g;
        showGain(g);
    }

    // V23: a gain of the RTL-SDR, whatever receiver is chosen
    function setRtlGain(g){
        root.gain = g;
        if (!root.isAirspy(root.device))
            showGain(g);
    }

    function showGain(g){
        var items = gainSelect.items;
        for (var i=0;i<items.length;i++){
            if (Math.abs(items[i] - g) < 0.05){
                gainSelect.value = i;
            }
        }
    }

    // V22.14 (INFRA2-01): the stored dongle - by its serial number, and of two
    // with one number the one at the stored index; else the first one
    function storedDevice(devices){
        var bySerial = null;
        for (var i=0;i<devices.length;i++){
            var d = devices[i];
            // V23: a dongle and an Airspy can have the same index
            if ((root.isAirspy(d) ? 'airspy' : 'rtlsdr') !== root.deviceDriver)
                continue;
            if (root.deviceSerial){
                if (d.device_serial != root.deviceSerial)
                    continue;
                if (d.device_index == root.deviceIndex)
                    return d;
                if (!bySerial)
                    bySerial = d;
            } else if (d.device_index == root.deviceIndex) {
                return d;
            }
        }
        if (bySerial)
            return bySerial;
        return devices.length ? devices[0] : null;
    }

    // the line of the list that shows root.device (a dongle that can not be
    // opened is not in the list: the line is not the device index)
    function showDevice(){
        for (var i=0;i<device_model.count;i++){
            if (root.device && device_model.get(i).device_index == root.device.device_index
                    && device_model.get(i).driver === (root.isAirspy(root.device) ? 'airspy' : 'rtlsdr')){
                device_select.currentIndex = i;
                return;
            }
        }
    }

    function updateDeviceList(){
        var devices = device_list.devices,
            device,
            data;
        device_model.clear();
        for (var i=0;i<devices.length;i++){
            device = devices[i];
            data = {
                'index':i,
                'device_index':device.device_index,
                'device_serial':device.device_serial,
                'driver':root.isAirspy(device) ? 'airspy' : 'rtlsdr',
                'text':device.text,
            };
            device_model.append(data);
        }
        if (!root.device) {
            var stored = root.storedDevice(devices);
            if (stored)
                root.device = stored;
        }
        root.showDevice();
    }

    ColumnLayout {
        anchors.fill: parent
        GroupBox {
            title: qsTr("Device Select")
            Layout.fillWidth: true
            // V21.1 (audit D2): the list showed "R828D - 0 (" only
            implicitWidth: 340
            ComboBox {
                id: device_select
                objectName: 'deviceSelect'
                editable: false
                textRole: 'text'
                anchors.fill: parent

                model: ListModel{
                    id: device_model
                }
                Connections {
                    target: device_select.popup
                    function onAboutToShow() { root.refreshDevices(); }
                }
                onActivated: {
                    var idx = device_select.currentIndex;
                    if (idx == -1){
                        // root.deviceIndex = -1
                        return;
                    } else {
                        root.device = device_list.devices[idx];
                    }
                }
            }
        }

        GroupBox {
            // V21.1 (audit D2): the value is kHz (the title said Msps)
            title: qsTr("Sample Rate (kHz)")
            RowLayout {
                // V23: the Airspy Mini has fixed sample rates
                ComboBox {
                    id: sampleRateList
                    objectName: 'sampleRateList'
                    visible: root.airspy
                    model: root.airspy ? root.device.sample_rates : []
                    currentIndex: {
                        var rates = sampleRateList.model;
                        for (var i=0;i<rates.length;i++){
                            if (Math.abs(rates[i] - root.airspySampleRate) < 0.5)
                                return i;
                        }
                        return -1;
                    }
                    onActivated: function(index) { root.airspySampleRate = sampleRateList.model[index]; }
                }
                TextField {
                    visible: !root.airspy
                    id: sampleRateField
                    objectName: 'sampleRateField'
                    inputMethodHints: Qt.ImhFormattedNumbersOnly
                    maximumLength: 6
                    text: root.sampleRate.toString()
                    onEditingFinished: {
                        var v = root.parseSampleRate(sampleRateField.text);
                        if (isNaN(v)) {
                            sampleRateNote.text = '225-300 or 900-3200 kHz';
                        } else {
                            root.sampleRate = v;
                            // V22.9 (external audit P3-14): above 2560 kHz the
                            // dongle drops samples and the levels are lower
                            sampleRateNote.text = v > 2560 ? qsTr("above 2560: samples may drop, levels lower") : '';
                        }
                        sampleRateField.text = root.sampleRate.toString();
                    }
                }
                Label {
                    id: sampleRateNote
                    objectName: 'sampleRateNote'
                    visible: !root.airspy
                    color: '#f59e0b'
                    font.pointSize: 9
                }
            }
        }

        GroupBox {
            title: root.airspy ? qsTr("Gain (index, not dB)") : qsTr("Gain")
            RowLayout {
            SpinBox {
                id: gainSelect
                property var items: [0]
                from: 0
                to: items.length-1
                signal updateChoices()

                onUpdateChoices:{
                    if (root.device){
                        var airspy = root.isAirspy(root.device);
                        var wanted = airspy ? root.airspyGain : root.gain;
                        gainSelect.items = root.device.gains;
                        // V20.8: the step of this tuner nearest to the wanted
                        // gain. An exact match was needed before: without it
                        // the box showed the first step and the scan used
                        // another value.
                        var best = -1, bestDiff = 1e9;
                        for (var i=0;i<gainSelect.items.length;i++){
                            var d = Math.abs(gainSelect.items[i] - wanted);
                            if (d < bestDiff){
                                bestDiff = d;
                                best = i;
                            }
                        }
                        if (best >= 0){
                            gainSelect.value = best;
                            if (bestDiff > 0.05){
                                if (airspy)
                                    root.airspyGain = gainSelect.items[best];
                                else
                                    root.gain = gainSelect.items[best];
                            }
                        }
                    }
                }

                textFromValue: function(value) {
                    return items[value].toString();
                }
                valueFromText: function(text) {
                    var items = gainSelect.items;
                    for (var i=0;i<items.length;i++){
                        if (items[i].toString() == text){
                            return i;
                        }
                    }
                    return gainSelect.value;
                }
                onValueModified: {
                    if (root.isAirspy(root.device))
                        root.airspyGain = gainSelect.items[gainSelect.value];
                    else
                        root.gain = gainSelect.items[gainSelect.value];
                }
            }
            InfoTip {
                // V20.7
                text: root.airspy ?
                      qsTr("Linearity gain of the Airspy Mini: an index from 0 to 21, not dB. Higher is more sensitive, but strong signals hit the limit of the converter sooner.") :
                      qsTr("Tuner gain (dB). Higher is more sensitive, but strong signals hit the limit of the 8-bit converter sooner. Scan settings > Suggest gain picks a step for the scan range; the floor calibration is valid only for the gain it was made at.")
            }
            }
        }
        // the window is as tall as the Scan settings tab
        Item { Layout.fillHeight: true }
    }

    footer: ButtonBox {}

    standardButtons: Dialog.Ok | Dialog.Cancel
    // the default action stands out; the buttons are as high as those of the bar
    Component { id: primaryBack; PrimaryBackground {} }
    function styleButtons() {
        var ok = standardButton(Dialog.Ok), cancel = standardButton(Dialog.Cancel);
        if (ok) {
            ok.implicitHeight = 32;
            ok.background = primaryBack.createObject(ok, {control: ok});
            ok.palette.buttonText = "#ffffff";
        }
        if (cancel) cancel.implicitHeight = 32
    }

    onAccepted:{
        if (root.shared) {
            root.peer.commitSettings();
            root.peer.gainAtOpen = -1;
            root.shared = root.peer.shared = false;
        }
        root.close();
    }
    onRejected:{
        // the tab opened later is undone first, so the older values win
        if (root.shared && root.origin)
            root.peer.undo();
        root.restoreAtOpen();       // V21.1
        if (root.shared && !root.origin)
            root.peer.undo();
        if (root.shared)
            root.shared = root.peer.shared = false;
        root.close();
    }

    Component.onCompleted: {
        styleButtons();
        device_list.update_devices();
    }
}
