import QtQuick 2.12
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12
import GraphUtils 1.0

// The head of a window of the Stitch mockups: the title and a round cross
Item {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: root
    property string title
    signal dismiss()
    implicitWidth: row.implicitWidth + 24
    implicitHeight: 49
    Theme { id: colours; dark: root.palette.window.hslLightness < 0.5 }
    RowLayout {
        id: row
        anchors { fill: parent; leftMargin: 16; rightMargin: 8; bottomMargin: 1 }
        spacing: 10
        Rectangle { width: 4; height: 20; radius: 2; color: colours.accent }
        Label { textFormat: Text.PlainText
            Layout.fillWidth: true
            text: root.title
            font.bold: true
            font.pixelSize: tsz.pt(17)
            elide: Text.ElideRight
        }
        ToolButton {
            objectName: 'dialogClose'
            text: '✕'
            implicitWidth: 32
            implicitHeight: 32
            Accessible.name: qsTr("Close")
            background: Rectangle {
                radius: 16
                color: parent.hovered || parent.down ? colours.high : colours.raised
                border.color: parent.visualFocus ? colours.accent : colours.line
            }
            onClicked: root.dismiss()
        }
    }
    Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom } height: 1; color: colours.line }
}
