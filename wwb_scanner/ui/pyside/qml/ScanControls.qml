// Copyright (c) 2019 Matthew Reid. Changed since 2026-11-04 by IharBild and contributors, see CHANGELOG.md.
// SPDX-License-Identifier: GPL-2.0-only
import QtQuick 2.12
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12
import WwbCompat 1.0
import GraphUtils 1.0

RowLayout {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: root
    // the mockup: gaps of 4, controls 26 high, the main button 36, edges 12
    spacing: grid.gap
    Theme { id: grid }
    property ScanConfig config
    property alias startFreq: startFreqInput.value
    property alias endFreq: endFreqInput.value
    property bool configReady: false
    property bool scanRunning: false
    property alias progress: progressBar.value
    // V23.1: what the program does after the last tile (empty while it reads tiles)
    property string phase: ''
    property string uiLanguage: 'eng'
    property real gainDb: -1        // < 0: not in dB (Airspy)
    readonly property string gainText: gainDb >= 0 ? qsTr("%1 dB").arg(gainDb.toFixed(1)) : ''
    readonly property alias stateText: stateLabel.text
    onUiLanguageChanged: Qt.callLater(function() {
        var i = presetCombo.currentIndex;
        rebuildPresetModel();
        presetCombo.currentIndex = i;
    })

    signal scannerState(bool state)
    signal openBands()
    property int passes: 1          // max hold: scans in a row
    property int passNow: 0
    signal passesChosen(int count)
    signal openDevice()
    signal openSettings()
    signal exportScan()
    signal rulesToggled(bool on)
    signal spursToggled(bool on)
    property bool showRules: true
    property bool showSpurs: false
    function toggleScan(){ scanButton.clicked(); }
    function pressStart(){ if (!root.scanRunning) scanButton.clicked(); }
    property bool canExport: false
    // measured, not fixed numbers: fonts differ between systems. The end of what
    // stands left of the spacer, plus the buttons right of it.
    readonly property real leftEnd: bandsBtn.x + bandsBtn.width
    readonly property real wideStart: Math.max(116, scanButton.implicitWidth)
    readonly property real startNeed: leftEnd + wideStart + maxHoldBtn.implicitWidth + 96
    // the three buttons need room; in a narrow window they stay in the File menu
    // counted with the plain word "Receiver": the gain on the button must never
    // push the tools away (it did with the wider fonts of Windows)
    readonly property real baseNeed: startNeed + plainReceiver.advanceWidth + receiverBtn.leftPadding
                                      + receiverBtn.rightPadding + 2 + settingsBtn.implicitWidth
                                      + exportBtn.implicitWidth + 15 + 14     // + the separator before Start
    // without the two switches the "..." button stands in the row: it needs its place too
    readonly property real moreWidth: grid.ctl + grid.gap
    readonly property real toolsNeed: baseNeed + moreWidth
    readonly property bool roomForTools: width >= toolsNeed
    // the two switches of the graph stand right of Bands; they go first when the window is narrow
    readonly property bool roomForSwitches: width >= baseNeed + (gainText !== '' ? gainWidth.advanceWidth : 0)
                                            + ruleBtn.implicitWidth + spurBtn.implicitWidth + 2 * grid.gap
    readonly property bool roomForGain: gainText !== '' && width >= toolsNeed + gainWidth.advanceWidth
    TextMetrics { id: plainReceiver; font: receiverBtn.font; text: qsTr("Receiver") }
    TextMetrics { id: gainWidth; font: receiverBtn.font; text: ' \u00b7 ' + root.gainText }
    // V18: several ranges chosen in Bands (JSON), '' = one range
    property string scanRanges: config ? config.scanRanges : ''
    property int rangeCount: {
        try { var r = JSON.parse(scanRanges); return r.length || 0; } catch (e) { return 0; }
    }

    onConfigChanged: {
        if (!config){
            return;
        }
        configUpdateCallback();
        root.configReady = true;
        config.configUpdate.connect(configUpdateCallback);
    }

    function configUpdateCallback(){
        if (root.startFreq != config.startFreq){
            root.startFreq = config.startFreq;
        }
        if (root.endFreq != config.endFreq){
            root.endFreq = config.endFreq;
        }
    }

    NumberInput {
        id: startFreqInput
        objectName: 'startFreqField'
        enabled: !root.scanRunning          // the range of a running scan is fixed
        name: qsTr("Start Freq")
        unit: qsTr("MHz")
        nameInside: true
        showHint: root.width >= 1000
        Layout.leftMargin: grid.margin - 8
        labelFontSize: 10
        fieldHeight: grid.ctl
        labelGap: grid.half
        leftPadding: 8; rightPadding: 8; topPadding: 0; bottomPadding: 0
        Layout.alignment: Qt.AlignBottom
        Layout.bottomMargin: (root.height - grid.ctl) / 2
        onSubmit: function(value) {
            // V22.15: clearing the ranges puts the old value of the config
            // back into the field, so the typed one is the signal's ``value``
            // V23.1: a field that only lost the focus sends its value too; that
            // cleared the chosen Bands ranges and the scan went over the whole span
            if (Math.abs(value - root.config.startFreq) < 1e-9){
                return;
            }
            root.config.scanRanges = '';
            root.config.startFreq = value;
        }
    }
    Label { textFormat: Text.PlainText
        text: '\u2013'                     // from - to: the two fields are one range
        opacity: 0.7
        horizontalAlignment: Text.AlignHCenter
        Layout.preferredWidth: grid.unit
        Layout.alignment: Qt.AlignBottom
        Layout.bottomMargin: (root.height - height) / 2
    }
    NumberInput {
        id: endFreqInput
        objectName: 'endFreqField'
        enabled: !root.scanRunning
        name: qsTr("End Freq")
        unit: qsTr("MHz")
        nameInside: true
        showHint: root.width >= 1000
        labelFontSize: 10
        fieldHeight: grid.ctl
        labelGap: grid.half
        leftPadding: 8; rightPadding: 8; topPadding: 0; bottomPadding: 0
        Layout.alignment: Qt.AlignBottom
        Layout.bottomMargin: (root.height - grid.ctl) / 2
        onSubmit: function(value) {
            // V22.15: clearing the ranges puts the old value of the config
            // back into the field, so the typed one is the signal's ``value``
            // V23.1: a field that only lost the focus sends its value too; that
            // cleared the chosen Bands ranges and the scan went over the whole span
            if (Math.abs(value - root.config.endFreq) < 1e-9){
                return;
            }
            root.config.scanRanges = '';
            root.config.endFreq = value;
        }
    }

    // V16: range presets (built-in + your own, remembered between runs)
    WwbSettings {
        id: presetSettings
        category: 'Scan Presets'
        property string custom: '[]'
        property int lastIndex: -1
    }
    // the upper limit of the chosen receiver: "All" ends there
    property real receiverMaxMHz: 1766
    onReceiverMaxMHzChanged: rebuildPresetModel()
    readonly property var builtinPresets: [
        [470, 700, 'UHF 470-700'], [470, 800, 'UHF 470-800'], [470, 1000, '470-1000'],
        [30, root.receiverMaxMHz, qsTr("All %1-%2").arg(30).arg(root.receiverMaxMHz)],
        [174, 240, 'VHF III 174-240'], [823, 865, qsTr("Mics %1-%2").arg(823).arg(865)],
        [1350, 1525, 'L-band 1350-1525']
    ]
    property var customPresets: []
    function loadCustom() {
        var stored = [];
        try { stored = JSON.parse(presetSettings.custom); } catch (e) { }
        // a damaged settings file: "null" or a list of something else broke the list of presets
        customPresets = (Array.isArray(stored) ? stored : []).filter(function(p) {
            return Array.isArray(p) && p.length === 2 && isFinite(p[0]) && isFinite(p[1]) && p[1] > p[0];
        });
        rebuildPresetModel();
        if (presetCombo.currentIndex < 0)
            presetCombo.currentIndex = 0;
    }
    // the language of the window changes the words of the list
    onBuiltinPresetsChanged: if (presetModel.count) rebuildPresetModel()
    function rebuildPresetModel() {
        var chosen = presetCombo.currentIndex;
        presetModel.clear();
        presetModel.append({'text': qsTr("Preset..."), 'lo': 0, 'hi': 0, 'custom': false});
        for (var i = 0; i < builtinPresets.length; i++)
            presetModel.append({'text': builtinPresets[i][2], 'lo': builtinPresets[i][0],
                                'hi': builtinPresets[i][1], 'custom': false});
        for (var j = 0; j < customPresets.length; j++)
            presetModel.append({'text': '* ' + customPresets[j][0] + '-' + customPresets[j][1],
                                'lo': customPresets[j][0], 'hi': customPresets[j][1], 'custom': true});
        if (chosen >= 0 && chosen < presetModel.count)
            presetCombo.currentIndex = chosen;
        syncPreset();
    }
    ListModel { id: presetModel }
    Component.onCompleted: loadCustom()

    // the list names a preset only while the range is that preset
    function syncPreset() {
        if (!root.config || presetModel.count === 0)
            return;
        function matches(i) {
            var it = presetModel.get(i);
            return it.hi > it.lo && Math.abs(it.lo - root.config.startFreq) < 1e-9
                   && Math.abs(it.hi - root.config.endFreq) < 1e-9;
        }
        var cur = presetCombo.currentIndex;
        var found = 0;
        if (root.rangeCount <= 1) {
            if (cur > 0 && cur < presetModel.count && matches(cur))
                return;
            for (var i = 1; i < presetModel.count && !found; i++)
                if (matches(i))
                    found = i;
        }
        presetCombo.currentIndex = found;
    }
    onStartFreqChanged: Qt.callLater(syncPreset)
    onEndFreqChanged: Qt.callLater(syncPreset)
    onRangeCountChanged: Qt.callLater(syncPreset)

    ComboBox {
        id: presetCombo
        objectName: 'presetCombo'
        Layout.preferredWidth: 128
        Layout.preferredHeight: grid.ctl
        leftPadding: 5              // with the 3 px of the style the text starts 8 px from the edge, as in the fields
        model: presetModel
        textRole: 'text'
        enabled: !root.scanRunning
        onActivated: function(index) {
            var it = presetModel.get(index);
            if (it.hi > it.lo && root.config) {
                root.config.scanRanges = '';
                root.config.startFreq = it.lo;
                root.config.endFreq = it.hi;
            }
            presetSettings.lastIndex = index;
        }
    }
    ToolButton {
        objectName: 'presetMenuButton'
        text: '\u22ee'
        Accessible.name: qsTr("Save the current range as a preset")
        padding: 2
        Layout.preferredWidth: grid.ctl
        Layout.preferredHeight: grid.ctl
        enabled: !root.scanRunning
        onClicked: presetMenu.open()
        FitMenu {
            id: presetMenu
            y: parent.height
            MenuItem {
                text: qsTr("Save the current range as a preset")
        onTriggered: {
            var lo = root.startFreq, hi = root.endFreq;
            for (var i = 0; i < customPresets.length; i++)
                if (customPresets[i][0] == lo && customPresets[i][1] == hi) return;
            var c = customPresets.slice();
            c.push([lo, hi]);
            presetSettings.custom = JSON.stringify(c);
            loadCustom();
            presetCombo.currentIndex = presetModel.count - 1;
        }
            }
            MenuItem {
                text: qsTr("Delete the selected own preset")
                enabled: presetCombo.currentIndex > 0 && presetModel.count > presetCombo.currentIndex
                         && presetModel.get(presetCombo.currentIndex).custom
        onTriggered: {
            var it = presetModel.get(presetCombo.currentIndex), c = [];
            for (var i = 0; i < customPresets.length; i++)
                if (!(customPresets[i][0] == it.lo && customPresets[i][1] == it.hi)) c.push(customPresets[i]);
            presetSettings.custom = JSON.stringify(c);
            loadCustom();
            presetCombo.currentIndex = 0;
        }
            }
        }
    }

    ToolSeparator { Layout.preferredWidth: grid.unit }

    // V18: bands of the systems + country rules
    ToolButton {
        id: bandsBtn
        background: ButtonOutline { control: bandsBtn }
        Layout.preferredHeight: grid.ctl
        Layout.preferredWidth: implicitWidth
        objectName: 'bandsButton'
        text: root.rangeCount > 1 ? qsTr("Bands: %1 ranges").arg(root.rangeCount) : qsTr("Bands...")
        enabled: !root.scanRunning
        highlighted: root.rangeCount > 1
        ToolTip.visible: hovered
        ToolTip.text: root.rangeCount > 1
                      ? qsTr("Next scan covers only the chosen system bands. Type a range or pick a preset to scan one range again.")
                      : qsTr("Choose your systems (Shure, Sennheiser) and the country: scan only their bands")
        onClicked: root.openBands()
    }
    // the switches of the graph: they were above it, away from the other tools
    ToolButton {
        id: ruleBtn
        background: ButtonOutline { control: ruleBtn }
        objectName: 'ruleToggle'
        Layout.preferredHeight: grid.ctl
        Layout.preferredWidth: implicitWidth
        visible: root.roomForSwitches
        text: (checked ? '\u2713 ' : '') + qsTr("Country rules")
        checkable: true
        checked: root.showRules
        ToolTip.visible: hovered
        ToolTip.text: qsTr("Show the rules of the country on the graph") + grid.keys(' (Ctrl+1)')
        onClicked: root.rulesToggled(checked)
    }
    ToolButton {
        id: spurBtn
        background: ButtonOutline { control: spurBtn }
        objectName: 'spurToggle'
        Layout.preferredHeight: grid.ctl
        Layout.preferredWidth: implicitWidth
        visible: root.roomForSwitches
        text: (checked ? '\u2713 ' : '') + qsTr("Hidden spurs")
        checkable: true
        checked: root.showSpurs
        ToolTip.visible: hovered
        ToolTip.text: qsTr("Show the marks of the spurs of the dongle that are hidden") + grid.keys(' (Ctrl+2)')
        onClicked: root.spursToggled(checked)
    }
    Item {
        Layout.fillWidth: true
        Layout.fillHeight: true
    }

    // V16: time left, from the progress so far
    property real scanStartMs: 0
    property string timeLeft: ''
    // the speed is counted from the first tile: the seconds the dongle takes
    // to start made a 14 s scan read "~1 min 13 s left"
    property real firstMs: 0
    property real firstProgress: 0
    onScanRunningChanged: {
        scanStartMs = scanRunning ? Date.now() : 0;
        timeLeft = '';
        firstMs = 0;
    }
    onProgressChanged: if (scanRunning) estimate(Date.now())
    function estimate(nowMs) {
        var p = root.progress;
        if (!(p > 0 && p < 1))
            return;
        if (firstMs <= 0) {
            firstMs = nowMs;
            firstProgress = p;
            return;
        }
        var el = (nowMs - firstMs) / 1000;
        if (el < 2 || p <= firstProgress || p <= 0.02)
            return;
        var left = Math.max(0, Math.round(el * (1 - p) / (p - firstProgress)));
        // V23.1: with units; before it was "0:01 left" for a minute while the
        // program worked after the last tile
        root.timeLeft = left >= 60
            ? qsTr("~%1 min %2 s left").arg(Math.floor(left / 60)).arg(left % 60)
            : qsTr("~%1 s left").arg(left);
    }
    Timer {
        interval: 1000
        repeat: true
        running: root.scanRunning
        onTriggered: root.estimate(Date.now())
    }
    Label { textFormat: Text.PlainText
        id: stateLabel
        objectName: 'scanStateLabel'
        // the text is shown once, on the bar of the scan (ScanProgress); this label only
        // holds it. It stood here too, beside Stop, and said the same.
        visible: false
        // the phase after the last tile; "Finishing" for the moment between
        text: root.phase ? root.phase : (root.progress >= 1 ? qsTr("Finishing...") : root.timeLeft)
        font.pointSize: tsz.pt(9)
        Layout.minimumWidth: 0
        Layout.maximumWidth: 380
        Layout.fillWidth: true
        elide: Text.ElideRight
        horizontalAlignment: Text.AlignRight
    }

    ProgressBar {
        id: progressBar
        visible: false          // the bar is over the graph (ScanProgress)
        // colours come from the window palette (accent); the hard-coded
        // green/grey did not fit the dark theme and failed in other styles
    }

    ToolSeparator { Layout.preferredWidth: grid.unit }

    ToolButton {
        id: receiverBtn
        background: ButtonOutline { control: receiverBtn }
        Layout.preferredHeight: grid.ctl
        Layout.preferredWidth: implicitWidth
        objectName: 'receiverButton'
        text: root.roomForGain ? qsTr("Receiver") + ' \u00b7 ' + root.gainText : qsTr("Receiver")
        visible: root.roomForTools
        enabled: !root.scanRunning
        onClicked: root.openDevice()
    }
    ToolButton {
        id: settingsBtn
        background: ButtonOutline { control: settingsBtn }
        Layout.preferredHeight: grid.ctl
        Layout.preferredWidth: implicitWidth
        objectName: 'scanSettingsButton'
        text: qsTr("Scan settings")
        visible: root.roomForTools
        enabled: !root.scanRunning
        onClicked: root.openSettings()
    }
    ToolButton {
        id: exportBtn
        background: ButtonOutline { control: exportBtn }
        Layout.preferredHeight: grid.ctl
        Layout.preferredWidth: implicitWidth
        objectName: 'exportButton'
        text: qsTr("Export")
        visible: root.roomForTools
        enabled: root.canExport
        onClicked: root.exportScan()
    }
    // Audit 09.12.2026: in a narrow window buttons left the bar without a sign
    ToolButton {
        id: moreBtn
        objectName: 'moreButton'
        background: ButtonOutline { control: moreBtn }
        text: '\u22ef'
        Accessible.name: qsTr("More tools")
        // never at the price of Start: in the narrowest window the File menu has it all
        visible: !root.roomForSwitches
                 && root.width >= root.leftEnd + scanButton.implicitContentWidth + 12 + 32 + root.moreWidth + 16
        Layout.preferredHeight: grid.ctl
        Layout.preferredWidth: grid.ctl
        onClicked: moreMenu.open()
        FitMenu {
            id: moreMenu
            y: parent.height
            MenuItem {
                text: qsTr("Export")
                visible: !root.roomForTools
                height: visible ? implicitHeight : 0
                enabled: root.canExport
                onTriggered: root.exportScan()
            }
            MenuItem {
                text: qsTr("Receiver")
                visible: !root.roomForTools
                height: visible ? implicitHeight : 0
                enabled: !root.scanRunning
                onTriggered: root.openDevice()
            }
            MenuItem {
                text: qsTr("Scan settings")
                visible: !root.roomForTools
                height: visible ? implicitHeight : 0
                enabled: !root.scanRunning
                onTriggered: root.openSettings()
            }
            MenuItem {
                text: qsTr("Country rules")
                checkable: true
                checked: root.showRules
                onTriggered: root.rulesToggled(checked)
            }
            MenuItem {
                text: qsTr("Hidden spurs")
                checkable: true
                checked: root.showSpurs
                onTriggered: root.spursToggled(checked)
            }
        }
    }
    ToolButton {
        id: maxHoldBtn
        background: ButtonOutline { control: maxHoldBtn }
        Layout.preferredHeight: grid.ctl
        // a list in the look of the mockup: 123 wide where there is room
        Layout.preferredWidth: root.width >= root.startNeed + 123 - implicitWidth ? Math.max(123, implicitWidth) : implicitWidth
        objectName: 'maxHoldButton'
        // in a narrow window it gives its place up, so that Start and Stop stay in sight
        visible: root.width >= root.leftEnd + root.wideStart + implicitWidth + 4 * grid.gap + grid.margin
        // while a scan runs the button says which pass it is (mockup)
        text: root.scanRunning || root.passNow > 0 ? qsTr("Pass %1 of %2").arg(Math.max(1, root.passNow)).arg(root.passes)
              : (root.passes > 1 ? qsTr("Max hold x%1").arg(root.passes) : qsTr("Max hold")) + '  \u25be'
        enabled: !root.scanRunning
        highlighted: root.passes > 1
        ToolTip.visible: hovered
        ToolTip.text: qsTr("Scan the same range several times and keep the highest level of every point: for transmitters that are not on all the time. Takes as many times longer.")
        onClicked: passMenu.open()
        Menu {
            id: passMenu
            y: parent.height
            Repeater {
                model: [1, 2, 3, 5, 10]
                MenuItem {
                    text: modelData === 1 ? qsTr("Off (one pass)") : qsTr("Passes: %1").arg(modelData)
                    checkable: true
                    checked: root.passes === modelData
                    onTriggered: {
                        root.passesChosen(modelData);
                        // a click toggles the mark: the item that is chosen already lost it
                        checked = Qt.binding(function() { return root.passes === modelData; });
                    }
                }
            }
        }
    }
    // the last button of the row, as in the mockup; a slip from Export must not hit it
    ToolSeparator { visible: root.roomForTools && maxHoldBtn.visible; Layout.preferredWidth: grid.unit }
    // one button: Start, and Stop while a scan runs
    Timer { id: justStarted; interval: 600 }        // a double click must not stop the scan
    Button {
        id: scanButton
        objectName: 'scanButton'
        text: root.scanRunning ? qsTr("Stop") : qsTr("Start")
        icon.name: root.scanRunning ? 'media-playback-stop' : 'media-playback-start'
        Layout.rightMargin: grid.margin
        // in a narrow window only as wide as its word, so it is not cut off
        Layout.preferredWidth: root.width >= root.startNeed ? root.wideStart
                                                            : implicitContentWidth + 12
        Layout.preferredHeight: grid.ctlLarge
        font.bold: true
        // the style (Fusion) lightens palette.button; white on that was 2.1-3.4:1.
        // A drawn background keeps the colour: white on both is >= 4.5:1.
        palette.buttonText: "#ffffff"
        background: Rectangle {
            implicitWidth: 100
            implicitHeight: grid.ctlLarge
            radius: 6
            readonly property color base: root.scanRunning ? "#dc2626" : "#2563eb"
            color: !scanButton.enabled ? Qt.rgba(base.r, base.g, base.b, 0.45)
                   : scanButton.down ? Qt.darker(base, 1.25) : base
            border.width: scanButton.visualFocus ? 2 : 1
            border.color: scanButton.visualFocus ? "#ffffff" : Qt.darker(base, 1.4)
        }
        onClicked: {
            if (!root.scanRunning) {
                // a number typed and not confirmed: F5 and a click leave the focus in the field
                startFreqInput.commit();
                endFreqInput.commit();
                justStarted.restart();
                root.scannerState(true);
            } else if (!justStarted.running) {
                root.scannerState(false);
            }
        }
    }
}
