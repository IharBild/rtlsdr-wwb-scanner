import QtQuick 2.0
import QtQuick.Controls 2.12

// The line that moves the view, under the plot. It stands on the edges of the plot of the graph
// (trackX / trackWidth, Graph.qml): as wide as the plot.
Item {
    id: root
    property GraphViewController controller
    property alias scrolling: scrollBar.scrolling
    // where the plot of the graph is, in the coordinates of this item
    property real trackX: 16
    property real trackWidth: 0
    readonly property real barX: trackWidth > 0 ? trackX : 16
    readonly property real barWidth: trackWidth > 0 ? trackWidth : Math.max(0, width - 32)
    // 8 above the line, the line 8, 8 below (the buttons are a pill in the corner of the plot, ZoomPill.qml)
    implicitHeight: 24

    function scrollToFraction(pos){ scrollBar.posToViewScale(pos) }

    XScrollBar {
        id: scrollBar
        x: root.barX
        y: 8
        width: root.barWidth
        height: 8
        dataExtents: controller.dataExtents
        viewScale: controller.viewScale
    }
}
