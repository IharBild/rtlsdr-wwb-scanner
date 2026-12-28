import QtQuick 2.12
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12
import GraphUtils 1.0

// View > Watch frequencies (V23.6): the dongle listens to My frequencies and the markers in turn until Stop
// (scanner/recheck.py). A row says whether there is a signal now, in how many rounds there was one and when it was
// seen last. Closing the window stops the watch. Not modal. Changes no scan and no setting.
AppDialog {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: root
    readonly property Theme tokens: Theme { dark: root.palette.window.hslLightness < 0.5 }
    property var scanner
    property var aids
    property var spectrumGraph          // the scan chosen on the graph: tells a frequency inside a broad signal
    property var markers: []
    property string ownText: ''
    property bool scanRunning: false
    property var candidates: []
    readonly property bool busy: !!scanner && scanner.watchRunning
    readonly property var rows: scanner ? scanner.watchRows : []
    signal markRequested(real f)

    title: qsTr("Watch frequencies")
    modal: false
    closePolicy: Popup.CloseOnEscape
    parent: Overlay.overlay
    width: Math.min(640, parent ? parent.width - 20 : 640)
    height: Math.min(460, parent ? parent.height - 20 : 460)
    x: parent ? parent.width - width - 10 : 0
    y: parent ? parent.height - height - 10 : 0

    function collect() {
        candidates = aids ? aids.watchList(ownText, markers, spectrumGraph ? spectrumGraph.spectrum : null) : [];
    }
    function start() {
        collect();
        scanner.watchFrequencies(candidates);
    }
    function stateText(row) {
        if (row.verdict === 'unmeasured')
            return qsTr("Not measured");
        if (row.busy) {
            var t = row.verdict === 'wide' ? qsTr("Wide or modulated signal") : qsTr("Signal");
            return row.over_db === null || row.over_db === undefined ? t : t + ' +' + row.over_db.toFixed(0) + ' dB';
        }
        return row.verdict === 'own' ? qsTr("Own spur of the dongle (likely)") : qsTr("Quiet");
    }
    function historyText(row) {
        return qsTr("in %1 of %2 rounds").replace('%1', row.seen).replace('%2', row.passes);
    }
    function lastText(row) {
        if (!row.last_seen || row.busy) return '';
        return qsTr("last at %1").replace('%1', Qt.formatTime(new Date(row.last_seen * 1000), 'HH:mm:ss'));
    }
    onOpened: collect()
    onClosed: if (scanner) scanner.stopWatch()
    onSpectrumGraphChanged: if (visible) collect()
    onMarkersChanged: if (visible) collect()
    onOwnTextChanged: if (visible) collect()

    ColumnLayout {
        anchors.fill: parent
        spacing: 6
        Label { textFormat: Text.PlainText
            objectName: 'watchNote'
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: root.tokens.muted
            text: root.scanRunning ? qsTr("A scan is running: watch when it ends.")
                  : root.candidates.length === 0 ? qsTr("Nothing to watch: write frequencies in Bands > My frequencies or put a marker.")
                  : qsTr("%1 frequencies: My frequencies and markers. Each is listened to for 0.1 s a round; a signal shorter than a round can be missed.").replace('%1', root.candidates.length)
        }
        Label { textFormat: Text.PlainText
            objectName: 'watchStatus'
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            visible: text.length > 0
            text: !root.scanner ? ''
                  : root.busy && root.scanner.watchRound > 0 ? qsTr("A round takes %1 s.").replace('%1', root.scanner.watchRound.toFixed(1))
                  : root.scanner.watchText
        }
        ListView {
            id: list
            objectName: 'watchList'
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            // the number of rows, not the rows: a new round must not rebuild the list and move it back to the top
            model: root.rows.length
            delegate: ItemDelegate {
                objectName: 'watchRow'
                readonly property var row: root.rows[index] || ({f: 0, name: '', busy: false, seen: 0, passes: 0})
                width: list.width
                height: 28
                text: ''
                Accessible.name: row.f.toFixed(3) + ' ' + qsTr("MHz") + ' ' + row.name + ', ' + root.stateText(row)
                onClicked: root.markRequested(row.f)
                Rectangle {
                    objectName: 'watchAlert'
                    anchors.fill: parent
                    visible: parent.row.busy === true || parent.row.verdict === 'unmeasured' 
                    color: root.tokens.error
                    opacity: 0.25
                }
                Row {
                    anchors { verticalCenter: parent.verticalCenter; left: parent.left; leftMargin: 8 }
                    spacing: 10
                    Label { textFormat: Text.PlainText; width: 96; text: row.f.toFixed(3) + ' ' + qsTr("MHz"); font.family: 'monospace'; font.pointSize: tsz.pt(9) }
                    Label { textFormat: Text.PlainText; width: 90; elide: Text.ElideRight; text: row.name; font.pointSize: tsz.pt(9) }
                    Label { textFormat: Text.PlainText; objectName: 'watchState'; width: 180; elide: Text.ElideRight; text: root.stateText(row); font.pointSize: tsz.pt(9); font.bold: row.busy === true }
                    Label { textFormat: Text.PlainText; width: 100; text: root.historyText(row); font.pointSize: tsz.pt(9); color: root.tokens.muted }
                    Label { textFormat: Text.PlainText; text: root.lastText(row); font.pointSize: tsz.pt(9); color: root.tokens.muted }
                }
            }
        }
        Label { textFormat: Text.PlainText
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: root.tokens.muted
            font.pointSize: tsz.pt(9)
            text: qsTr("A TV multiplex that is there from the start is known only from a scan: make one first. A transmitter exactly on an own spur reads like the spur. Closing this window stops the watch.")
        }
        RowLayout {
            Item { Layout.fillWidth: true }
            Button {
                objectName: 'watchStart'
                text: qsTr("Start")
                enabled: !!root.scanner && !root.scanner.recheckRunning && !root.scanRunning && root.candidates.length > 0
                onClicked: root.start()
            }
            Button {
                objectName: 'watchStop'
                text: qsTr("Stop")
                enabled: root.busy
                onClicked: root.scanner.stopWatch()
            }
            Button { text: qsTr("Close"); onClicked: root.close() }
        }
    }
}
