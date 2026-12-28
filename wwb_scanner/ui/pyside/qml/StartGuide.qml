import QtQuick 2.12
import QtQuick.Controls 2.12
import QtQuick.Layouts 1.11
import GraphUtils 1.0

// the empty graph: the first scan in three steps
Item {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: root
    objectName: 'startGuide'
    property bool darkUi: true
    property string receiver: ''        // '' : no receiver found
    property bool driverMissing: false  // plugged in, but Windows has no driver for it
    signal installDriver()
    signal openDevice()
    signal lookAgain()
    signal openBands()
    signal startScan()
    signal openSession()
    signal importScan()
    signal quickStart()

    component Step: RowLayout {
        property int number
        property string head
        property string line
        default property alias buttons: holder.data
        Layout.fillWidth: true
        spacing: 12
        Rectangle {
            width: 26; height: 26; radius: 13
            color: "#2563eb"
            Layout.alignment: Qt.AlignTop
            Text { textFormat: Text.PlainText; anchors.centerIn: parent; text: number; color: "#ffffff"; font.bold: true }
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            Label { textFormat: Text.PlainText; Layout.fillWidth: true; text: head; font.bold: true; wrapMode: Text.Wrap }
            Label { textFormat: Text.PlainText; Layout.fillWidth: true; text: line; opacity: 0.75; font.pointSize: tsz.pt(9); wrapMode: Text.Wrap }
        }
        Row { id: holder; spacing: 6 }
    }

    Rectangle {
        anchors.centerIn: parent
        width: Math.min(600, root.width - 24)
        height: Math.min(body.implicitHeight + 32, root.height - 8)
        radius: 10
        color: root.darkUi ? "#1a1d21" : "#ffffff"
        border.color: root.darkUi ? "#2d333a" : "#d4d4d4"
        clip: true
        ColumnLayout {
            id: body
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 16 }
            spacing: 14
            Label { textFormat: Text.PlainText; text: qsTr("The first scan in three steps"); font.bold: true; font.pointSize: tsz.pt(13) }
            Step {
                number: 1
                head: root.receiver ? qsTr("Receiver connected") : qsTr("Plug the receiver in")
                line: root.driverMissing ? qsTr("The dongle has no driver this program can use")
                                         : root.receiver ? root.receiver : qsTr("No receiver found yet")
                Button {
                    objectName: 'guideDriver'
                    visible: root.driverMissing
                    text: qsTr("Install the driver")
                    highlighted: true
                    onClicked: root.installDriver()
                }
                Button {
                    objectName: 'guideReceiver'
                    text: root.receiver ? qsTr("Change") : qsTr("Look again")
                    onClicked: root.receiver ? root.openDevice() : root.lookAgain()
                }
            }
            Step {
                number: 2
                head: qsTr("What do you use at the venue?")
                line: qsTr("Choose your systems and country: only the bands you need are scanned")
                Button { objectName: 'guideBands'; text: qsTr("My systems"); onClicked: root.openBands() }
            }
            Step {
                number: 3
                head: qsTr("Start the scan")
                line: qsTr("Without a choice of systems: the range of the From and To fields")
                Button { objectName: 'guideStart'; text: qsTr("Start"); highlighted: true; onClicked: root.startScan() }
            }
            Flow {
                Layout.fillWidth: true
                spacing: 6
                ToolButton { text: qsTr("Open session"); onClicked: root.openSession() }
                ToolButton { text: qsTr("Import a scan"); onClicked: root.importScan() }
                ToolButton { text: qsTr("Quick start (F1)"); onClicked: root.quickStart() }
            }
        }
    }
}
