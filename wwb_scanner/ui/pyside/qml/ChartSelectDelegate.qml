import QtQuick 2.12
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12
import GraphUtils 1.0

RadioDelegate {
    id: control
    property string itemName
    property string age: ''
    property color itemColor: "#8080FF"
    property int itemIndex
    property alias graphVisible: visibleCheckBox.checked
    leftPadding: 4
    rightPadding: 4
    font.pointSize: 9

    signal colorButtonPressed(int itemIndex)
    signal visibleCheckBoxPressed(int itemIndex, bool state)
    // V20.7
    signal renameRequested(int itemIndex)
    signal deleteRequested(int itemIndex)
    property bool canDelete: true

    onDoubleClicked: control.renameRequested(control.itemIndex)

    contentItem: Column {
        leftPadding: visibleCheckBox.width + 10
        spacing: 0
        readonly property real textWidth: width - leftPadding - menuBtn.width - control.spacing
        Label {
            width: parent.textWidth
            text: control.itemName
            font.pointSize: control.font.pointSize
            font.bold: control.checked
            elide: Text.ElideRight
            maximumLineCount: control.age ? 1 : 2
            wrapMode: control.age ? Text.NoWrap : Text.Wrap
        }
        Label {
            width: parent.textWidth
            visible: control.age !== ''
            text: control.age
            font.pointSize: 8
            opacity: 0.65
            elide: Text.ElideRight
        }
    }

    BoxCheck {
        id: visibleCheckBox
        objectName: 'scanShowBox'
        readonly property string tip: qsTr("Show on the graph")
        ToolTip.visible: hovered
        ToolTip.delay: 600
        ToolTip.text: tip
        x: control.leftPadding + control.indicator.width + 4
        y: control.topPadding + (control.availableHeight - height) / 2
        onToggled: {
            control.visibleCheckBoxPressed(control.itemIndex, visibleCheckBox.checked);
        }
    }
    ToolButton {
        // V20.7: rename / delete
        id: menuBtn
        objectName: 'scanMenuButton'
        text: '\u22ee'
        Accessible.name: qsTr("Colour, rename, delete")
        font.pointSize: 11
        padding: 0
        width: 24
        height: 26
        x: control.width - width - control.rightPadding
        y: control.topPadding + (control.availableHeight - height) / 2
        onClicked: itemMenu.popup(menuBtn, 0, menuBtn.height)
        ToolTip.visible: hovered
        ToolTip.delay: 600
        ToolTip.text: qsTr("Colour, rename, delete")
    }
    Menu {
        id: itemMenu
        objectName: 'scanItemMenu'
        MenuItem {
            text: qsTr("Colour...")
            onTriggered: control.colorButtonPressed(control.itemIndex)
        }
        MenuItem {
            text: qsTr("Rename...")
            onTriggered: control.renameRequested(control.itemIndex)
        }
        MenuItem {
            text: qsTr("Delete...")
            enabled: control.canDelete
            onTriggered: control.deleteRequested(control.itemIndex)
        }
    }
    // the colour of this scan on the graph; the selected row is also framed
    indicator: Rectangle {
        objectName: 'scanColorBar'
        x: control.leftPadding
        y: control.topPadding
        implicitWidth: 5
        height: control.availableHeight
        radius: 2
        color: control.itemColor
    }

    // the cards of the mockups: 8 px corners; the selected one on the "high" surface with the accent
    // line, the others on the "container" surface with the quiet line
    Theme { id: tk; dark: control.palette.window.hslLightness < 0.5 }
    background: Rectangle {
        implicitWidth: 100
        implicitHeight: 44
        radius: 8
        color: control.checked || control.down ? tk.high
             : control.hovered ? tk.high : tk.raised
        border.width: 1
        border.color: control.checked || control.visualFocus ? tk.accent
                      : control.hovered ? tk.outline : tk.line
    }
}
