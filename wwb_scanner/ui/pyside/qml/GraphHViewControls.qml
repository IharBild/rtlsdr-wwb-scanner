import QtQuick 2.0
import QtQuick.Controls 2.12
import QtQuick.Layouts 1.11

RowLayout {
    id: root
    spacing: 8
    property GraphViewController controller
    property alias scrolling: scrollBar.scrolling

    function scrollToFraction(pos){ scrollBar.posToViewScale(pos) }

    RoundButton {
        Layout.leftMargin: 16
        text: "\u2190"
        onClicked: { controller.scrollLeft() }
    }
    XScrollBar {
        id: scrollBar
        Layout.fillWidth: true
        Layout.fillHeight: true
        dataExtents: controller.dataExtents
        viewScale: controller.viewScale
    }
    RoundButton {
        text: "\u2192"
        onClicked: { controller.scrollRight() }
    }
    RoundButton {
        text: '+'
        onClicked: { controller.zoomXBy(1-controller.defaultZoomIncr) }
    }
    RoundButton {
        text: '-'
        onClicked: { controller.zoomXBy(controller.defaultZoomIncr+1) }
    }
    Button {
        Layout.rightMargin: 16
        Layout.preferredHeight: 32
        Layout.preferredWidth: Math.ceil(implicitWidth / 8) * 8
        text: qsTr("Reset")
        onClicked: { controller.reset() }
    }
}
