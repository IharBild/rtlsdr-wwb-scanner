import QtQuick 2.12
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12
import GraphUtils 1.0

// View > Narrow check (V23.6): the dongle reads the markers, hidden spurs and weak peaks of the chosen scan again
// with narrow bins (scanner/recheck.py). A click on a row puts the cursor there. The scan is not changed. Not modal.
AppDialog {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: root
    readonly property Theme tokens: Theme { dark: root.palette.window.hslLightness < 0.5 }
    property var scanner
    property var spectrumGraph          // the scan chosen on the graph
    property var markers: []
    property bool scanRunning: false
    property var candidates: []
    readonly property bool busy: !!scanner && scanner.recheckRunning
    readonly property var rows: scanner ? scanner.recheckRows : []
    signal markRequested(real f)

    title: qsTr("Narrow check")
    modal: false
    closePolicy: Popup.CloseOnEscape
    parent: Overlay.overlay
    width: Math.min(640, parent ? parent.width - 20 : 640)
    height: Math.min(460, parent ? parent.height - 20 : 460)
    x: parent ? parent.width - width - 10 : 0
    y: parent ? parent.height - height - 10 : 0

    function collect() {
        candidates = spectrumGraph && !scanRunning ? spectrumGraph.narrow_candidates(markers) : [];
    }
    function run() {
        collect();
        scanner.narrowCheck(candidates);
    }
    function whyText(why) {
        return why === 'marker' ? qsTr("marker") : why === 'hidden' ? qsTr("hidden spur")
             : why === 'kept' ? qsTr("kept spur") : qsTr("weak peak")
    }
    function offsetText(hz) {
        if (hz === null || hz === undefined) return '';
        return (hz >= 0 ? '+' : '−') + (Math.abs(hz) / 1000).toFixed(2) + ' ' + qsTr("kHz");
    }
    function verdictText(row) {
        if (row.verdict === 'unmeasured')
            return qsTr("Not measured");
        var t = row.verdict === 'carrier' ? qsTr("Narrow carrier")
              : row.verdict === 'own' ? qsTr("Own spur of the dongle (likely)")
              : row.verdict === 'wide' ? qsTr("Wide or modulated signal") : qsTr("Nothing over the floor");
        if (row.own_too) t += ', ' + qsTr("beside the own spur");
        return t;
    }
    onOpened: collect()
    onSpectrumGraphChanged: if (visible) collect()
    onMarkersChanged: if (visible) collect()
    onScanRunningChanged: if (visible) collect()

    ColumnLayout {
        anchors.fill: parent
        spacing: 6
        Label { textFormat: Text.PlainText
            objectName: 'narrowNote'
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: root.tokens.muted
            text: root.scanRunning ? qsTr("A scan is running: check when it ends.")
                  : root.candidates.length === 0 ? qsTr("Nothing to check: make a scan or put a marker.")
                  : qsTr("%1 frequencies to read again: markers, hidden spurs, weak peaks. Keep the antenna and the transmitters as they were in the scan.").replace('%1', root.candidates.length)
        }
        Label { textFormat: Text.PlainText
            objectName: 'narrowStatus'
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            visible: text.length > 0
            text: root.scanner ? root.scanner.recheckText : ''
        }
        ListView {
            id: list
            objectName: 'narrowList'
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: root.rows
            delegate: ItemDelegate {
                objectName: 'narrowRow'
                width: list.width
                height: warn.visible ? 46 : 28
                text: ''
                Accessible.name: modelData.f.toFixed(3) + ' ' + qsTr("MHz") + ', ' + root.verdictText(modelData)
                onClicked: root.markRequested(modelData.f)
                Column {
                    anchors { verticalCenter: parent.verticalCenter; left: parent.left; leftMargin: 8 }
                    Row {
                        spacing: 10
                        Label { textFormat: Text.PlainText; width: 96; text: modelData.f.toFixed(3) + ' ' + qsTr("MHz"); font.family: 'monospace'; font.pointSize: tsz.pt(9) }
                        Label { textFormat: Text.PlainText; width: 88; text: root.whyText(modelData.why); font.pointSize: tsz.pt(9); color: root.tokens.muted }
                        Label { textFormat: Text.PlainText; objectName: 'narrowVerdict'; width: 250; elide: Text.ElideRight; text: root.verdictText(modelData); font.pointSize: tsz.pt(9) }
                        Label { textFormat: Text.PlainText; width: 74; text: root.offsetText(modelData.offset_hz); font.family: 'monospace'; font.pointSize: tsz.pt(9) }
                        Label { textFormat: Text.PlainText; text: modelData.over_db === null || modelData.over_db === undefined ? '' : '+' + modelData.over_db.toFixed(0) + ' dB'; font.family: 'monospace'; font.pointSize: tsz.pt(9) }
                    }
                    Label { textFormat: Text.PlainText
                        id: warn
                        visible: modelData.why === 'hidden' && modelData.verdict === 'carrier'
                        text: qsTr("Hidden in the scan and in the export: treat it as occupied.")
                        font.pointSize: tsz.pt(9)
                        font.bold: true
                    }
                }
            }
        }
        Label { textFormat: Text.PlainText
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: root.tokens.muted
            font.pointSize: tsz.pt(9)
            text: qsTr("Offset from the frequency of the point or of the spur; dB over the floor in bins of 300 Hz. A transmitter exactly on an own spur reads like the spur. The scan is not changed.")
        }
        RowLayout {
            Item { Layout.fillWidth: true }
            Button {
                objectName: 'narrowRun'
                text: qsTr("Check")
                enabled: !root.busy && !root.scanRunning && root.candidates.length > 0
                onClicked: root.run()
            }
            Button {
                objectName: 'narrowStop'
                text: qsTr("Stop")
                enabled: root.busy
                onClicked: root.scanner.stopNarrowCheck()
            }
            Button { text: qsTr("Close"); onClicked: root.close() }
        }
    }
}
