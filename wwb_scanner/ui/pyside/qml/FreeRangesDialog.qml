import QtQuick 2.0
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12
import WwbCompat 1.0

// Bands > Free ranges: a threshold on the graph and what stays under it.
// Not modal: the line on the graph is looked at while the number is changed.
AppDialog {
    id: root
    property var aids
    property var settings
    property var spectrumGraph          // the scan chosen on the graph
    property bool scanRunning: false
    property string uiLanguage: ''
    property real threshold: 0
    property bool hasThreshold: false
    property string reportText: ''
    property var spans: []              // [[lo, hi]] MHz, painted on the graph; their sum is "free"
    property var noRuleSpans: []        // the same for places without a rule of the country
    signal markRequested(real lo, real hi)
    property string saveNote: ''
    property alias thresholdField: levelBox
    property alias widthField: widthBox
    property var scan: spectrumGraph ? spectrumGraph.spectrum : null
    // Stitch mockups, stage 5: the threshold stays on the graph (a line and a row above it) after the
    // window is closed, until the cross of the row takes it off
    property bool pinned: false
    readonly property bool shown: hasThreshold && (opened || pinned)
    readonly property real freeMhz: {
        if (scanRunning || !hasThreshold)
            return -1;
        var total = 0;
        for (var i = 0; i < spans.length; i++)
            total += Math.max(0, spans[i][1] - spans[i][0]);
        return total;
    }

    title: qsTr("Free ranges")
    modal: false
    closePolicy: Popup.CloseOnEscape
    parent: Overlay.overlay
    // W-12: as wide as the rows of numbers and of buttons need (larger text), 400 at least
    readonly property real wanted: Math.max(400, Math.max(numbers.implicitWidth, buttons.implicitWidth)
                                            + leftPadding + rightPadding)
    width: Math.min(wanted, parent ? parent.width - 20 : wanted)
    height: Math.min(440, parent ? parent.height - 20 : 440)
    // beside the column of the scans, not over its cards (audit of the windows, D7); the head moves it
    property real reserveRight: 0
    margins: 6
    x: parent ? Math.max(6, parent.width - width - 10 - reserveRight) : 0
    y: parent ? parent.height - height - 10 : 0
    header: DialogHeader {
        title: root.title
        movable: true
        onDismiss: root.close()
        onMoved: function(dx, dy) {
            root.x = Math.max(6, Math.min(root.parent.width - root.width - 6, root.x + dx));
            root.y = Math.max(6, Math.min(root.parent.height - root.height - 6, root.y + dy));
        }
    }

    function suggest() {
        var t = scan ? aids.suggestThreshold(scan) : null;
        hasThreshold = t !== null && t !== undefined;
        if (hasThreshold) {
            threshold = Math.round(t);
            levelBox.value = threshold;
        }
        refresh();
    }
    function setThreshold(value) {
        threshold = value;
        levelBox.value = value;
        hasThreshold = true;
        refresh();
    }
    function hideThreshold() {
        pinned = false;
        hasThreshold = false;
        spans = [];
        noRuleSpans = [];
    }
    // a click on a line "518.000-520.000 (2000 kHz) ..." of the list puts the cursor of the graph there
    function goToLine(position) {
        var from = reportText.lastIndexOf('\n', position - 1) + 1;
        var m = /^(\d+\.\d{3})-(\d+\.\d{3}) \(/.exec(reportText.substring(from));
        if (m)
            markRequested(parseFloat(m[1]), parseFloat(m[2]));
    }
    function save(address) {
        saveNote = aids.saveFreeList(scan, threshold, widthBox.value, settings.country, address,
                                     saveFile.filterText);
    }
    function refresh() {
        saveNote = '';
        var open = opened || visible;
        if (!open && !pinned)
            return;
        if (scanRunning) {
            if (open)
                reportText = qsTr("A scan is running: the list comes when it ends.");
            spans = [];
            noRuleSpans = [];
            return;
        }
        if (open)
            reportText = aids.report(scan, threshold, widthBox.value, settings.country, settings.own);
        spans = hasThreshold ? aids.freeSpans(scan, threshold, widthBox.value, settings.country) : [];
        noRuleSpans = hasThreshold ? aids.noRuleSpans(scan, threshold, widthBox.value, settings.country) : [];
    }

    onOpened: {
        pinned = true
        if (hasThreshold)
            refresh();          // came back to its own threshold: keep what was set
        else
            suggest();
    }
    // a new scan gets its own threshold, also when the line stays on the graph with the window closed: one
    // kept from a scan made with more gain painted the transmitters of the next one as free (W-9)
    onScanChanged: if (visible || pinned) suggest()
    onScanRunningChanged: {
        if (!visible && !pinned) return;
        if (scanRunning) refresh(); else suggest();
    }
    onUiLanguageChanged: refresh()
    Connections {
        target: root.settings
        function onCountryChanged() { root.refresh() }
        function onOwnChanged() { root.refresh() }
    }

    ColumnLayout {
        anchors.fill: parent
        GridLayout {
            id: numbers
            columns: 3
            Label { textFormat: Text.PlainText; text: qsTr("Threshold, dBFS/Hz:") }
            IntBox {
                id: levelBox
                objectName: 'thresholdBox'
                Accessible.name: qsTr("Threshold, dBFS/Hz:")
                from: -250
                to: 0
                negativeOnly: true
                onValueModified: root.setThreshold(value)
            }
            Button {
                implicitHeight: 32
                text: qsTr("Suggest")
                onClicked: root.suggest()
            }
            Label { textFormat: Text.PlainText; text: qsTr("Narrowest range, kHz:") }
            IntBox {
                id: widthBox
                Accessible.name: qsTr("Narrowest range, kHz:")
                from: 25
                to: 20000
                stepSize: 25
                value: 200
                onValueModified: root.refresh()
            }
        }
        ScrollView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            TextArea {
                id: report
                background: FieldFrame { field: report }
                objectName: 'freeReport'
                Accessible.name: root.title
                readOnly: true
                selectByMouse: true
                wrapMode: TextEdit.Wrap
                text: root.reportText
                onReleased: if (selectedText === '') root.goToLine(cursorPosition)
            }
        }
        Label { textFormat: Text.PlainText
            objectName: 'saveNote'
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            visible: text !== ''
            text: root.saveNote
        }
        RowLayout {
            id: buttons
            Item { Layout.fillWidth: true }
            Button {
                implicitHeight: 32
                objectName: 'saveFree'
                text: qsTr("Save for WWB...")
                enabled: !!root.scan && root.hasThreshold && !root.scanRunning
                ToolTip.visible: hovered
                ToolTip.text: qsTr("Free ranges as a WWB inclusion list (.ils), occupied and not scanned ranges as exclusions (.fxl), or single frequencies (.txt)")
                onClicked: saveFile.open()
            }
            Button {
                implicitHeight: 32
                text: qsTr("Copy")
                onClicked: root.aids.copy(root.scanRunning ? root.reportText : root.aids.fullReport(
                                                 root.scan, root.threshold, widthBox.value, settings.country,
                                                 settings.own))
            }
            Button {
                implicitHeight: 32
                text: qsTr("Close")
                onClicked: root.close()
            }
        }
    }

    WwbFileDialog {
        id: saveFile
        title: qsTr("Save for WWB...")
        saveMode: true
        nameFilters: ['WWB inclusion list (*.ils)', 'WWB exclusions (*.fxl)', 'Frequency list (*.txt)']
        property var folderSettings: WwbSettings {
            category: 'Folder Preferences'
            property alias listFolder: saveFile.folder
        }
        onAccepted: root.save(String(saveFile.fileUrl))
    }
}
