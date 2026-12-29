import QtQuick 2.12
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12
import GraphUtils 1.0

// View > Changes since a scan (V23.6): the scan chosen on the graph against another one (scanner/compare.py): what
// appeared and what is gone. A click on a row puts the cursor there. Both scans are only read. Not modal.
AppDialog {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: root
    Theme { id: colours; dark: root.palette.window.hslLightness < 0.5 }
    readonly property Theme tokens: Theme { dark: root.palette.window.hslLightness < 0.5 }
    property var aids
    property var spectrumGraph          // the scan chosen on the graph
    property var graphs: function() { return []; }   // all scans of the graph (null: a deleted one)
    property bool scanRunning: false
    property var references: []         // the other scans
    property int scanCount: 0
    property var outcome: ({})
    property var rows: []
    signal markRequested(real f)

    title: qsTr("Changes since a scan")
    modal: false
    closePolicy: Popup.CloseOnEscape
    parent: Overlay.overlay
    width: Math.min(520, parent ? parent.width - 20 : 520)
    height: Math.min(460, parent ? parent.height - 20 : 460)
    x: parent ? parent.width - width - 10 : 0
    y: parent ? parent.height - height - 10 : 0

    function collect() {
        var keep = referenceBox.currentIndex >= 0 ? references[referenceBox.currentIndex] : null;
        var out = [], all = graphs();
        for (var i = 0; i < all.length; i++)
            if (all[i] && all[i] !== spectrumGraph)
                out.push(all[i]);
        references = out;
        referenceBox.model = out.map(function(g, i) { return (i + 1) + '. ' + g.name; });
        var at = out.indexOf(keep);
        referenceBox.currentIndex = at >= 0 ? at : out.length - 1;
        compare();
    }
    function compare() {
        var ref = referenceBox.currentIndex >= 0 ? references[referenceBox.currentIndex] : null;
        var got = aids && ref && spectrumGraph && !scanRunning
                  ? aids.changes(ref.spectrum, spectrumGraph.spectrum, [3, 6, 10][stepBox.currentIndex]) : {};
        outcome = got;
        var out = [], k;
        for (k = 0; got.appeared && k < got.appeared.length; k++)
            out.push({appeared: true, part: got.appeared[k]});
        for (k = 0; got.gone && k < got.gone.length; k++)
            out.push({appeared: false, part: got.gone[k]});
        rows = out;
    }
    function rangeText(p) {
        return p.hi - p.lo < 0.001 ? p.mhz.toFixed(3) : p.lo.toFixed(3) + '–' + p.hi.toFixed(3);
    }
    function summary() {
        if (scanRunning) return qsTr("A scan is running: the comparison comes when it ends.");
        if (references.length === 0) return qsTr("Keep two scans on the graph: the reference one and the one to check.");
        if (outcome.compared_mhz === undefined) return '';
        if (outcome.compared_mhz === 0) return qsTr("The two scans have no common frequencies.");
        var t = qsTr("Compared %1 MHz, not compared (no data in one of the scans) %2 MHz. Common shift of the levels removed: %3 dB.")
            .replace('%1', outcome.compared_mhz.toFixed(1)).replace('%2', outcome.not_compared_mhz.toFixed(1)).replace('%3', outcome.offset_db.toFixed(1));
        if (rows.length === 0) t += ' ' + qsTr("No changes over the step.");
        var more = (outcome.more_appeared || 0) + (outcome.more_gone || 0);
        if (more > 0) t += ' ' + qsTr("Not listed: %1 smaller changes.").replace('%1', more);
        return t;
    }
    onOpened: collect()
    onSpectrumGraphChanged: if (visible) collect()
    onScanRunningChanged: if (visible) collect()
    onScanCountChanged: if (visible) Qt.callLater(collect)

    ColumnLayout {
        anchors.fill: parent
        spacing: 6
        RowLayout {
            Label { textFormat: Text.PlainText; text: qsTr("Reference scan") }
            ComboBox {
                id: referenceBox
                objectName: 'changesReference'
                Layout.fillWidth: true
                Accessible.name: qsTr("Reference scan")
                onActivated: root.compare()
            }
            Label { textFormat: Text.PlainText; text: qsTr("Step") }
            ComboBox {
                id: stepBox
                objectName: 'changesStep'
                model: ['3 dB', '6 dB', '10 dB']
                currentIndex: 1
                Accessible.name: qsTr("Step")
                onActivated: root.compare()
            }
        }
        Label { textFormat: Text.PlainText
            objectName: 'changesNote'
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: root.tokens.muted
            text: root.summary()
        }
        Label { textFormat: Text.PlainText
            objectName: 'changesWarning'
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            visible: text.length > 0
            color: colours.warning
            text: (root.outcome.warnings || []).join(' ')
        }
        ListView {
            id: list
            objectName: 'changesList'
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: root.rows
            delegate: ItemDelegate {
                objectName: 'changesRow'
                width: list.width
                height: 28
                text: ''
                Accessible.name: kind.text + ' ' + where.text + ' ' + qsTr("MHz") + ' ' + by.text
                onClicked: root.markRequested(modelData.part.mhz)
                Row {
                    anchors { verticalCenter: parent.verticalCenter; left: parent.left; leftMargin: 8 }
                    spacing: 10
                    Label { textFormat: Text.PlainText; id: kind; objectName: 'changesKind'; width: 90; text: modelData.appeared ? qsTr("Appeared") : qsTr("Gone"); font.pointSize: tsz.pt(9); font.bold: modelData.appeared }
                    Label { textFormat: Text.PlainText; id: where; objectName: 'changesWhere'; width: 150; text: root.rangeText(modelData.part); font.family: 'monospace'; font.pointSize: tsz.pt(9) }
                    Label { textFormat: Text.PlainText; text: qsTr("MHz"); font.pointSize: tsz.pt(9); color: root.tokens.muted }
                    Label { textFormat: Text.PlainText; id: by; text: (modelData.part.delta_db > 0 ? '+' : '−') + Math.abs(modelData.part.delta_db).toFixed(0) + ' dB'; font.family: 'monospace'; font.pointSize: tsz.pt(9) }
                }
            }
        }
        Label { textFormat: Text.PlainText
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: root.tokens.muted
            font.pointSize: tsz.pt(9)
            text: qsTr("Gone does not mean free: a transmitter can be silent for a while. Compare scans made with the same antenna, gain and settings.")
        }
        RowLayout {
            Item { Layout.fillWidth: true }
            Button { text: qsTr("Refresh"); objectName: 'changesRefresh'; onClicked: root.collect() }
            Button { text: qsTr("Close"); onClicked: root.close() }
        }
    }
}
