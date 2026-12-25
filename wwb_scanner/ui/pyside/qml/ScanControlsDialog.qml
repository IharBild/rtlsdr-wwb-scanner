import QtQuick 2.0
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12
import ScanTools 1.0
import GraphUtils 1.0

AppDialog {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: root
    property ScanConfig config
    property ScannerInterface scanner
    property real sampleRate
    property alias samplesPerSweep: samplesPerSweepInput.value
    property alias sweepsPerScan: sweepsPerScanInput.value
    property alias sweepOverlapRatio: sweepOverlapRatioInput.value
    property alias windowType: windowCombo.textValue
    property alias windowSize: windowSizeInput.value
    property alias cleanRipple: cleanRippleSwitch.checked
    property alias cleanSpurs: cleanSpursSwitch.checked
    property alias cleanImages: cleanImagesSwitch.checked
    property alias markOverlaps: markOverlapsSwitch.checked
    property alias cleanFloor: cleanFloorSwitch.checked
    property alias autoGain: autoGainSwitch.checked
    property alias verifyPeaks: verifyPeaksSwitch.checked
    property alias bandGain: bandGainSwitch.checked
    title: qsTr("Scan settings")
    // a form that is taken over by OK: the graph behind it waits
    modal: true
    dim: true
    closePolicy: Popup.CloseOnEscape
    readonly property Theme tokens: Theme { dark: root.palette.window.hslLightness < 0.5 }

    function stateColor(st){
        return st === 'ok' ? '#3fb950' : (st === 'warn' ? '#d29922' : root.palette.mid);
    }
    readonly property string floorCalHelp: qsTr("Scan without antenna (about 3 minutes) that records the floor shape and the dongle's own tones. Valid only for the gain and sample rate it was made at: repeat it after changing the gain, the dongle or the driver.")
    readonly property string stepsCalHelp: qsTr("With the antenna connected (about 2 minutes): strong broadcast signals are read at every gain step, up and down. The real steps of a dongle differ from the nominal ones by up to 3-4 dB; Overload re-measuring uses the real ones.")
    readonly property string airspyStepsHelp: qsTr("The gain steps of the Airspy Mini are a table built into the program, measured on one Airspy Mini (24.12.2026). Overload re-measuring and the peak check use it; there is no calibration to make here.")
    function updateCalibrationText(){
        if (!root.scanner) {
            calibrationLbl.text = '';
            stepsLbl.text = '';
            dongleLbl.text = '';
            return;
        }
        var c = root.scanner.calibrationInfo();
        dongleLbl.text = c.dongleText || '';      // V22.4
        calibrationLbl.text = c.floorText;
        floorDot.state_ = c.floorState;
        floorTip.text = root.floorCalHelp + (c.floorTip ? '\n\n' + qsTr("Now: %1").arg(c.floorTip) : '');
        stepsLbl.text = c.stepsText;
        stepsDot.state_ = c.stepsState;
        stepsTip.text = root.deviceDriver === 'airspy' ? root.airspyStepsHelp :
                        root.stepsCalHelp + (c.stepsTip ? '\n\n' + qsTr("Now: %1").arg(c.stepsTip) : '');
    }

    // set in onScannerRunState; the gain steps button is bound to it
    property bool scanRunning: false
    Connections {
        target: root.scanner
        function onCalibrationChanged() { root.updateCalibrationText(); }
    }
    Connections {
        target: root.scanner
        // 'running' has no change signal for bindings: follow the run state
        function onScannerRunState() {
            calibrateBtn.enabled = !root.scanner.running;
            root.scanRunning = root.scanner.running;
            suggestGainBtn.enabled = !root.scanner.running;
            checkScaleBtn.enabled = !root.scanner.running && !root.scanner.scaleChecking;
        }
        // V23.2: the FM check of the frequency scale uses the dongle too
        function onScaleCheckChanged() {
            checkScaleBtn.enabled = !root.scanner.running && !root.scanner.scaleChecking;
        }
    }

    onWindowTypeChanged: {
        if (!root.windowType){
            return;
        }
        windowCombo.setFromString(root.windowType);
    }

    function getFreqResolution(){
        if (!root.scanner){
            return -1;
        }
        var fs = root.sampleRate,
            nfft = root.windowSize;
        if (!fs || !nfft){
            return -1;
        }
        var r = root.scanner.getFreqResolution(nfft, fs);
        freqResolutionLbl.value = r;
    }

    onScannerChanged: {
        root.sampleRate = Qt.binding(function(){ return root.scanner.sampleRate });
        getFreqResolution();
    }

    onSampleRateChanged: { getFreqResolution() }
    onWindowSizeChanged: { getFreqResolution() }

    // V20.8: the dialog is about 890 px tall and had no scrolling: on a
    // 1366x768 laptop (or 1080p with 125 % Windows scaling) the calibration
    // block and "Suggest gain" were cut off and could not be reached. Now it
    // is never taller than the window, the content scrolls, and it opens in
    // the middle of the window (it used to open in the top left corner).
    anchors.centerIn: Overlay.overlay
    // the same rule as the Receiver tab; the content scrolls
    height: Overlay.overlay ? Math.min(650, Overlay.overlay.height - 16) : 650
    width: Overlay.overlay ? Math.min(920, Overlay.overlay.width - 16) : 920

    Flickable {
        id: scroller
        objectName: 'scanSettingsScroller'
        anchors.fill: parent
        clip: true
        implicitWidth: 896
        implicitHeight: settingsColumn.implicitHeight
        contentWidth: width
        contentHeight: settingsColumn.implicitHeight
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {
            policy: scroller.contentHeight > scroller.height + 1 ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
        }

    // the two columns of the mockup; one column where the window is narrow
    GridLayout {
        id: settingsColumn
        readonly property bool two: scroller.width >= 800
        readonly property bool scrolls: scroller.contentHeight > scroller.height + 1
        width: scroller.width - (scrolls ? 16 : 0)
        columns: two ? 2 : 1
        columnSpacing: 12
        rowSpacing: 8

        ColumnLayout {
            Layout.alignment: Qt.AlignTop
            Layout.fillWidth: true
            Layout.preferredWidth: 100
            spacing: 8

        SettingsCard {
            objectName: 'sweepCard'
            title: qsTr("Sweep parameters")
            Layout.fillWidth: true

            ColumnLayout {
                anchors.fill: parent
                spacing: 8
                // V23.6 (UX-16): profiles; a profile sets samples, sweeps, overlap ratio and window size
                RowLayout {
                    spacing: 6
                    Label { text: qsTr("Profile"); color: root.tokens.muted; font.pointSize: tsz.pt(9) }
                    Repeater {
                        model: [{key: 'fast', name: qsTr("Fast")}, {key: 'standard', name: qsTr("Standard")},
                                {key: 'precise', name: qsTr("Precise")}]
                        Button {
                            id: profileBtn
                            objectName: 'profile' + modelData.key.charAt(0).toUpperCase() + modelData.key.slice(1)
                            // the profile in use is filled and has the accent line
                            background: ButtonOutline { control: profileBtn }
                            implicitWidth: Math.max(78, implicitContentWidth + leftPadding + rightPadding)
                            text: modelData.name
                            checkable: true
                            autoExclusive: false
                            checked: root.profileInUse(modelData.key)
                            onClicked: {
                                root.applyProfile(modelData.key);
                                // a click toggles the check mark: the profile in use stays marked
                                checked = Qt.binding(function() { return root.profileInUse(modelData.key) });
                            }
                        }
                    }
                    Item { Layout.fillWidth: true }
                }
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                NumberInput {
                    id: samplesPerSweepInput
                    name: qsTr("Samples per sweep")
                    isFloat: false
                    // limits of scanner/config.py (samples x sweeps per tile)
                    minimumValue: 8
                    maximumValue: 8388608
                    labelFontSize: tsz.pt(9)
                    padding: 0
                    Layout.fillWidth: true
                    Layout.preferredWidth: 100
                }
                NumberInput {
                    id: sweepsPerScanInput
                    name: qsTr("Sweeps per scan")
                    isFloat: false
                    minimumValue: 1
                    maximumValue: 100000
                    labelFontSize: tsz.pt(9)
                    padding: 0
                    Layout.fillWidth: true
                    Layout.preferredWidth: 100
                }
                NumberInput {
                    id: sweepOverlapRatioInput
                    name: qsTr("Sweep overlap ratio")
                    minimumValue: 0.01
                    maximumValue: 1
                    labelFontSize: tsz.pt(9)
                    padding: 0
                    Layout.fillWidth: true
                    Layout.preferredWidth: 100
                }
            }
            }
        }

        SettingsCard {
            objectName: 'windowCard'
            title: qsTr("Window parameters")
            Layout.fillWidth: true

            ColumnLayout {
                anchors.fill: parent
                spacing: 4
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    ComboBox {
                        id: windowCombo
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignBottom
                        property string textValue
                        // V22.6: three windows (wwb_scanner/scanner/windows.py); a
                        // window of an older version is shown (and used) as hann
                        model: ['hann', 'blackmanharris', 'flattop']
                        onTextValueChanged: { windowCombo.setFromString(windowCombo.textValue) }
                        // V23.6 (UX-8): the names of the windows start with a capital in the list
                        function capital(t) { return t ? t.charAt(0).toUpperCase() + t.slice(1) : '' }
                        displayText: capital(currentText)
                        delegate: ItemDelegate {
                            width: windowCombo.width
                            text: windowCombo.capital(modelData)
                            highlighted: windowCombo.highlightedIndex === index
                        }
                        // V22.14 (uiG2-02): a window chosen in the list was not
                        // saved, the scan went on with the old one
                        onActivated: function(index) {
                            windowCombo.textValue = windowCombo.textAt(index);
                        }
                        function setFromString(wname){
                            var idx = windowCombo.find(wname);
                            if (idx < 0) {
                                idx = windowCombo.find('hann');
                            }
                            windowCombo.currentIndex = idx;
                            return idx;
                        }
                    }
                    NumberInput {
                        id: windowSizeInput
                        name: qsTr("Window size")
                        isFloat: false
                        minimumValue: 8
                        maximumValue: 16384
                        labelFontSize: tsz.pt(9)
                        padding: 0
                        Layout.fillWidth: true
                        Layout.preferredWidth: 100
                        Layout.alignment: Qt.AlignBottom
                    }
                }
                Label {
                    id: freqResolutionLbl
                    Layout.fillWidth: true
                    property real value
                    property bool isEvenFreq: freqResolutionLbl.value*1e6 == parseInt(freqResolutionLbl.value*1e6)
                    // not by colour alone: a step that is not a whole number of Hz gets a mark
                    text: (freqResolutionLbl.isEvenFreq ? '' : '\u26a0 ')
                          + qsTr("Resolution: %1 kHz").arg(parseFloat((freqResolutionLbl.value * 1000).toFixed(3)).toString())
                    font.pointSize: tsz.pt(9)
                    elide: Text.ElideRight
                    states: [
                        State {
                            name: 'normal'
                            when: freqResolutionLbl.isEvenFreq
                            PropertyChanges { target: freqResolutionLbl; color: root.tokens.muted }
                        },
                        State {
                            name: 'critical'
                            when: !freqResolutionLbl.isEvenFreq
                            PropertyChanges { target: freqResolutionLbl; color: root.tokens.error }
                        }
                    ]
                }
            }
        }

        SettingsCard {
            objectName: 'calibrationCard'
            title: qsTr("Dongle calibrations")
            Layout.fillWidth: true

            ColumnLayout {
                anchors.fill: parent
                spacing: 4          // the result of a frequency check must fit without scrolling
                // V22.4: calibrations are kept per dongle (serial number)
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    Label {
                        id: dongleLbl
                        objectName: 'calDongleLbl'
                        Layout.fillWidth: true
                        font.pointSize: tsz.pt(9)
                        opacity: 0.8
                        elide: Text.ElideRight
                    }
                    Row {
                        // the ppm correction of this dongle, measured on cells (RTL-SDR only); in this row
                        // so that the tab still needs no scrolling
                        spacing: 2
                        Button {
                            id: measurePpmBtn
                            objectName: 'measurePpmButton'
                            enabled: root.scanner !== null && !root.scanRunning && !root.scanner.scaleChecking
                            text: qsTr("Measure ppm (4G/5G)")
                            onClicked: root.scanner.measureFrequencyError()
                        }
                        InfoTip {
                            anchors.verticalCenter: parent.verticalCenter
                            text: qsTr("Measures the frequency error of the receiver on 4G LTE and 5G cells (about a minute, antenna connected, near a window helps) and saves the correction for this receiver when two or more cells agree. From the next scan on the program shifts every frequency it tunes to by that amount (RTL-SDR and Airspy Mini alike). The error must be below 50 ppm.")
                        }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    Rectangle {
                        id: floorDot
                        objectName: 'floorCalDot'
                        property string state_: 'none'
                        width: 8; height: 8; radius: 4
                        color: root.stateColor(state_)
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0
                        RowLayout {
                            spacing: 4
                            Label { text: qsTr("Floor calibration"); font.pointSize: tsz.pt(9); font.bold: true }
                            InfoTip {
                                id: floorTip
                                text: ''
                            }
                        }
                        Label {
                            id: calibrationLbl
                            ToolTip.visible: truncated && hoverArea_calibrationLbl.containsMouse
                            ToolTip.text: text
                            MouseArea { id: hoverArea_calibrationLbl; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }
                            objectName: 'calibrationLabel'
                            property string tip
                            Layout.fillWidth: true
                            Layout.preferredWidth: 100
                            wrapMode: Text.Wrap
                            maximumLineCount: 2
                            elide: Text.ElideRight
                            font.pointSize: tsz.pt(9)
                            opacity: 0.85
                        }
                    }
                    Button {
                        id: calibrateBtn
                        objectName: 'calibrateButton'
                        text: qsTr("Calibrate...")
                        onClicked: calibrateConfirm.open()
                    }
                }
                Rectangle { Layout.fillWidth: true; height: 1; color: root.tokens.line }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    Rectangle {
                        id: stepsDot
                        objectName: 'gainStepsDot'
                        property string state_: 'none'
                        width: 8; height: 8; radius: 4
                        color: root.stateColor(state_)
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 0
                        RowLayout {
                            spacing: 4
                            Label { text: qsTr("Gain steps"); font.pointSize: tsz.pt(9); font.bold: true }
                            InfoTip {
                                id: stepsTip
                                text: ''
                            }
                        }
                        Label {
                            id: stepsLbl
                            ToolTip.visible: truncated && hoverArea_stepsLbl.containsMouse
                            ToolTip.text: text
                            MouseArea { id: hoverArea_stepsLbl; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.NoButton }
                            objectName: 'gainStepsLabel'
                            Layout.fillWidth: true
                            Layout.preferredWidth: 100
                            wrapMode: Text.Wrap
                            maximumLineCount: 2
                            elide: Text.ElideRight
                            font.pointSize: tsz.pt(9)
                            opacity: 0.85
                        }
                    }
                    Button {
                        // V20.5
                        id: calibrateGainsBtn
                        objectName: 'calibrateGainsButton'
                        // the gain step calibration does not exist for the Airspy
                        visible: root.deviceDriver !== 'airspy'
                        enabled: !root.scanRunning && root.deviceDriver !== 'airspy'
                        text: qsTr("Calibrate...")
                        onClicked: calibrateGainsConfirm.open()
                    }
                }
                Rectangle { Layout.fillWidth: true; height: 1; color: root.tokens.line }
                Flow {
                    Layout.fillWidth: true
                    spacing: 6
                    Row {
                        spacing: 2
                        Button {
                            // V20.6
                            id: suggestGainBtn
                            objectName: 'suggestGainButton'
                            text: qsTr("Suggest gain")
                            onClicked: root.suggestGain()
                            background: ButtonOutline { control: suggestGainBtn }
                        }
                        InfoTip {
                            anchors.verticalCenter: parent.verticalCenter
                            text: qsTr("Sets the gain in Device Settings for the scan range and the Overload switch, from a gain profile: for every band and gain step, how much sensitivity is lost and how many tiles clip. Overload on: the most sensitive step. Overload off: the most sensitive step at which at most 5 % of the tiles clip. The built-in profile was measured at one site (Warsaw); gain_survey.py --analyze makes one for yours.")
                        }
                    }
                    Row {
                        // V23.2: a separate check; it changes no setting and no scan
                        spacing: 2
                        Button {
                            id: checkScaleBtn
                            objectName: 'checkScaleButton'
                            text: qsTr("Check the frequency scale")
                            onClicked: root.scanner.checkFrequencyScale()
                            background: ButtonOutline { control: checkScaleBtn }
                        }
                        InfoTip {
                            anchors.verticalCenter: parent.verticalCenter
                            text: qsTr("Scans the FM band 87.5-108 MHz (about a minute, antenna connected, nothing is saved) and looks at where the centres of the strong stations lie against the 100 kHz channel grid of Europe. A wrong crystal setting of the dongle would put the whole scale off. It finds only a gross error (more than about 15 kHz), not a ppm drift, and says 'not checked' when there are fewer than 6 stations. It changes no settings and no scans.")
                        }
                    }
                }
                Label {
                    id: suggestGainLbl
                    objectName: 'suggestGainLabel'
                    Layout.fillWidth: true
                    // one slot with the result of a frequency check: the newer of the two is shown
                    visible: root.noteNewest || checkScaleLbl.text === ''
                    wrapMode: Text.Wrap
                    maximumLineCount: 2
                    elide: Text.ElideRight
                    font.pointSize: tsz.pt(9)
                    opacity: 0.85
                    text: root.suggestNote !== '' ? root.suggestNote : qsTr("Gain now: %1").arg(root.scanner ?
                          root.scanner.gainText(root.scanner.gain, root.deviceDriver) : '?')
                }
                Label {
                    id: checkScaleLbl
                    objectName: 'checkScaleLabel'
                    Layout.fillWidth: true
                    visible: text !== '' && !root.noteNewest
                    onTextChanged: if (text !== '') root.noteNewest = false
                    wrapMode: Text.Wrap
                    maximumLineCount: 3
                    elide: Text.ElideRight
                    font.pointSize: tsz.pt(9)
                    opacity: 0.85
                    text: root.scanner ? root.scanner.scaleCheckText : ''
                }
            }
        }
        }

        // V21.0: the Smoothing and Scaling groups were here (audit A4): both
        // changed the levels on the graph and in the exported files after
        // the scan had been saved.

        SettingsCard {
            id: cleanBox
            objectName: 'cleanScanBox'
            title: qsTr("Clean scan")
            Layout.alignment: Qt.AlignTop
            Layout.fillWidth: true
            Layout.fillHeight: settingsColumn.two
            Layout.preferredWidth: 100

            ColumnLayout {
                anchors.fill: parent
                spacing: 6

                // one column in three named groups; check boxes, as OK takes them over
                GridLayout {
                    Layout.fillWidth: true
                    columns: 2
                    columnSpacing: 8
                    rowSpacing: 0
                    Label {
                        Layout.columnSpan: 2
                        Layout.topMargin: 6
                        font.bold: true
                        color: root.tokens.accent
                        text: qsTr("Artefacts of the dongle")
                    }
                    BoxCheck {
                        id: cleanSpursSwitch
                        Layout.fillWidth: true
                        objectName: 'cleanSpursSwitch'
                        text: qsTr("Hide dongle's own spurs")
                    }
                    InfoTip {
                        text: qsTr("The dongle makes its own weak tones at multiples of 14.4 MHz (and at 480 MHz). A tone exactly there, only 75 kHz wide and not more than 20 dB above the floor is replaced by the level around it - on the graph and in the exported files. A stronger or wider signal on such a frequency stays and is marked: it may be a transmitter. The weak lines every 4.16 MHz that some laptops and USB set-ups add (not more than 7 dB) are hidden the same way. Below 31 MHz the dongle's own lines are those of the calibration without antenna at the same gain; a line is hidden up to 6 dB above its level there. With the flat-top window these tones are wider than 75 kHz and are not hidden. Off: nothing is hidden.")
                    }
                    BoxCheck {
                        id: cleanImagesSwitch
                        Layout.fillWidth: true
                        objectName: 'cleanImagesSwitch'
                        text: qsTr("Hide images of strong signals")
                    }
                    InfoTip {
                        text: qsTr("A strong carrier shows weak copies of itself 2.4 MHz and 28.8 MHz away. Off (default): such a copy stays in the scan and is only marked \"image?\" - a real weak signal there looks the same and must not disappear. On: it is replaced by the floor around it, on the graph and in the exported files.")
                    }
                    BoxCheck {
                        id: cleanRippleSwitch
                        Layout.fillWidth: true
                        objectName: 'cleanRippleSwitch'
                        text: qsTr("Remove tile ripple")
                    }
                    InfoTip {
                        text: qsTr("Every 2.4 MHz tile has a slightly uneven floor (about ±0.2 dB) that repeats every 0.775 MHz. It is measured from the scan itself and removed. No calibration needed.")
                    }
                    Label {
                        Layout.columnSpan: 2
                        Layout.topMargin: 6
                        font.bold: true
                        color: root.tokens.accent
                        text: qsTr("Level and overload")
                    }
                    BoxCheck {
                        id: cleanFloorSwitch
                        Layout.fillWidth: true
                        objectName: 'cleanFloorSwitch'
                        text: qsTr("Level the floor")
                    }
                    InfoTip {
                        text: qsTr("Without antenna the dongle's floor is not flat (a hump below 300 MHz, about 2 dB lower above 1 GHz). With a floor calibration made at the same gain the scan is levelled, so '3 dB over the floor' means the same in every band.")
                    }
                    BoxCheck {
                        id: autoGainSwitch
                        Layout.fillWidth: true
                        objectName: 'autoGainSwitch'
                        text: qsTr("Overload: re-measure with less gain")
                    }
                    InfoTip {
                        text: root.deviceDriver === 'airspy' ?
                              qsTr("Tiles where a strong signal comes near the limit of the converter are read again with a lower gain index and scaled back by the built-in gain steps. Levels near strong transmitters stay right instead of compressed; the scan takes a little longer.") :
                              qsTr("Tiles where a strong signal hits the limit of the 8-bit converter are read again at lower gain and scaled back by the real gain difference (Gain steps below). Levels near strong transmitters stay right instead of compressed; the scan takes a little longer.")
                    }
                    BoxCheck {
                        id: bandGainSwitch
                        Layout.fillWidth: true
                        objectName: 'bandGainSwitch'
                        text: qsTr("Own gain per band")
                    }
                    InfoTip {
                        text: qsTr("V22.7. A short probe before the scan (a few seconds) reads every band and raises the gain where the band is quiet enough, e.g. 560-700 MHz at 49.6 dB instead of 33.8 dB (up to ~8 dB more sensitive). The gain never goes below the gain of the scan. Only gains with a floor calibration are used. Levels are given at the gain of the scan (the real gain difference is subtracted), so a carrier keeps its level across band edges. The gains used are named in the status line and saved with the scan.")
                    }
                    Label {
                        Layout.columnSpan: 2
                        Layout.topMargin: 6
                        font.bold: true
                        color: root.tokens.accent
                        text: qsTr("Peak check")
                    }
                    BoxCheck {
                        id: verifyPeaksSwitch
                        Layout.fillWidth: true
                        objectName: 'verifyPeaksSwitch'
                        text: qsTr("Check peaks with less gain")
                    }
                    InfoTip {
                        text: qsTr("Two strong carriers (mics, IEMs next to the antenna) make false peaks in the dongle itself, at 2 f1 - f2 and 2 f2 - f1, even when nothing clips. After the scan, weaker narrow peaks there are read again with 10 dB less gain: a real signal keeps its level, a product of the dongle falls by about 20 dB. Products are marked \"dongle product\" and named in the status line; they stay in the scan and in the files. The check takes up to 15 % of the scan time (10 to 60 s); nothing is read when there are fewer than two strong carriers.")
                    }
                    BoxCheck {
                        id: markOverlapsSwitch
                        Layout.fillWidth: true
                        objectName: 'markOverlapsSwitch'
                        text: qsTr("Mark peaks seen by one tile only")
                    }
                    InfoTip {
                        text: qsTr("The scan is read in overlapping tiles, so every frequency is seen by 2-3 tiles. A real signal is in all of them; a spur or image made by the dongle itself often stands in one tile only. On: such a peak is named in the log and the status line (the scan and the files are not changed). Off (default). A packet transmitter that was on during one tile only is named too.")
                    }
                }


                Item { Layout.fillHeight: true }
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: note.implicitHeight + 16
                    radius: 6
                    color: root.tokens.card
                    border.color: root.tokens.line
                    Label {
                        id: note
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 8 }
                        wrapMode: Text.Wrap
                        font.pointSize: tsz.pt(9)
                        color: root.tokens.muted
                        text: qsTr("Peaks that are only marked stay in the scan and in the files.")
                    }
                }
            }
        }
    }
    }   // Flickable (V20.8)

    AppDialog {
        id: calibrateGainsConfirm
        objectName: 'calibrateGainsConfirm'
        title: qsTr("Calibrate gain steps")
        modal: true
        anchors.centerIn: Overlay.overlay
        width: 520
        footer: ButtonBox {}
        standardButtons: Dialog.Ok | Dialog.Cancel
        Label {
            width: calibrateGainsConfirm.availableWidth
            wrapMode: Text.Wrap
            text: qsTr("1. Keep the antenna CONNECTED: the real gain steps are measured on signals of the air (FM, DAB, TV, mobile).\n2. Your own transmitters may stay on, but not right next to the antenna.\n3. OK starts a short survey 30-1200 MHz and then reads the strongest tiles at every gain, up and down (about 2 minutes).\n\nAuto gain then scales re-measured tiles by the real steps of this dongle instead of the nominal ones. Repeat it after changing the dongle or the sample rate.")
        }
        onAccepted: {
            if (root.scanner.running)
                return;
            root.commitSettings();
            root.close();
            root.scanner.calibrateGains();
        }
    }

    AppDialog {
        id: calibrateConfirm
        objectName: 'calibrateConfirm'
        title: qsTr("Calibrate dongle")
        modal: true
        anchors.centerIn: Overlay.overlay
        width: 520
        footer: ButtonBox {}
        standardButtons: Dialog.Ok | Dialog.Cancel
        Label {
            width: calibrateConfirm.availableWidth
            wrapMode: Text.Wrap
            text: qsTr("1. Unscrew the antenna (leave the connector empty).\n2. If you can, switch off your own transmitters (IEM, mics).\n3. OK starts a scan 0.5-1766 MHz (about 3 minutes) with the current gain. It records the floor shape of this dongle.\n\nRepeat it when you change the gain or the dongle, or after a driver (DLL) update.")
        }
        onAccepted: {
            if (root.scanner.running)
                return;
            root.commitSettings();
            root.close();
            root.scanner.calibrate();
        }
    }

    // V23.1: back to the values the program was tested with. Changes the
    // fields only: Apply keeps them, Cancel drops them like any other field.
    // At the left of the footer (Stitch mockups).
    footer: ButtonBox {
        ownWords: false             // styleButtons
        leftPadding: resetRow.width + 24
        background: Rectangle {
            color: 'transparent'
            Rectangle { anchors { left: parent.left; right: parent.right; top: parent.top } height: 1; color: root.tokens.line }
            Row {
                id: resetRow
                x: 12
                anchors.verticalCenter: parent.verticalCenter
                spacing: 4
                ToolButton {
                    id: resetButton
                    objectName: 'resetButton'
                    text: qsTr("Reset to tested values")
                    enabled: !!root.scanner
                    onClicked: root.resetToTested()
                    background: ButtonOutline { control: resetButton }
                }
                InfoTip {
                    objectName: 'resetInfoTip'
                    anchors.verticalCenter: parent.verticalCenter
                    text: qsTr("Samples, sweeps, overlap and window go back to the values the program was tested with.")
                }
            }
        }
    }

    standardButtons: Dialog.Ok | Dialog.Cancel
    // the default action stands out; the buttons are as high as those of the bar
    Component { id: primaryBack; PrimaryBackground {} }
    function styleButtons() {
        var ok = standardButton(Dialog.Ok), cancel = standardButton(Dialog.Cancel);
        if (ok) {
            ok.implicitHeight = 32;
            ok.background = primaryBack.createObject(ok, {control: ok});
            ok.palette.buttonText = "#ffffff";
            // the words of the program, not of the system (Cancel was Russian in an English window)
            ok.text = Qt.binding(function() { return '\u2713  ' + qsTr("Apply settings") });
        }
        if (cancel) {
            cancel.implicitHeight = 32;
            cancel.text = Qt.binding(function() { return qsTr("Cancel") });
        }
    }

    // V20.6: gain step from the gain survey profile for the scan range and
    // the auto gain switch; main.qml puts it into Device Settings
    signal gainSuggested(real gain)
    // V21.1 (audit D2): the gain when the dialog opened; Cancel puts it back
    property real gainAtOpen: -1
    // what "Suggest gain" said; '': the label shows the gain of the next scan
    property string suggestNote: ''
    property bool noteNewest: false     // the suggestion came after the last frequency result
    onSuggestNoteChanged: root.noteNewest = root.suggestNote !== ''
    // V23: which receiver is chosen; a note about another one goes
    readonly property string deviceDriver: root.scanner && root.scanner.deviceInfo ?
                                           root.scanner.deviceInfo.driver : ''
    onDeviceDriverChanged: root.suggestNote = ''
    function suggestGain(){
        if (!root.scanner)
            return;
        var r = root.scanner.suggestGain(root.autoGain);
        if (r[0] >= 0) {
            if (root.gainAtOpen < 0)
                root.gainAtOpen = root.scanner.gain;
            root.gainSuggested(r[0]);
            root.suggestNote = qsTr("Set to %1").arg(r[1]);
            root.updateCalibrationText();       // its calibration (per gain)
        } else {
            root.suggestNote = r[1];
        }
        root.noteNewest = true;             // also when the text is the same as before
    }

    // V23.6: the values of the profile buttons (scanner/config.py PROFILES)
    readonly property var profiles: root.scanner ? root.scanner.scanProfiles() : ({})
    function applyProfile(key){
        var p = root.profiles[key];
        if (!p)
            return;
        root.samplesPerSweep = p.samplesPerSweep;
        root.sweepsPerScan = p.sweepsPerScan;
        root.sweepOverlapRatio = p.sweepOverlapRatio;
        root.windowSize = p.windowSize;
    }
    function profileInUse(key){
        var p = root.profiles[key];
        return !!p && root.samplesPerSweep === p.samplesPerSweep && root.sweepsPerScan === p.sweepsPerScan
               && Math.abs(root.sweepOverlapRatio - p.sweepOverlapRatio) < 1e-6 && root.windowSize === p.windowSize;
    }

    function resetToTested(){
        if (!root.scanner)
            return;
        var t = root.scanner.testedSettings();
        root.samplesPerSweep = t.samplesPerSweep;
        root.sweepsPerScan = t.sweepsPerScan;
        root.sweepOverlapRatio = t.sweepOverlapRatio;
        root.windowType = t.windowType;
        root.windowSize = t.windowSize;
    }

    function commitSettings(){
        config.samplesPerSweep = root.samplesPerSweep;
        config.sweepsPerScan = root.sweepsPerScan;
        config.sweepOverlapRatio = root.sweepOverlapRatio;
        config.windowType = root.windowType;
        config.windowSize = root.windowSize;
        config.cleanRipple = root.cleanRipple;
        config.cleanSpurs = root.cleanSpurs;
        config.cleanImages = root.cleanImages;
        config.markOverlaps = root.markOverlaps;
        config.cleanFloor = root.cleanFloor;
        config.autoGain = root.autoGain;
        config.verifyPeaks = root.verifyPeaks;
        config.bandGain = root.bandGain;
    }

    function reloadSettings(){
        if (!config){
            return;
        }
        root.samplesPerSweep = config.samplesPerSweep;
        root.sweepsPerScan = config.sweepsPerScan;
        root.sweepOverlapRatio = config.sweepOverlapRatio;
        root.windowType = config.windowType;
        root.windowSize = config.windowSize;
        root.cleanRipple = config.cleanRipple;
        root.cleanSpurs = config.cleanSpurs;
        root.cleanImages = config.cleanImages;
        root.markOverlaps = config.markOverlaps;
        root.cleanFloor = config.cleanFloor;
        root.autoGain = config.autoGain;
        root.verifyPeaks = config.verifyPeaks;
        root.bandGain = config.bandGain;
        root.updateCalibrationText();
    }

    onAccepted: {
        commitSettings();
        root.gainAtOpen = -1;
        if (root.shared)
            root.shared = root.peer.shared = false;
        root.close();
    }

    onRejected: {
        if (root.shared && root.origin)
            root.peer.restoreAtOpen();
        root.undo();
        if (root.shared && !root.origin)
            root.peer.restoreAtOpen();
        if (root.shared)
            root.shared = root.peer.shared = false;
        root.close();
    }
    function undo(){
        if (root.gainAtOpen >= 0) {
            // V21.1: a suggested gain was applied at once and stayed after Cancel
            root.gainSuggested(root.gainAtOpen);
            root.suggestNote = '';
        }
        root.gainAtOpen = -1;
        reloadSettings();
    }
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
        page: 1
        onOtherTab: root.toPeer()
        onDismiss: root.reject()
    }
    onAboutToShow: root.aboutToShowTab()
    function beginSession(){
        root.gainAtOpen = -1;
        reloadSettings();
    }
    Component.onCompleted: {
        styleButtons();
        reloadSettings();
    }
}
