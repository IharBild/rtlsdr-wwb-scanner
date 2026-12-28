import QtQuick 2.12
import QtQuick.Controls 2.12

// while a scan runs (Stitch mockups, stage 10): how far it is in words, and a thin line under
// them as wide as the frame of the plot. The words do not move the line.
Item {
    id: root
    objectName: 'scanProgressRow'
    property bool running: false
    property bool darkUi: true
    property real progress: 0
    property string note: ''
    // where the frame of the plot is, in the coordinates of this row (Graph.qml)
    property real trackX: 12
    property real trackWidth: 0
    readonly property real barX: trackX
    readonly property real barWidth: trackWidth > 0 ? trackWidth : Math.max(0, width - 2 * trackX)
    visible: running
    implicitHeight: running ? 40 : 0

    Theme { id: colours; dark: root.darkUi }
    Rectangle {
        id: dot
        x: root.barX + 4
        width: 8; height: 8; radius: 4
        anchors.verticalCenter: words.verticalCenter
        color: colours.accent
    }
    Label { textFormat: Text.PlainText
        id: words
        objectName: 'scanProgressText'
        x: dot.x + 16
        y: 8
        width: Math.max(0, root.width - x - 12)
        height: 18
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
        font.bold: true
        color: colours.accent
        text: qsTr("Scanning") + '  ' + Math.round(100 * Math.max(0, Math.min(1, root.progress))) + ' %'
              + (root.note ? '  \u00b7  ' + root.note : '')
    }
    ProgressBar {
        id: bar
        objectName: 'scanProgressLine'
        x: root.barX
        y: 30
        width: root.barWidth
        height: 6
        padding: 0
        value: root.progress
        background: Rectangle { radius: 3; color: colours.high }
        contentItem: Item {
            Rectangle {
                width: parent.width * bar.visualPosition
                height: parent.height
                radius: 3
                color: colours.accent
            }
        }
    }
}
