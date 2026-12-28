import QtQuick 2.12
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12
import GraphUtils 1.0

// Receiver and Scan settings are two tabs of one window: this is the head of
// both dialogs (Stitch mockups: an icon, the common title, a cross, tabs with an accent line).
ColumnLayout {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: root
    property string title
    property int page: 0
    signal otherTab()
    signal dismiss()
    function show() { tabs.currentIndex = root.page }
    spacing: 0
    Theme { id: colours; dark: root.palette.window.hslLightness < 0.5 }

    RowLayout {
        Layout.fillWidth: true
        Layout.leftMargin: 16
        Layout.rightMargin: 8
        Layout.topMargin: 8
        Layout.bottomMargin: 8
        spacing: 10
        // the receiver: a dot in a ring
        Rectangle {
            width: 20; height: 20; radius: 10
            color: 'transparent'
            border.color: colours.accent
            border.width: 2
            Rectangle { anchors.centerIn: parent; width: 6; height: 6; radius: 3; color: colours.accent }
        }
        Label { textFormat: Text.PlainText
            Layout.fillWidth: true
            text: qsTr("Device and scan settings")
            font.bold: true
            font.pixelSize: tsz.pt(17)
            elide: Text.ElideRight
        }
        ToolButton {
            objectName: 'settingsClose'
            text: '✕'
            implicitWidth: 32
            implicitHeight: 32
            Accessible.name: qsTr("Cancel")
            background: Rectangle {
                radius: 16
                color: parent.hovered || parent.down ? colours.high : colours.raised
                border.color: parent.visualFocus ? colours.accent : colours.line
            }
            onClicked: root.dismiss()
        }
    }
    Rectangle { Layout.fillWidth: true; height: 1; color: colours.line }
    TabBar {
        id: tabs
        objectName: 'settingsTabs'
        Layout.fillWidth: true
        spacing: 0
        padding: 0
        background: Rectangle {
            color: 'transparent'
            Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: 1; color: colours.line }
        }
        component Tab: TabButton {
            id: tab
            implicitHeight: 34
            font.bold: checked
            contentItem: Label { textFormat: Text.PlainText
                text: tab.text
                font: tab.font
                color: tab.checked ? colours.accent : colours.muted
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                elide: Text.ElideRight
            }
            background: Rectangle {
                color: tab.checked ? colours.card : tab.hovered ? colours.raised : 'transparent'
                Rectangle {
                    anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
                    height: tab.checked ? 2 : 0
                    color: colours.accent
                }
            }
        }
        Tab {
            text: qsTr("Receiver")
            onClicked: if (root.page !== 0) root.otherTab()
        }
        Tab {
            text: qsTr("Scan settings")
            onClicked: if (root.page !== 1) root.otherTab()
        }
    }
}
