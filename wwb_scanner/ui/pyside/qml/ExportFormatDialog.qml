import QtQuick 2.12
import QtQuick.Controls 2.12
import QtQuick.Layouts 1.11
import WwbCompat 1.0
import GraphUtils 1.0

// The first step of the export (Stitch mockups, 13.12.2026): the format as a card, the recommended
// one marked, the raw data apart, and what the scan is. The next step is the file dialog, which then
// holds this one format only. Not here, on purpose: "only what the country allows" and "without hidden
// spurs" (the export has no such option, they would change the data of the file) and a file size
// (not known).
AppDialog {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: root
    objectName: 'exportFormatDialog'
    // {points, lo, hi, stepKhz} of the scan (graph.exportSummary())
    property var summary: ({})
    property bool scanHidden: false
    property bool darkUi: true
    // the name filter of the file dialog that belongs to the chosen card
    property string selected: remembered.lastFilter
    signal chosen(string filter)
    // dB added to the levels of the files for WWB (not WSM, not NumPy); remembered
    property int levelOffset: remembered.levelOffset

    readonly property var coordFormats: [
        {key: 'sdb3', filter: 'Shure WWB 7 (*.sdb3)', name: 'Shure WWB 7', ext: '.sdb3',
         note: qsTr("WWB 6.14+ / WWB 7"), recommended: true},
        {key: 'sdb2', filter: 'Shure WWB native (*.sdb2)', name: 'Shure WWB native', ext: '.sdb2',
         note: qsTr("Native format of earlier WWB versions"), recommended: false},
        {key: 'sdb', filter: 'Shure WWB XML (*.sdb)', name: 'Shure WWB XML', ext: '.sdb',
         note: qsTr("XML file for WWB"), recommended: false},
        {key: 'wsm', filter: 'Sennheiser WSM CSV (*.csv)', name: 'Sennheiser WSM', ext: '.csv',
         note: qsTr("Wireless Systems Manager"), recommended: false},
        {key: 'csv', filter: 'Shure WWB CSV (*.csv)', name: 'Shure WWB CSV', ext: '.csv',
         note: qsTr("Table of frequency (kHz) and level"), recommended: false}
    ]
    readonly property var rawFormats: [
        {key: 'npz', filter: 'Numpy Files (*.npz)', name: 'NumPy', ext: '.npz',
         note: qsTr("The scan as arrays, for Python and other scripts"), recommended: false}
    ]
    readonly property var all: coordFormats.concat(rawFormats)
    function extOf(filter) {
        for (var i = 0; i < all.length; i++)
            if (all[i].filter === filter)
                return all[i].ext;
        return '';
    }
    // an unknown stored filter falls back to the recommended format
    function valid(filter) { return extOf(filter) !== ''; }

    title: qsTr("Export scan")
    modal: true
    anchors.centerIn: Overlay.overlay
    width: Math.min(600, (parent ? parent.width : 700) - 40)
    header: DialogHeader {
        title: root.title
        onDismiss: root.reject()
    }
    closePolicy: Popup.CloseOnEscape

    property alias offsetField: offsetBox

    // the last format is remembered
    WwbSettings {
        id: remembered
        category: 'Export format'
        property string lastFilter: 'Shure WWB 7 (*.sdb3)'
        property int levelOffset: 0
    }
    Component.onCompleted: if (!valid(selected)) selected = 'Shure WWB 7 (*.sdb3)'
    Theme { id: colours; dark: root.darkUi }

    contentItem: ColumnLayout {
        spacing: 8
        Label { textFormat: Text.PlainText
            text: qsTr("Format for coordination")
            font.bold: true
        }
        GridLayout {
            Layout.fillWidth: true
            columns: 2
            columnSpacing: 8
            rowSpacing: 8
            Repeater {
                model: root.coordFormats
                ExportFormatCard {
                    Layout.columnSpan: index === root.coordFormats.length - 1 ? 2 : 1
                    Layout.preferredWidth: index === root.coordFormats.length - 1 ? 560 : 276
                    fmt: modelData; chosen: root.selected; darkUi: root.darkUi
                    onPicked: function(f) { root.selected = f }
                }
            }
        }
        Label { textFormat: Text.PlainText
            Layout.topMargin: 8
            text: qsTr("Raw data for analysis")
            font.bold: true
        }
        Repeater {
            model: root.rawFormats
            ExportFormatCard { fmt: modelData; chosen: root.selected; darkUi: root.darkUi; onPicked: function(f) { root.selected = f } }
        }
        RowLayout {
            spacing: 8
            Label { textFormat: Text.PlainText
                text: qsTr("Level correction for WWB, dB")
            }
            IntBox {
                id: offsetBox
                objectName: 'levelOffset'
                from: -100
                to: 100
                value: root.levelOffset
                Accessible.name: qsTr("Level correction for WWB, dB")
                onValueModified: {
                    root.levelOffset = value;
                    remembered.levelOffset = value;
                }
            }
        }
        // W-14: a hidden scan is exported all the same
        Label { textFormat: Text.PlainText
            objectName: 'exportHiddenNote'
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: colours.warning
            visible: root.scanHidden
            text: qsTr("This scan is hidden on the graph; it is the one that is exported")
        }
        // W-3: the correction stays from the last export, perhaps another event: said before the file is written
        Label { textFormat: Text.PlainText
            objectName: 'levelOffsetNote'
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: colours.warning
            visible: root.levelOffset !== 0
            text: ['sdb3', 'sdb2', 'sdb', 'csv'].some(function(k) { return root.coordFormats.some(
                      function(f) { return f.key === k && f.filter === root.selected }) })
                  ? qsTr("The levels in this file will be shifted by %1 dB").arg(root.levelOffset)
                  : qsTr("The level correction is not used for this format")
        }
        Rectangle {
            Layout.fillWidth: true
            Layout.topMargin: 4
            implicitHeight: 32
            radius: 4
            color: colours.bg
            border.color: colours.line
            Label { textFormat: Text.PlainText
                objectName: 'exportSummary'
                anchors.fill: parent
                anchors.leftMargin: 10
                verticalAlignment: Text.AlignVCenter
                font.family: colours.mono
                font.pointSize: tsz.pt(9)
                // not "visible": that one is false while the dialog is closed
                readonly property bool known: !!root.summary && root.summary.points > 0
                visible: known
                text: known ? qsTr("%1-%2 MHz · step %3 kHz · %4 points")
                                .arg(root.summary.lo.toFixed(3)).arg(root.summary.hi.toFixed(3))
                                .arg(root.summary.stepKhz).arg(root.summary.points) : ''
            }
        }
    }

    footer: ButtonBox {
        Button {
            text: qsTr("Cancel")
            DialogButtonBox.buttonRole: DialogButtonBox.RejectRole
        }
        Button {
            id: goButton
            objectName: 'exportFormatGo'
            text: qsTr("Export %1...").arg(root.extOf(root.selected))
            implicitHeight: 32
            leftPadding: 14; rightPadding: 14
            palette.buttonText: '#ffffff'
            background: PrimaryBackground { control: goButton }
            focus: true
            DialogButtonBox.buttonRole: DialogButtonBox.AcceptRole
        }
    }
    onAccepted: {
        remembered.lastFilter = root.selected;
        root.chosen(root.selected);
    }
}
