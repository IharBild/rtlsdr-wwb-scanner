import QtQuick 2.0
import QtQuick.Controls 2.12
import QtQuick.Layouts 1.11

RowLayout {
    id: root
    spacing: 8
    property GraphViewController controller
    property alias scrolling: scrollBar.scrolling
    property bool showRules: true
    property bool showSpurs: false
    signal rulesToggled(bool on)
    signal spursToggled(bool on)

    function scrollToFraction(pos){ scrollBar.posToViewScale(pos) }

    Button {
        objectName: 'ruleToggle'
        Layout.preferredWidth: Math.ceil(implicitWidth / 8) * 8
        Layout.leftMargin: 16
        Layout.preferredHeight: 32
        text: (checked ? '\u2713 ' : '') + qsTr("Country rules")
        checkable: true
        checked: root.showRules
        font.pointSize: 9
        onClicked: root.rulesToggled(checked)
    }
    Button {
        objectName: 'spurToggle'
        Layout.preferredWidth: Math.ceil(implicitWidth / 8) * 8
        Layout.preferredHeight: 32
        text: (checked ? '\u2713 ' : '') + qsTr("Hidden spurs")
        checkable: true
        checked: root.showSpurs
        font.pointSize: 9
        onClicked: root.spursToggled(checked)
    }
    RoundButton {
        Layout.leftMargin: 8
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
