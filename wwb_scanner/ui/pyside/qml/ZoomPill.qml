import QtQuick 2.12
import QtQuick.Controls 2.12
import QtQuick.Layouts 1.11

// The buttons of the view (move, zoom, reset) as a pill in the corner of the plot (Stitch mockups,
// stage 7). The line that moves the view stays under the plot (GraphHViewControls).
Rectangle {
    id: root
    objectName: 'zoomPill'
    property GraphViewController controller
    property bool darkUi: true
    Theme { id: colours; dark: root.darkUi }
    implicitWidth: row.implicitWidth + 8
    implicitHeight: 36
    radius: height / 2
    // it stands over the plot: let the peaks behind it show until the mouse is on it
    HoverHandler { id: over }
    readonly property color solid: colours.raised
    color: over.hovered ? solid : Qt.rgba(solid.r, solid.g, solid.b, 0.35)
    border.color: colours.controlBorder

    RowLayout {
        id: row
        anchors.centerIn: parent
        spacing: 0
        ToolButton {
            objectName: 'zoomLeft'
            text: "\u2190"
            implicitWidth: 32; implicitHeight: 32
            Accessible.name: qsTr("Move the view left")
            onClicked: root.controller.scrollLeft()
        }
        ToolButton {
            objectName: 'zoomRight'
            text: "\u2192"
            implicitWidth: 32; implicitHeight: 32
            Accessible.name: qsTr("Move the view right")
            onClicked: root.controller.scrollRight()
        }
        ToolButton {
            objectName: 'zoomInButton'
            text: '+'
            implicitWidth: 32; implicitHeight: 32
            Accessible.name: qsTr("Zoom in")
            onClicked: root.controller.zoomXBy(1 - root.controller.defaultZoomIncr)
        }
        ToolButton {
            objectName: 'zoomOutButton'
            text: '\u2212'
            implicitWidth: 32; implicitHeight: 32
            Accessible.name: qsTr("Zoom out")
            onClicked: root.controller.zoomXBy(root.controller.defaultZoomIncr + 1)
        }
        Rectangle { width: 1; Layout.preferredHeight: 20; color: colours.line; Layout.leftMargin: 4; Layout.rightMargin: 4 }
        ToolButton {
            objectName: 'zoomReset'
            text: qsTr("Reset")
            implicitHeight: 32
            font.bold: true
            onClicked: root.controller.reset()
        }
    }
}
