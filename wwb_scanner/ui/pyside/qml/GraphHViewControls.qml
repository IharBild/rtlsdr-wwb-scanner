import QtQuick 2.0
import QtQuick.Controls 2.12

// The line that moves the view, and under it the buttons of the view.
// Both stand on the edges of the plot of the graph (trackX / trackWidth, Graph.qml):
// the line is as wide as the plot, the left arrow starts on its left edge and the
// group of the right buttons ends on its right edge.
Item {
    id: root
    property GraphViewController controller
    property alias scrolling: scrollBar.scrolling
    // where the plot of the graph is, in the coordinates of this item
    property real trackX: 16
    property real trackWidth: 0
    readonly property real barX: trackWidth > 0 ? trackX : 16
    readonly property real barWidth: trackWidth > 0 ? trackWidth : Math.max(0, width - 32)
    // 8 above the line, the line 16, 8, the buttons 32, 8 below: 72
    implicitHeight: 72

    function scrollToFraction(pos){ scrollBar.posToViewScale(pos) }

    XScrollBar {
        id: scrollBar
        x: root.barX
        y: 8
        width: root.barWidth
        height: 16
        dataExtents: controller.dataExtents
        viewScale: controller.viewScale
    }
    RoundButton {
        id: leftArrow
        x: root.barX
        y: 32
        width: 32; height: 32
        text: "←"
        Accessible.name: qsTr("Move the view left")
        onClicked: { controller.scrollLeft() }
    }
    Row {
        id: rightGroup
        x: root.barX + root.barWidth - width
        y: 32
        spacing: 8
        RoundButton {
            width: 32; height: 32
            text: "→"
            Accessible.name: qsTr("Move the view right")
            onClicked: { controller.scrollRight() }
        }
        RoundButton {
            width: 32; height: 32
            text: '+'
            Accessible.name: qsTr("Zoom in")
            onClicked: { controller.zoomXBy(1-controller.defaultZoomIncr) }
        }
        RoundButton {
            width: 32; height: 32
            text: '-'
            Accessible.name: qsTr("Zoom out")
            onClicked: { controller.zoomXBy(controller.defaultZoomIncr+1) }
        }
        Button {
            height: 32
            width: Math.ceil(implicitWidth / 8) * 8
            text: qsTr("Reset")
            onClicked: { controller.reset() }
        }
    }
}
