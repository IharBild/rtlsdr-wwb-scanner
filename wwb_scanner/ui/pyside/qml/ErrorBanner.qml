import QtQuick 2.12
import QtQuick.Controls 2.12
import QtQuick.Layouts 1.11
import GraphUtils 1.0

// One banner above the graph for an error of the program (Stitch mockups, 13.12.2026; audit v5, S1:
// the same error was shown five times and a modal window hid the graph). The graph stays in view; the
// buttons fit the kind of the error: the receiver (settings, look again), the export (again, to another
// folder), anything else (details only). The text is the message as it is: the cause is the one the
// program got from the system, it is not guessed here.
Rectangle {
    TextSize { id: tsz }   // V23.6 (UX-7): text size
    id: root
    objectName: 'errorBanner'
    property string level: 'info'
    property string text: ''
    property string kind: ''
    property bool darkUi: true
    // the dongle is plugged in without a driver (portable build for Windows)
    property bool driverMissing: false
    // set by the close button; the window clears it when a new error comes
    property bool dismissed: false
    signal openDevice()
    signal lookAgain()
    signal exportAgain()
    signal showDetails()
    signal installDriver()

    readonly property bool shown: level === 'error' && text.length > 0 && !dismissed
    readonly property string heading: kind === 'receiver' ? qsTr("Receiver problem")
                                    : kind === 'export' ? qsTr("The file was not written")
                                    : qsTr("Problem")

    visible: shown
    implicitHeight: shown ? row.implicitHeight + 16 : 0
    height: implicitHeight
    color: darkUi ? "#2a1517" : "#fdecea"
    border.color: colours.error
    Theme { id: colours; dark: root.darkUi }

    RowLayout {
        id: row
        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter
                  leftMargin: 16; rightMargin: 8 }
        spacing: 12
        Rectangle {
            Layout.alignment: Qt.AlignTop
            width: 18; height: 18; radius: 9
            color: colours.error
            Label { textFormat: Text.PlainText
                anchors.centerIn: parent
                text: '!'
                font.bold: true
                font.pointSize: tsz.pt(9)
                color: colours.onTone
            }
        }
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            Label { textFormat: Text.PlainText
                objectName: 'errorHeading'
                text: root.heading
                font.bold: true
                color: colours.error
            }
            Label { textFormat: Text.PlainText
                objectName: 'errorText'
                Layout.fillWidth: true
                text: root.text
                wrapMode: Text.Wrap
                maximumLineCount: 4
                elide: Text.ElideRight
                font.pointSize: tsz.pt(9)
            }
            Flow {
                Layout.fillWidth: true
                Layout.topMargin: 4
                spacing: 8
                Button {
                    objectName: 'errorAction_driver'
                    visible: root.kind === 'receiver' && root.driverMissing
                    text: qsTr("Install the driver")
                    highlighted: true
                    onClicked: root.installDriver()
                }
                Button {
                    objectName: 'errorAction_device'
                    visible: root.kind === 'receiver'
                    text: qsTr("Device settings")
                    highlighted: !root.driverMissing
                    onClicked: root.openDevice()
                }
                Button {
                    objectName: 'errorAction_lookAgain'
                    visible: root.kind === 'receiver'
                    text: qsTr("Look for the receiver again")
                    onClicked: root.lookAgain()
                }
                Button {
                    objectName: 'errorAction_export'
                    visible: root.kind === 'export'
                    text: qsTr("Export again...")
                    highlighted: true
                    onClicked: root.exportAgain()
                }
                Button {
                    objectName: 'errorDetails'
                    text: qsTr("Details")
                    onClicked: root.showDetails()
                }
            }
        }
        ToolButton {
            objectName: 'errorDismiss'
            Layout.alignment: Qt.AlignTop
            text: '✕'
            Accessible.name: qsTr("Close the message")
            onClicked: root.dismissed = true
        }
    }
}
