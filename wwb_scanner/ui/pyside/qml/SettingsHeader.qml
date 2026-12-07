import QtQuick 2.12
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12

// Receiver and Scan settings are two tabs of one window: this is the head of
// both dialogs.
ColumnLayout {
    id: root
    property string title
    property int page: 0
    signal otherTab()
    function show() { tabs.currentIndex = root.page }
    spacing: 4

    Label {
        Layout.fillWidth: true
        text: root.title
        font.bold: true
        padding: 12
        bottomPadding: 0
        elide: Text.ElideRight
    }
    TabBar {
        id: tabs
        objectName: 'settingsTabs'
        Layout.fillWidth: true
        Layout.leftMargin: 8
        Layout.rightMargin: 8
        TabButton {
            text: qsTr("Receiver")
            font.bold: checked
            onClicked: if (root.page !== 0) root.otherTab()
        }
        TabButton {
            text: qsTr("Scan settings")
            font.bold: checked
            onClicked: if (root.page !== 1) root.otherTab()
        }
    }
}
