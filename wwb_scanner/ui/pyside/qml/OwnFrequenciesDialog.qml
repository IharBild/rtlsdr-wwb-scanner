import QtQuick 2.0
import QtQuick.Layouts 1.11
import QtQuick.Controls 2.12

// Bands > My frequencies: drawn on the graph and checked against the threshold
AppDialog {
    id: root
    property var aids
    property var settings
    title: qsTr("My frequencies")
    modal: true
    anchors.centerIn: Overlay.overlay
    width: Math.min(420, Overlay.overlay ? Overlay.overlay.width - 20 : 420)
    footer: ButtonBox {}
    standardButtons: Dialog.Ok | Dialog.Cancel

    ColumnLayout {
        width: root.availableWidth
        Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            text: qsTr("One per line: MHz, then a name if you like. Example: 518.200 Vocal 1")
        }
        ScrollView {
            Layout.fillWidth: true
            Layout.preferredHeight: 220
            TextArea {
                id: area
                objectName: 'ownText'
                selectByMouse: true
            }
        }
        Label {
            property string bad: root.aids ? root.aids.badLines(area.text) : ''
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            visible: bad !== ''
            color: '#f59e0b'
            text: qsTr("Not understood: %1").arg(bad)
        }
    }

    onAboutToShow: area.text = settings.own
    onAccepted: settings.own = area.text
}
