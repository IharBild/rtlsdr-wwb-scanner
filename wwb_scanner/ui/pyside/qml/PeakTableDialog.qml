import QtQuick 2.12
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12
import GraphUtils 1.0

// View > Peak table: the strongest points of the scan chosen on the graph, with the level over the floor.
// A click on a row puts a marker there; "Copy as CSV" puts the table on the clipboard. Not modal.
AppDialog {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: root
    Theme { id: colours; dark: root.palette.window.hslLightness < 0.5 }
    property var spectrumGraph          // the scan chosen on the graph
    property bool scanRunning: false
    property int count: 10
    property var rows: []
    property string note: ''
    signal markRequested(real f, real y)

    title: qsTr("Peak table")
    modal: false
    closePolicy: Popup.CloseOnEscape
    parent: Overlay.overlay
    width: Math.min(440, parent ? parent.width - 20 : 440)
    height: Math.min(420, parent ? parent.height - 20 : 420)
    x: parent ? parent.width - width - 10 : 0
    y: parent ? parent.height - height - 10 : 0

    function refresh() {
        note = '';
        rows = spectrumGraph && !scanRunning ? spectrumGraph.peak_table(count) : [];
    }
    function overText(v) { return '+' + v.toFixed(1) + ' dB' }
    onOpened: refresh()
    onSpectrumGraphChanged: if (visible) refresh()
    onScanRunningChanged: if (visible) refresh()

    ColumnLayout {
        anchors.fill: parent
        spacing: 6
        Label { textFormat: Text.PlainText
            objectName: 'peakNote'
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: colours.muted
            text: root.scanRunning ? qsTr("A scan is running: the table comes when it ends.")
                  : root.rows.length === 0 ? qsTr("No peaks over the floor.") : qsTr("Click a row to put a marker there.")
        }
        ListView {
            id: list
            objectName: 'peakList'
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: root.rows
            delegate: ItemDelegate {
                objectName: 'peakRow'
                width: list.width
                height: 28
                text: ''
                onClicked: root.markRequested(modelData.f, modelData.y)
                Row {
                    anchors { verticalCenter: parent.verticalCenter; left: parent.left; leftMargin: 8 }
                    spacing: 12
                    Label { textFormat: Text.PlainText; width: 22; text: (index + 1); font.family: 'monospace'; font.pointSize: tsz.pt(9); color: colours.muted }
                    Label { textFormat: Text.PlainText; width: 110; text: modelData.f.toFixed(3) + ' ' + qsTr("MHz"); font.family: 'monospace'; font.pointSize: tsz.pt(9) }
                    Label { textFormat: Text.PlainText; width: 130; text: modelData.y.toFixed(1) + ' dBFS/Hz'; font.family: 'monospace'; font.pointSize: tsz.pt(9) }
                    Label { textFormat: Text.PlainText; text: root.overText(modelData.over); font.family: 'monospace'; font.pointSize: tsz.pt(9) }
                }
            }
        }
        RowLayout {
            Label { textFormat: Text.PlainText; Layout.fillWidth: true; text: root.note; color: colours.muted; elide: Text.ElideRight }
            Button {
                objectName: 'peakCopy'
                text: qsTr("Copy as CSV")
                enabled: root.rows.length > 0
                onClicked: {
                    root.spectrumGraph.copy_peaks_csv(root.count);
                    root.note = qsTr("Copied");
                }
            }
            Button { text: qsTr("Close"); onClicked: root.close() }
        }
    }
}
