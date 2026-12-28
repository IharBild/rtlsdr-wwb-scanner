import QtQuick 2.12
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12
import GraphUtils 1.0

// 27.12.2026: one row of "Dongle calibrations", the same for all of them: a state dot, what it is with its (i),
// the state under it in full (no "..."), and one action at the right edge.
RowLayout {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: root
    property string title
    property string tip
    property string status
    // 'ok' | 'warn' | 'none'; '': no dot, the row is not a calibration
    property string state_: ''
    property color dotColor: 'transparent'
    property color muted
    property alias dotName: dot.objectName
    property alias statusName: statusLbl.objectName
    default property alias action: actionSlot.data
    property bool hasAction: true
    property int actionWidth: 0     // the same for every row, so that the buttons make one column
    Layout.fillWidth: true
    spacing: 8

    Rectangle {
        id: dot
        property string state_: root.state_
        width: 8; height: 8; radius: 4
        color: root.state_ === '' ? 'transparent' : root.dotColor
        Layout.alignment: Qt.AlignTop
        Layout.topMargin: 4
    }
    ColumnLayout {
        Layout.fillWidth: true
        Layout.alignment: Qt.AlignVCenter
        spacing: 1
        RowLayout {
            spacing: 6
            Label { textFormat: Text.PlainText; text: root.title; font.pointSize: tsz.pt(9); font.bold: true }
            InfoTip { text: root.tip }
        }
        Label { textFormat: Text.PlainText
            id: statusLbl
            Layout.fillWidth: true
            Layout.preferredWidth: 100
            wrapMode: Text.Wrap
            font.pointSize: tsz.pt(9)
            color: root.muted
            text: root.status
        }
    }
    Item {
        id: actionSlot
        visible: root.hasAction
        Layout.alignment: Qt.AlignVCenter
        implicitWidth: root.actionWidth
        implicitHeight: 26
    }
}
