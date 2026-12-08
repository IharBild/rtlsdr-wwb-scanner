import QtQuick 2.12
import QtQuick.Controls 2.12
import QtQuick.Layouts 1.11

// while a scan runs: how far it is, in the place of the verdict
Item {
    id: root
    objectName: 'scanProgressRow'
    property bool running: false
    property bool darkUi: true
    property real progress: 0
    property string note: ''
    visible: running
    implicitHeight: running ? 30 : 0
    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 12
        anchors.rightMargin: 12
        spacing: 10
        Label { text: qsTr("Scanning"); font.bold: true }
        ProgressBar { Layout.fillWidth: true; value: root.progress }
        Label { text: Math.floor(root.progress * 100) + ' %'; font.family: colours.mono }
        Label { text: root.note; opacity: 0.75; font.pointSize: 9 }
    }
    Theme { id: colours; dark: root.darkUi }
}
