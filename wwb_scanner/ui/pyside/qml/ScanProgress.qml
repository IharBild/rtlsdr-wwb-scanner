import QtQuick 2.12
import QtQuick.Controls 2.12

// while a scan runs: how far it is, in the place of the verdict.
// The bar is as long as the plot of the graph (from the lowest to the highest
// frequency shown), so the end of the bar is the end of the range; the text
// stands right of it in a place of its own and does not move the bar.
Item {
    id: root
    objectName: 'scanProgressRow'
    property bool running: false
    property bool darkUi: true
    property real progress: 0
    property string note: ''
    // where the plot of the graph is, in the coordinates of this row (Graph.qml)
    property real trackX: 16
    property real trackWidth: 0
    readonly property real barX: trackWidth > 0 ? trackX : 16
    readonly property real barWidth: trackWidth > 0 ? trackWidth : Math.max(0, width - 32)
    visible: running
    implicitHeight: running ? 32 : 0

    ProgressBar {
        id: bar
        x: root.barX
        y: (parent.height - height) / 2
        width: root.barWidth
        height: 24
        value: root.progress
    }
    // The words are on the bar itself: dark on the filled part, light on the rest.
    // Nothing stands beside the bar, so its length does not depend on them.
    readonly property string barText: qsTr("Scanning") + '  ' + Math.round(100 * Math.max(0, Math.min(1, root.progress))) + ' %'
                                      + (root.note ? '  \u00b7  ' + root.note : '')
    Item {
        x: bar.x; y: bar.y; width: bar.width; height: bar.height
        Label {
            objectName: 'scanProgressText'
            x: 8; width: parent.width - 16; height: parent.height
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
            font.family: colours.mono
            text: root.barText
            color: colours.text
        }
        Item {
            width: parent.width * Math.max(0, Math.min(1, root.progress)); height: parent.height
            clip: true
            Label {
                x: 8; width: bar.width - 16; height: parent.height
                verticalAlignment: Text.AlignVCenter
                elide: Text.ElideRight
                font.family: colours.mono
                text: root.barText
                color: "#0e1116"
            }
        }
    }
    Theme { id: colours; dark: root.darkUi }
}
