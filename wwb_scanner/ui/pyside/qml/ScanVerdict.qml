import QtQuick 2.12
import QtQuick.Controls 2.12
import QtQuick.Layouts 1.11

// one line above the graph: can the selected scan be used, how old is it, and
// what the colours of the graph mean
Item {
    id: root
    objectName: 'scanVerdict'
    property var summary: null
    property real now: 0
    property bool darkUi: true
    property bool highlight: true
    property int scanCount: 0
    // the width of the side panel under the legend: the legend starts at the left edge of
    // its cards and ends at the right edge of the window margin
    property real legendWidth: 0
    // the legend is for two scans or more, and only where there is room for it beside the verdict.
    // (It must not read legend.visible: that one includes the visibility of its own parent.)
    readonly property bool legendOn: root.highlight && root.scanCount > 1 && root.width > legend.implicitWidth + 560
    property real durationS: 0
    // where the words of the verdict end, and what is kept free at the right: the threshold
    // of the free ranges stands between the two, where there is room (Graph.qml)
    readonly property real textEnd: 16 + 18 + 8 + Math.ceil(verdictLabel.implicitWidth) + 8
                                    + (shareLabel.known ? Math.ceil(shareLabel.implicitWidth) + 8 : 0)
                                    + Math.ceil(whenLabel.implicitWidth)
    readonly property real rightEnd: legendOn ? Math.max(legendWidth, legend.implicitWidth) + 16 + 8 : 16

    readonly property string kind: summary && summary.state !== 'empty' ? summary.state : ''
    readonly property int toCheck: {
        var n = 0, list = summary ? summary.remarks : [];
        for (var i = 0; i < list.length; i++)
            if (list[i].level !== 'info')
                n++;
        return n;
    }
    readonly property string verdict: kind === 'gaps' ? qsTr("Parts of the range were not measured")
        : kind === 'remarks' ? qsTr("Scan done. Things to check: %1").arg(toCheck)
        : kind === 'clean' ? qsTr("Scan done, nothing to check")
        : kind === 'imported' ? qsTr("From a file: only gaps can be checked") : ''
    readonly property color tone: kind === 'gaps' ? colours.error : kind === 'remarks' ? colours.warning
        : kind === 'clean' ? colours.ok : colours.muted
    readonly property string when: {
        if (!summary || !(summary.when > 0))
            return '';
        var d = new Date(summary.when * 1000);
        return ages.of(summary.when, now) + ' · ' + Qt.formatDateTime(d, 'dd.MM HH:mm')
               + (durationS >= 1 ? ' · ' + qsTr("took %1 s").arg(Math.round(durationS)) : '')
               + (now - summary.when > 86400 ? ' · ' + qsTr("outdated") : '');
    }

    visible: kind !== ''
    implicitHeight: visible ? Math.max(32, Math.ceil((row.implicitHeight + 8) / 8) * 8) : 0   // on the grid

    AgeText { id: ages }
    Theme { id: colours; dark: root.darkUi }

    RowLayout {
        id: row
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        anchors.leftMargin: 16
        anchors.rightMargin: 16
        spacing: 8
        Rectangle {
            width: 18; height: 18; radius: 9
            color: root.tone
            Text {
                anchors.centerIn: parent
                text: root.kind === 'gaps' ? '\u2715' : root.kind === 'remarks' ? '!'
                      : root.kind === 'clean' ? '\u2713' : 'i'
                color: colours.onTone
                font.bold: true
                font.pointSize: 9
            }
        }
        Label {
            id: verdictLabel
            objectName: 'verdictText'
            text: root.verdict
            font.bold: true
            color: root.tone
            elide: Text.ElideRight
            Layout.fillWidth: true
            Layout.maximumWidth: implicitWidth + 1
        }
        Label {
            id: shareLabel
            objectName: 'verdictShare'
            // how much of the asked range a stopped scan did measure: from the points, never guessed
            readonly property bool known: root.kind === 'gaps' && !!root.summary
                                          && root.summary.share !== null && root.summary.share !== undefined
            visible: known
            text: known ? qsTr("%1% of the range measured").arg(Math.min(99, Math.floor(root.summary.share * 100))) : ''
            color: root.tone
            font.pointSize: 9
        }
        Label {
            id: whenLabel
            objectName: 'verdictWhen'
            text: root.when
            opacity: 0.75
            font.pointSize: 9
        }
        Item { Layout.fillWidth: true }
        Item {
            visible: root.legendOn
            Layout.preferredWidth: Math.max(root.legendWidth, legend.implicitWidth)
            Layout.preferredHeight: legend.implicitHeight
        Row {
            id: legend
            objectName: 'verdictLegend'
            anchors.left: parent.left
            spacing: 14
            Repeater {
                model: root.scanCount > 1
                       ? [{c: root.darkUi ? "#38bdf8" : "#00668a", t: qsTr("selected scan")},
                          {c: "#64748b", t: qsTr("other scans")}]
                       : []
                Row {
                    spacing: 5
                    Rectangle { width: 14; height: 3; color: modelData.c; anchors.verticalCenter: parent.verticalCenter }
                    Label { text: modelData.t; font.pointSize: 9; opacity: 0.8 }
                }
            }
        }
        }
    }
}
